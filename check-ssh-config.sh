#!/bin/bash

# Pre-deployment SSH Configuration Check Script
# This script verifies SSH configuration before starting Docker containers

set -e

echo "========================================="
echo "SSH Configuration Check"
echo "========================================="
echo ""

# Load .env file if it exists
# .env is parsed strictly as data, never executed as shell code: only lines
# matching ^[A-Za-z_][A-Za-z0-9_]*= are read (surrounding single/double quotes
# are stripped) and exported; every other line (comments, blanks, junk, command
# substitutions) is ignored.
load_env_file() {
    local env_file="$1" line key value mode
    mode=$(stat -c "%a" "$env_file" 2>/dev/null || stat -f "%Lp" "$env_file" 2>/dev/null || echo "000")
    if [ $(( (8#$mode) & 077 )) -ne 0 ]; then
        echo "✗ $env_file permissions are too open: $mode (group/other access)" >&2
        echo "  Fix with: chmod 600 $env_file" >&2
        return 1
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            [A-Za-z_]*=*)
                key="${line%%=*}"
                case "$key" in
                    *[!A-Za-z0-9_]*) continue ;;
                esac
                value="${line#*=}"
                case "$value" in
                    '"'*'"') value="${value#\"}"; value="${value%\"}" ;;
                    "'"*"'") value="${value#\'}"; value="${value%\'}" ;;
                esac
                export "$key=$value"
                ;;
        esac
    done < "$env_file"
}

if [ -f .env ]; then
    echo "Loading .env file..."
    load_env_file .env || exit 1
    echo "✓ .env loaded"
else
    echo "✗ .env file not found!"
    echo "  Please create a .env file with SSH configuration."
    exit 1
fi

# Host keys used to verify the remote server (same file the backend uses)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SSH_KNOWN_HOSTS=${SSH_KNOWN_HOSTS:-$SCRIPT_DIR/backend/ssh_known_hosts}

echo ""
echo "Checking SSH Configuration..."
echo ""

# Check required environment variables
REQUIRED_VARS=("SSH_USER" "SSH_HOST" "SSH_KEY_PATH")
MISSING_VARS=()

for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var}" ]; then
        MISSING_VARS+=("$var")
    fi
done

if [ ${#MISSING_VARS[@]} -ne 0 ]; then
    echo "✗ Missing required environment variables:"
    for var in "${MISSING_VARS[@]}"; do
        echo "  - $var"
    done
    echo ""
    echo "Please add these variables to your .env file."
    exit 1
fi

echo "✓ Required environment variables are set:"
echo "  - SSH_USER: $SSH_USER"
echo "  - SSH_HOST: $SSH_HOST"
echo "  - SSH_PORT: ${SSH_PORT:-22} (default: 22)"
echo "  - SSH_KEY_PATH: $SSH_KEY_PATH"
echo "  - SSH_CCD_PATH: ${SSH_CCD_PATH:-/etc/openvpn/ccd/} (default)"
echo ""

# Check SSH key file exists
if [ ! -f "$SSH_KEY_PATH" ]; then
    echo "✗ SSH key file not found: $SSH_KEY_PATH"
    echo ""
    echo "Please verify the path to your SSH private key."
    exit 1
fi

echo "✓ SSH key file found: $SSH_KEY_PATH"

# Check SSH key permissions
PERMS=$(stat -c "%a" "$SSH_KEY_PATH" 2>/dev/null || stat -f "%Lp" "$SSH_KEY_PATH" 2>/dev/null || echo "000")

if [ "$PERMS" != "600" ] && [ "$PERMS" != "400" ]; then
    echo "⚠ SSH key permissions are too open: $PERMS"
    echo "  Recommended permissions: 600 or 400"
    echo "  Fixing permissions..."
    chmod 600 "$SSH_KEY_PATH"
    NEW_PERMS=$(stat -c "%a" "$SSH_KEY_PATH" 2>/dev/null || stat -f "%Lp" "$SSH_KEY_PATH" 2>/dev/null)
    if [ "$NEW_PERMS" = "600" ] || [ "$NEW_PERMS" = "400" ]; then
        echo "  ✓ Permissions fixed to $NEW_PERMS"
    else
        echo "  ✗ Failed to fix permissions. Please run: chmod 600 $SSH_KEY_PATH"
        exit 1
    fi
else
    echo "✓ SSH key permissions are correct: $PERMS"
fi

# Host key verification is required
if [ ! -f "$SSH_KNOWN_HOSTS" ]; then
    echo "✗ known_hosts file not found: $SSH_KNOWN_HOSTS"
    echo "  Generate it with:"
    echo "  ssh-keyscan -p ${SSH_PORT:-22} $SSH_HOST > $SSH_KNOWN_HOSTS"
    exit 1
fi
echo "✓ known_hosts file found: $SSH_KNOWN_HOSTS"

echo ""
echo "Testing SSH connection..."
echo ""

# Test SSH connection
if ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "echo 'SSH connection successful'" > /dev/null 2>&1; then
    echo "✓ SSH connection successful"
else
    echo "✗ SSH connection failed"
    echo ""
    echo "Attempting manual test..."
    ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "echo 'SSH connection successful'"
    echo ""
    echo "Please verify:"
    echo "  1. SSH credentials are correct"
    echo "  2. Network connectivity to $SSH_HOST"
    echo "  3. SSH server is running on $SSH_HOST:${SSH_PORT:-22}"
    echo "  4. Firewall allows SSH connections"
    exit 1
fi

echo ""
echo "Checking CCD directory access..."
echo ""

# Check CCD directory exists and is accessible
CCD_PATH=${SSH_CCD_PATH:-/etc/openvpn/ccd/}

if ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "test -d '$CCD_PATH'" > /dev/null 2>&1; then
    echo "✓ CCD directory exists: $CCD_PATH"

    # Count files in CCD directory
    FILE_COUNT=$(ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "ls -1 '$CCD_PATH' 2>/dev/null | wc -l" || echo "0")
    echo "  Found $FILE_COUNT user file(s) in CCD directory"

    # Test reading a file
    FIRST_FILE=$(ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "ls -1 '$CCD_PATH' 2>/dev/null | head -1" || echo "")

    if [ -n "$FIRST_FILE" ]; then
        if ssh -i "$SSH_KEY_PATH" -o "ConnectTimeout=10" -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" -o "StrictHostKeyChecking=yes" -p "${SSH_PORT:-22}" "$SSH_USER@$SSH_HOST" "test -f '$CCD_PATH$FIRST_FILE'" > /dev/null 2>&1; then
            echo "  ✓ File access test successful: $FIRST_FILE"
        else
            echo "  ✗ Cannot read file: $FIRST_FILE"
            echo "    The SSH user must have read access to files in $CCD_PATH"
            exit 1
        fi
    fi
else
    echo "✗ CCD directory not accessible: $CCD_PATH"
    echo ""
    echo "Please verify:"
    echo "  1. CCD directory exists on remote server"
    echo "  2. SSH user has read access to $CCD_PATH"
    echo "  3. SSH_CCD_PATH is correctly set in .env"
    exit 1
fi

echo ""
echo "========================================="
echo "✓ All checks passed!"
echo "========================================="
echo ""
echo "You can now start the Docker containers:"
echo "  docker compose up -d --build"
echo ""
echo "Or restart if already running:"
echo "  docker compose restart backend"
echo ""
