#!/bin/bash

# Complete Startup Script for OpenVPN Monitor Web
# This script starts the SSH tunnel and Docker containers in the correct order

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "========================================="
echo "OpenVPN Monitor Web - Startup"
echo "========================================="
echo ""

# Check if .env file exists
if [ ! -f .env ]; then
    echo -e "${RED}✗${NC} .env file not found!"
    echo "  Please create a .env file with your configuration."
    echo "  You can use .env.docker.example as a template."
    exit 1
fi

echo -e "${GREEN}✓${NC} Configuration file found"

# Load env vars for conditional checks.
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

load_env_file .env || exit 1

# Step 1: Check SSH configuration (only if SSH_USER is configured)
if [ -n "$SSH_USER" ]; then
    echo ""
    echo "Step 1: Checking SSH configuration..."
    if [ -f ./check-ssh-config.sh ]; then
        if ./check-ssh-config.sh > /dev/null 2>&1; then
            echo -e "${GREEN}✓${NC} SSH configuration is valid"
        else
            echo -e "${RED}✗${NC} SSH configuration check failed"
            echo "  Please run: ./check-ssh-config.sh"
            echo "  And fix any issues before continuing"
            exit 1
        fi
    else
        echo -e "${YELLOW}⚠${NC}  check-ssh-config.sh not found, skipping SSH check"
    fi

    # Step 2: Start SSH tunnel
    echo ""
    echo "Step 2: Starting SSH tunnel for OpenVPN management..."
    if [ -f ./ssh_tunnel.sh ]; then
        ./ssh_tunnel.sh start
    else
        echo -e "${RED}✗${NC} ssh_tunnel.sh not found!"
        exit 1
    fi

    # Wait a moment for tunnel to establish
    sleep 2

    # Verify tunnel is running
    if ./ssh_tunnel.sh status > /dev/null 2>&1; then
        echo -e "${GREEN}✓${NC} SSH tunnel is running"
    else
        echo -e "${RED}✗${NC} SSH tunnel failed to start"
        exit 1
    fi
else
    echo ""
    echo -e "${YELLOW}⚠${NC}  SSH_USER not set, skipping SSH tunnel setup"
fi

# Step 3: Start Docker containers
echo ""
echo "Step 3: Starting Docker containers..."
docker compose up -d --build

# Wait for containers to be healthy
echo ""
echo "Waiting for services to be healthy..."
CONTAINER="openvpn-monitor-backend"
MAX_WAIT=60
WAITED=0
HEALTHY=false
while [ $WAITED -lt $MAX_WAIT ]; do
    STATUS=$(docker inspect --format='{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null)
    if [ "$STATUS" = "healthy" ]; then
        echo -e "${GREEN}✓${NC} Backend is healthy"
        HEALTHY=true
        break
    fi
    if [ "$STATUS" = "unhealthy" ]; then
        echo -e "${RED}✗${NC} Backend is unhealthy"
        echo "  Check logs: docker compose logs backend"
        break
    fi
    if [ "$STATUS" = "starting" ] && [ $WAITED -eq 0 ]; then
        echo "  Backend is starting..."
    fi
    sleep 2
    WAITED=$((WAITED + 2))
done

if [ "$HEALTHY" = false ] && [ $WAITED -ge $MAX_WAIT ]; then
    echo -e "${YELLOW}⚠${NC}  Backend did not become healthy within $MAX_WAIT seconds"
    echo "  Check logs: docker compose logs backend"
fi

# Step 4: Display service status
echo ""
echo "========================================="
echo "Service Status"
echo "========================================="
echo ""

# Show SSH tunnel status (only if SSH_USER is configured)
if [ -n "$SSH_USER" ]; then
    echo "SSH Tunnel:"
    ./ssh_tunnel.sh status | grep -E "(Status|Local Port|Remote)" | sed 's/^/  /'
fi

# Show Docker container status
echo ""
echo "Docker Containers:"
docker compose ps

# Show recent backend logs
echo ""
echo "Recent Backend Logs:"
docker compose logs backend --tail=10 | grep -v "NO_PROXY" | tail -10

echo ""
echo "========================================="
echo -e "${GREEN}✓${NC} Startup Complete!"
echo "========================================="
echo ""
echo "Application is now running at:"
echo "  Frontend: http://localhost:5173"
echo "  Backend API: http://localhost:8001"
echo "  API Docs: disabled by default (ENABLE_DOCS=true to enable)"
echo ""
echo "To stop all services:"
echo "  ./stop.sh"
echo ""
echo "To view logs:"
echo "  docker compose logs -f"
echo "  docker compose logs -f backend"
echo "  docker compose logs -f frontend"
echo ""
