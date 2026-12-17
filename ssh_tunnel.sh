#!/bin/bash

# SSH Tunnel Script for OpenVPN Management Interface
# This script creates and maintains an SSH tunnel to the remote OpenVPN server's
# management interface (port 7505), allowing the backend to connect to 127.0.0.1:7505

set -e

# Configuration - These should match your SSH settings for CCD access
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Load .env from the script directory as data, never executed as shell code:
# only lines matching ^[A-Za-z_][A-Za-z0-9_]*= are read (surrounding single/double
# quotes are stripped) and exported; every other line (comments, blanks, junk,
# command substitutions) is ignored. Variables already present in the environment
# keep precedence over the file.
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
                if declare -p "$key" >/dev/null 2>&1; then
                    continue
                fi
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

if [ -f "$SCRIPT_DIR/.env" ]; then
    load_env_file "$SCRIPT_DIR/.env" || exit 1
fi

# No defaults for the host or the key path: the values that used to live here
# identified a real server and a real home directory inside a repository. The
# tunnel refuses to start until SSH_HOST is set, which is one line in .env.
SSH_USER=${SSH_USER:-monitorvpn}
SSH_HOST=${SSH_HOST:-}
SSH_PORT=${SSH_PORT:-22}
SSH_KEY_PATH=${SSH_KEY_PATH:-}

if [ -z "$SSH_HOST" ]; then
    echo "SSH_HOST is not set: export SSH_HOST=<openvpn-server> (or set it in .env)." >&2
    exit 1
fi
# Host keys used to verify the OpenVPN server over SSH. Defaults to the user's
# known_hosts; the backend verifies with its own file (SSH_KNOWN_HOSTS_PATH),
# so set SSH_KNOWN_HOSTS in .env if both must trust the same keys.
SSH_KNOWN_HOSTS=${SSH_KNOWN_HOSTS:-$HOME/.ssh/known_hosts}
REMOTE_PORT=7505
LOCAL_PORT=7505
# Bind to the Docker bridge gateway by default: containers on the default
# bridge reach the tunnel through that gateway, while the LAN and other host
# interfaces cannot connect to the OpenVPN management port. If the gateway
# cannot be determined, fall back to loopback (no container access).
# An explicit LOCAL_BIND_ADDRESS in the environment always wins.
docker_gw=$(docker network inspect bridge --format '{{range .IPAM.Config}}{{.Gateway}}{{end}}' 2>/dev/null || true)
LOCAL_BIND_ADDRESS=${LOCAL_BIND_ADDRESS:-${docker_gw:-127.0.0.1}}

# PID file for the SSH tunnel process
PIDFILE="/tmp/openvpn-ssh-tunnel.pid"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================="
echo "OpenVPN SSH Tunnel Manager"
echo "========================================="
echo ""

# Function to check if tunnel is running
is_tunnel_running() {
    if [ -f "$PIDFILE" ]; then
        PID=$(cat "$PIDFILE")
        if ps -p "$PID" > /dev/null 2>&1; then
            # Check if the tunnel is actually listening
            if netstat -tuln 2>/dev/null | grep -q ":$LOCAL_PORT " || ss -tuln 2>/dev/null | grep -q ":$LOCAL_PORT "; then
                return 0
            else
                # PID exists but tunnel not listening
                rm -f "$PIDFILE"
                return 1
            fi
        else
            # PID file exists but process not running
            rm -f "$PIDFILE"
            return 1
        fi
    fi
    return 1
}

# Function to start the tunnel
start_tunnel() {
    if is_tunnel_running; then
        echo -e "${GREEN}✓${NC} SSH tunnel is already running (PID: $(cat $PIDFILE))"
        return 0
    fi

    echo "Starting SSH tunnel..."
    echo "  Remote: $SSH_USER@$SSH_HOST:$REMOTE_PORT"
    echo "  Local:  $LOCAL_BIND_ADDRESS:$LOCAL_PORT"
    echo "  Key:    $SSH_KEY_PATH"

    # Check if SSH key exists
    if [ ! -f "$SSH_KEY_PATH" ]; then
        echo -e "${RED}✗${NC} SSH key not found: $SSH_KEY_PATH"
        exit 1
    fi

    # Host key verification is required: fail closed if known_hosts is missing
    if [ ! -f "$SSH_KNOWN_HOSTS" ]; then
        echo -e "${RED}✗${NC} known_hosts not found: $SSH_KNOWN_HOSTS"
        echo "  Generate it with:"
        echo "  ssh-keyscan -p $SSH_PORT $SSH_HOST > $SSH_KNOWN_HOSTS"
        exit 1
    fi

    # Check SSH key permissions
    PERMS=$(stat -c "%a" "$SSH_KEY_PATH" 2>/dev/null || stat -f "%Lp" "$SSH_KEY_PATH" 2>/dev/null)
    if [ "$PERMS" != "600" ] && [ "$PERMS" != "400" ]; then
        echo -e "${YELLOW}⚠${NC} SSH key permissions are too open: $PERMS"
        echo "  Fixing permissions..."
        chmod 600 "$SSH_KEY_PATH"
    fi

    # Start SSH tunnel in background. The identity file is optional: without
    # SSH_KEY_PATH ssh uses its own default, so -i is only added when set.
    key_args=()
    if [ -n "$SSH_KEY_PATH" ]; then
        key_args=(-i "$SSH_KEY_PATH")
    fi

    ssh -f -N \
        "${key_args[@]}" \
        -o "UserKnownHostsFile=$SSH_KNOWN_HOSTS" \
        -o "StrictHostKeyChecking=yes" \
        -o "BatchMode=yes" \
        -o "PasswordAuthentication=no" \
        -o "ExitOnForwardFailure=yes" \
        -o "ServerAliveInterval=30" \
        -o "ServerAliveCountMax=3" \
        -p "$SSH_PORT" \
        -L "$LOCAL_BIND_ADDRESS:$LOCAL_PORT:localhost:$REMOTE_PORT" \
        "$SSH_USER@$SSH_HOST"

    # Wait a moment for the tunnel to establish
    sleep 2

    # Check if tunnel is listening
    if netstat -tuln 2>/dev/null | grep -q ":$LOCAL_PORT " || ss -tuln 2>/dev/null | grep -q ":$LOCAL_PORT "; then
        # Get SSH process PID
        SSH_PID=$(ps aux | grep "ssh.*$LOCAL_PORT:localhost:$REMOTE_PORT" | grep -v grep | awk '{print $2}')
        echo "$SSH_PID" > "$PIDFILE"
        echo -e "${GREEN}✓${NC} SSH tunnel started successfully (PID: $SSH_PID)"
        echo ""
        echo "Tunnel is now active. You can verify with:"
        echo "  ./ssh_tunnel.sh status"
        return 0
    else
        echo -e "${RED}✗${NC} Failed to start SSH tunnel"
        echo "  Check SSH connection manually:"
        echo "  ssh -i $SSH_KEY_PATH -p $SSH_PORT $SSH_USER@$SSH_HOST 'echo test'"
        exit 1
    fi
}

# Function to stop the tunnel
stop_tunnel() {
    if ! is_tunnel_running; then
        echo -e "${YELLOW}⚠${NC} SSH tunnel is not running"
        rm -f "$PIDFILE"
        return 0
    fi

    PID=$(cat "$PIDFILE")
    echo "Stopping SSH tunnel (PID: $PID)..."

    kill "$PID" 2>/dev/null || true
    sleep 1

    # Force kill if still running
    if ps -p "$PID" > /dev/null 2>&1; then
        kill -9 "$PID" 2>/dev/null || true
    fi

    rm -f "$PIDFILE"

    if ! is_tunnel_running; then
        echo -e "${GREEN}✓${NC} SSH tunnel stopped successfully"
    else
        echo -e "${RED}✗${NC} Failed to stop SSH tunnel"
    fi
}

# Function to check tunnel status
status_tunnel() {
    echo "SSH Tunnel Status:"
    echo ""

    if is_tunnel_running; then
        PID=$(cat "$PIDFILE")
        echo -e "${GREEN}Status:${NC} Running"
        echo "  PID: $PID"
        echo "  Local Port: $LOCAL_PORT (binding: $LOCAL_BIND_ADDRESS)"
        echo "  Remote: $SSH_USER@$SSH_HOST:$REMOTE_PORT"
        echo ""
        echo "Connection details:"
        ps -p "$PID" -o pid,etime,command || echo "  Process info not available"
        echo ""
        echo "Port listening:"
        if command -v netstat > /dev/null 2>&1; then
            netstat -tuln | grep ":$LOCAL_PORT " || echo "  Not found"
        elif command -v ss > /dev/null 2>&1; then
            ss -tuln | grep ":$LOCAL_PORT " || echo "  Not found"
        fi
    else
        echo -e "${RED}Status:${NC} Not running"
        rm -f "$PIDFILE"
    fi
}

# Function to restart the tunnel
restart_tunnel() {
    echo "Restarting SSH tunnel..."
    stop_tunnel
    sleep 1
    start_tunnel
}

# Main script logic
case "${1:-start}" in
    start)
        start_tunnel
        ;;
    stop)
        stop_tunnel
        ;;
    restart)
        restart_tunnel
        ;;
    status)
        status_tunnel
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status}"
        echo ""
        echo "Commands:"
        echo "  start   - Start the SSH tunnel (default)"
        echo "  stop    - Stop the SSH tunnel"
        echo "  restart - Restart the SSH tunnel"
        echo "  status  - Show tunnel status"
        exit 1
        ;;
esac
