"""Service for executing commands on remote OpenVPN server via SSH."""

import logging
import re
import shlex
import subprocess
import os
from pathlib import PurePosixPath
from typing import Optional, List, Dict
from app.config import settings

logger = logging.getLogger(__name__)


class SSHClientService:
    """Service for executing SSH commands on remote OpenVPN server."""

    SAFE_TOKENS = {
        'for', 'in', 'do', 'done',
        'echo', 'cat', 'ls', 'test', 'stat', 'find', 'head',
        '&&', '||', '|',
        '2>/dev/null',
    }
    # Allow quoted format strings like stat -c "%s %Y" and other safe tokens.
    SAFE_IDENTIFIER_REGEX = re.compile(r'^[A-Za-z0-9@._/\-:=$% ]+$')
    SAFE_VARIABLE_REGEX = re.compile(r'^\$[A-Za-z_][A-Za-z0-9_]*$')
    SAFE_FILE_TAG_REGEX = re.compile(r'^===FILE:\$[A-Za-z_][A-Za-z0-9_]*===$')
    ALTERNATE_CCD_PATHS = [
        '/etc/openvpn/ccd/',
        '/etc/openvpn/server/ccd/',
        '/etc/openvpn/ccd',
        '/etc/openvpn/server/ccd',
    ]

    def __init__(self):
        """Initialize SSH client with configuration."""
        self.ssh_user = getattr(settings, 'ssh_user', None)
        self.ssh_host = getattr(settings, 'ssh_host', None)
        self.ssh_port = getattr(settings, 'ssh_port', 22)
        self.ssh_key_path = getattr(settings, 'ssh_key_path', None)
        self.ssh_ccd_path = getattr(settings, 'ssh_ccd_path', '/etc/openvpn/ccd/')
        self.ssh_known_hosts_path = getattr(settings, 'ssh_known_hosts_path', None)
        self._ccd_path_checked = False

    def _normalize_token(self, token: str) -> str:
        token = token.strip()
        if token.endswith(';'):
            token = token[:-1]
        return token

    def _validate_command(self, command: str) -> bool:
        """Validate that the command uses only safe tokens and safe paths.

        Args:
            command: The command to validate

        Returns:
            True if command is safe, False otherwise
        """
        if not command:
            return False

        if '`' in command or '$(' in command or '${' in command:
            logger.error("SSH command rejected because it contains command substitution")
            return False

        tokens = shlex.split(command, comments=False, posix=True)
        
        for token in tokens:
            normalized_token = self._normalize_token(token)
            if not normalized_token:
                continue

            if normalized_token in self.SAFE_TOKENS:
                continue

            if self.SAFE_VARIABLE_REGEX.match(normalized_token):
                continue

            if self.SAFE_FILE_TAG_REGEX.match(normalized_token):
                continue

            if normalized_token.startswith(self.ssh_ccd_path) and self.SAFE_IDENTIFIER_REGEX.match(normalized_token):
                continue

            if self.SAFE_IDENTIFIER_REGEX.match(normalized_token):
                continue

            logger.error(
                "SSH command contains non-whitelisted or unsafe token: '%s' in command: '%s'",
                normalized_token,
                command,
            )
            return False

        return True

    def _build_ssh_command(self, command: str) -> List[str]:
        """Build SSH command with connection parameters.

        Args:
            command: Command to execute on remote server

        Returns:
            List of command parts for subprocess
        """
        known_hosts = self.ssh_known_hosts_path
        if not known_hosts or not os.path.exists(known_hosts):
            raise RuntimeError(
                "SSH host key verification is required but the known_hosts file "
                f"was not found (SSH_KNOWN_HOSTS_PATH={known_hosts!r}). "
                "Refusing to connect without verifying the server identity."
            )

        ssh_cmd = [
            'ssh',
            '-o', 'StrictHostKeyChecking=yes',
            '-o', f'UserKnownHostsFile={known_hosts}',
            '-o', 'BatchMode=yes',
            '-o', 'PasswordAuthentication=no',
            '-o', f'ConnectTimeout={settings.ssh_timeout}',
        ]

        if self.ssh_port != 22:
            ssh_cmd.extend(['-p', str(self.ssh_port)])

        if self.ssh_key_path and os.path.exists(self.ssh_key_path):
            ssh_cmd.extend(['-i', self.ssh_key_path])

        ssh_cmd.append(f'{self.ssh_user}@{self.ssh_host}')
        ssh_cmd.append(command)

        return ssh_cmd

    def _directory_exists(self, path: str) -> bool:
        """Check whether a remote directory exists."""
        command = f'test -d {shlex.quote(path)} && echo "exists" || echo "not_exists"'
        try:
            output = self._execute_command(command)
            return output.strip() == 'exists'
        except Exception as exc:
            logger.debug('Directory existence check failed for %s: %s', path, exc)
            return False

    def _discover_ccd_path(self) -> Optional[str]:
        """Discover the remote CCD directory by searching common OpenVPN directories."""
        command = 'find /etc/openvpn -maxdepth 3 -type d -name ccd -print | head -n 1'
        output = self._execute_command(command)
        if not output:
            return None

        discovered_path = output.splitlines()[0].strip()
        if discovered_path:
            return discovered_path if discovered_path.endswith('/') else discovered_path + '/'
        return None

    def _resolve_ccd_path(self) -> None:
        """Resolve the remote CCD directory path by trying configured and alternate locations."""
        if self._ccd_path_checked:
            return

        self._ccd_path_checked = True

        if self.ssh_ccd_path and self._directory_exists(self.ssh_ccd_path):
            return

        logger.warning('Configured CCD path not found: %s', self.ssh_ccd_path)
        for alternative in self.ALTERNATE_CCD_PATHS:
            if alternative == self.ssh_ccd_path:
                continue

            try:
                if self._directory_exists(alternative):
                    self.ssh_ccd_path = alternative
                    logger.info('Resolved remote CCD path to: %s', self.ssh_ccd_path)
                    return
            except Exception as exc:
                logger.debug('Failed to probe alternate CCD path %s: %s', alternative, exc)

        try:
            discovered = self._discover_ccd_path()
            if discovered:
                self.ssh_ccd_path = discovered
                logger.info('Discovered remote CCD path: %s', self.ssh_ccd_path)
                return
        except Exception as exc:
            logger.debug('Failed to discover CCD path automatically: %s', exc)

        logger.error(
            'Unable to resolve remote CCD directory. Please verify SSH_CCD_PATH or remote OpenVPN configuration.'
        )

    def _execute_command(self, command: str) -> str:
        """Execute a command on remote server via SSH (internal).

        Args:
            command: Command to execute

        Returns:
            Command output as string

        Raises:
            ConnectionError: If SSH connection fails
            RuntimeError: If command execution fails
            ValueError: If command contains non-whitelisted commands
        """
        if not all([self.ssh_user, self.ssh_host]):
            raise RuntimeError("SSH configuration not complete. Please set SSH_USER and SSH_HOST.")

        # Validate command against whitelist
        if not self._validate_command(command):
            raise ValueError(f"Command contains non-whitelisted operations: {command}")

        try:
            ssh_cmd = self._build_ssh_command(command)
            logger.debug(f"Executing SSH command: {' '.join(ssh_cmd)}")

            result = subprocess.run(
                ssh_cmd,
                capture_output=True,
                text=True,
                timeout=settings.ssh_timeout
            )

            if result.returncode != 0:
                error_msg = f"SSH command failed with return code {result.returncode}"
                if result.stderr:
                    error_msg += f": {result.stderr}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            logger.debug(f"SSH command succeeded, output length: {len(result.stdout)}")
            return result.stdout

        except subprocess.TimeoutExpired:
            error_msg = f"SSH command timed out after {settings.ssh_timeout} seconds"
            logger.error(error_msg)
            raise ConnectionError(error_msg)
        except FileNotFoundError:
            error_msg = "SSH client not found. Please ensure SSH is installed."
            logger.error(error_msg)
            raise RuntimeError(error_msg)

    def list_directory(self, directory: Optional[str] = None) -> List[str]:
        """List files in a remote directory.
        
        Args:
            directory: Directory path (defaults to CCD path)
            
        Returns:
            List of filenames in directory
        """
        path = directory or self.ssh_ccd_path
        if directory is None:
            self._resolve_ccd_path()
            if not self._directory_exists(self.ssh_ccd_path):
                raise RuntimeError(
                    f"Remote CCD directory not found at configured path: {self.ssh_ccd_path}. "
                    "Check SSH_CCD_PATH or remote OpenVPN configuration."
                )

        command = f'ls -1 {shlex.quote(path)}'
        output = self._execute_command(command)
        return [line.strip() for line in output.splitlines() if line.strip()]

    def read_file(self, filepath: str) -> str:
        """Read file contents from remote server.
        
        Args:
            filepath: Full path to file on remote server
            
        Returns:
            File contents as string
        """
        command = f'cat {shlex.quote(filepath)}'
        return self._execute_command(command)

    def file_exists(self, filepath: str) -> bool:
        """Check if a file exists on remote server.
        
        Args:
            filepath: Full path to file on remote server
            
        Returns:
            True if file exists, False otherwise
        """
        command = f'test -f {shlex.quote(filepath)} && echo "exists" || echo "not_exists"'
        output = self._execute_command(command)
        return output.strip() == "exists"

    def get_file_info(self, filepath: str) -> dict:
        """Get file information (size, modification time).
        
        Args:
            filepath: Full path to file on remote server
            
        Returns:
            Dictionary with 'size' and 'modified' keys
        """
        command = f'stat -c "%s %Y" {shlex.quote(filepath)}'
        output = self._execute_command(command)
        parts = output.strip().split()
        if len(parts) >= 2:
            return {
                'size': int(parts[0]),
                'modified': parts[1]
            }
        return {'size': 0, 'modified': None}

    def batch_get_file_info(self, file_paths: List[str]) -> Dict[str, dict]:
        """Get file info for multiple files in a single SSH call.

        Uses a for loop with file delimiters, same pattern as batch_read_files.
        All paths are quoted with shlex.quote() for safety.

        Args:
            file_paths: List of full paths to files on remote server

        Returns:
            Dict mapping filename (basename) to {size, modified} dict.
            Missing or unreadable files return {'size': 0, 'modified': None}.
        """
        if not file_paths:
            return {}

        quoted_paths = ' '.join(shlex.quote(path) for path in file_paths)
        command = (
            f"for f in {quoted_paths}; do "
            "echo '===FILE:'\"$f\"'==='; "
            'stat -c "%s %Y" "$f" 2>/dev/null || echo "0 0"; '
            "done"
        )
        output = self._execute_command(command)

        result = {}
        current_file = None
        size = 0
        modified = None

        for line in output.splitlines():
            if line.startswith('===FILE:'):
                if current_file:
                    result[current_file] = {'size': size, 'modified': modified}
                raw_path = line.replace('===FILE:', '').replace('===', '')
                current_file = PurePosixPath(raw_path).name
                size = 0
                modified = None
            else:
                if current_file:
                    parts = line.strip().split()
                    if len(parts) >= 2:
                        try:
                            size = int(parts[0])
                            modified = parts[1]
                        except (ValueError, TypeError):
                            size = 0
                            modified = None

        if current_file:
            result[current_file] = {'size': size, 'modified': modified}

        return result

    def batch_read_files(self, file_paths: List[str]) -> Dict[str, str]:
        """Read multiple files at once via SSH.

        Uses a for loop with file delimiters to batch-read files in a single SSH call.
        All paths are quoted with shlex.quote() for safety.

        Args:
            file_paths: List of full paths to files on remote server

        Returns:
            Dict mapping filename (basename) to file content
        """
        quoted_paths = ' '.join(shlex.quote(path) for path in file_paths)
        command = (
            f"for f in {quoted_paths}; do "
            "echo '===FILE:'\"$f\"'==='; "
            'cat "$f" 2>/dev/null; '
            "done"
        )
        output = self._execute_command(command)

        result = {}
        current_file = None
        current_content = []

        for line in output.splitlines():
            if line.startswith('===FILE:'):
                if current_file:
                    result[current_file] = '\n'.join(current_content)
                raw_path = line.replace('===FILE:', '').replace('===', '')
                current_file = PurePosixPath(raw_path).name
                current_content = []
            else:
                if current_file:
                    current_content.append(line)

        if current_file:
            result[current_file] = '\n'.join(current_content)

        return result


# Global SSH client service instance
ssh_client_service = SSHClientService()
