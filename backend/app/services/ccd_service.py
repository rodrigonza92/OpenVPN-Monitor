"""Service for managing OpenVPN Client Configuration Directory (CCD) users."""

import logging
import re
from typing import List, Optional, Dict, Any
from datetime import datetime

from app.config import settings
from app.services.ssh_client import ssh_client_service

logger = logging.getLogger(__name__)


class CCDService:
    """Service for interacting with OpenVPN CCD directory."""

    DISABLED_SUFFIX = "_deshabilitado"
    CACHE_TTL_SECONDS = settings.users_cache_ttl_seconds  # default 24 hours

    def __init__(self):
        """Initialize CCD service."""
        self._cache: Optional[Dict[str, Any]] = None
        self._cache_timestamp: Optional[float] = None

    def _is_cache_valid(self) -> bool:
        """Check if cache is still valid.
        
        Returns:
            True if cache is valid, False otherwise
        """
        if self._cache is None or self._cache_timestamp is None:
            return False
        
        age = datetime.now().timestamp() - self._cache_timestamp
        return age < self.CACHE_TTL_SECONDS

    FILENAME_PATTERN = re.compile(r'^[a-zA-Z0-9_\-\.@]+$')

    def _is_safe_filename(self, filename: str) -> bool:
        """Validate a CCD filename against safe characters."""
        return bool(self.FILENAME_PATTERN.match(filename))

    def _filter_safe_filenames(self, filenames: List[str]) -> List[str]:
        """Return only filenames that match the expected safe pattern."""
        safe_files = []
        for filename in filenames:
            if self._is_safe_filename(filename):
                safe_files.append(filename)
            else:
                logger.warning("Skipping unsafe CCD filename: %s", filename)
        return safe_files

    def list_users(self) -> List[str]:
        """List all user files in CCD directory.

        Returns:
            List of filenames (including extensions)
        """
        files = ssh_client_service.list_directory()
        return self._filter_safe_filenames(files)

    def get_multiple_user_configs(self, filenames: List[str]) -> Dict[str, str]:
        """Read multiple user CCD files in a single SSH command.

        Args:
            filenames: List of filenames to read

        Returns:
            Dictionary mapping filenames to their contents
        """
        try:
            if not filenames:
                return {}

            safe_filenames = self._filter_safe_filenames(filenames)
            if not safe_filenames:
                return {}

            # Use batch_read_files for efficiency and safety
            ccd_path = ssh_client_service.ssh_ccd_path
            file_paths = [f"{ccd_path}{filename}" for filename in safe_filenames]
            return ssh_client_service.batch_read_files(file_paths)

        except Exception as e:
            logger.error(f"Failed to read multiple user configs: {e}")
            return {}

    def parse_ccd_config(self, content: str) -> Dict[str, Any]:
        """Parse CCD configuration file content.
        
        Args:
            content: Raw file content
            
        Returns:
            Dictionary with parsed configuration
        """
        config = {
            'virtual_ip': None,
            'virtual_netmask': None,
            'routes': [],
            'iroutes': [],
            'other_directives': []
        }
        
        for line in content.splitlines():
            line = line.strip()
            
            if not line or line.startswith('#'):
                continue
            
            if line.startswith('ifconfig-push'):
                match = re.match(r'ifconfig-push\s+(\S+)\s+(\S+)', line)
                if match:
                    config['virtual_ip'] = match.group(1)
                    config['virtual_netmask'] = match.group(2)
            
            elif line.startswith('push "route'):
                match = re.match(r'push\s+"route\s+(\S+)\s+(\S+)(?:\s+(\S+))?"', line)
                if match:
                    route = {
                        'destination': match.group(1),
                        'netmask': match.group(2),
                        'gateway': match.group(3) if match.group(3) else None
                    }
                    config['routes'].append(route)
            
            elif line.startswith('iroute'):
                match = re.match(r'iroute\s+(\S+)\s+(\S+)', line)
                if match:
                    iroute = {
                        'network': match.group(1),
                        'netmask': match.group(2)
                    }
                    config['iroutes'].append(iroute)
            
            else:
                config['other_directives'].append(line)
        
        return config

    def is_user_disabled(self, filename: str) -> bool:
        """Check if user is disabled based on filename.
        
        Args:
            filename: Name of the CCD file
            
        Returns:
            True if user is disabled, False otherwise
        """
        return filename.endswith(self.DISABLED_SUFFIX)

    def get_user_name(self, filename: str) -> str:
        """Extract clean user name (remove _deshabilitado suffix).
        
        Args:
            filename: Name of the CCD file
            
        Returns:
            Clean user name
        """
        if self.is_user_disabled(filename):
            return filename[:-len(self.DISABLED_SUFFIX)]
        return filename

    def get_all_users(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Get complete list with configurations (cached).

        Args:
            force_refresh: Force cache refresh

        Returns:
            Dictionary with users list and metadata
        """
        if not force_refresh and self._is_cache_valid():
            logger.info("Returning cached users data (age: %.1fs)", datetime.now().timestamp() - self._cache_timestamp)
            return self._cache

        try:
            logger.info("Fetching users from CCD directory (force_refresh=%s)", force_refresh)
            files = self.list_users()
            logger.info("Found %d user files in CCD directory", len(files))

            users = []
            enabled_count = 0
            disabled_count = 0

            # Read all file contents in a single SSH command for performance
            logger.info("Reading all user configurations in batch...")
            file_contents = self.get_multiple_user_configs(files)
            logger.info("Read %d file configurations", len(file_contents))

            # Get all file info (size + mtime) in a single SSH call
            logger.info("Fetching file info for %d users in batch...", len(files))
            ccd_path = ssh_client_service.ssh_ccd_path
            file_paths = [f"{ccd_path}{filename}" for filename in files]
            all_file_info = ssh_client_service.batch_get_file_info(file_paths)
            logger.info("Fetched file info for %d users", len(all_file_info))

            for filename in files:
                is_disabled = self.is_user_disabled(filename)
                common_name = self.get_user_name(filename)
                
                if is_disabled:
                    disabled_count += 1
                else:
                    enabled_count += 1
                
                user_data = {
                    'filename': filename,
                    'common_name': common_name,
                    'enabled': not is_disabled,
                    'virtual_ip': None,
                    'virtual_netmask': None,
                    'routes': [],
                    'raw_config': None,
                    'file_size': None,
                    'last_modified': None
                }

                # Use the pre-fetched content from batch read
                config_content = file_contents.get(filename)
                if config_content:
                    user_data['raw_config'] = config_content
                    parsed = self.parse_ccd_config(config_content)
                    user_data['virtual_ip'] = parsed['virtual_ip']
                    user_data['virtual_netmask'] = parsed['virtual_netmask']
                    user_data['routes'] = parsed['routes']
                
                # Use the pre-fetched file info from batch stat
                file_info = all_file_info.get(filename, {})
                user_data['file_size'] = file_info.get('size')
                
                modified_ts = file_info.get('modified')
                if modified_ts:
                    try:
                        user_data['last_modified'] = datetime.fromtimestamp(
                            int(modified_ts)
                        ).isoformat()
                    except (ValueError, TypeError):
                        pass
                
                users.append(user_data)
            
            result = {
                'users': users,
                'total': len(users),
                'enabled_count': enabled_count,
                'disabled_count': disabled_count,
                'timestamp': datetime.utcnow().isoformat() + 'Z',
                'cache_ttl': self.CACHE_TTL_SECONDS
            }
            
            self._cache = result
            self._cache_timestamp = datetime.now().timestamp()
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get all users: {e}")
            raise

    def get_user_by_name(self, common_name: str) -> Optional[Dict[str, Any]]:
        """Get a specific user by common name.
        
        Args:
            common_name: The common name of the user
            
        Returns:
            User data dictionary, or None if not found
        """
        users_data = self.get_all_users()
        
        for user in users_data['users']:
            if user['common_name'] == common_name or user['filename'] == common_name:
                return user
        
        return None


# Global CCD service instance
ccd_service = CCDService()
