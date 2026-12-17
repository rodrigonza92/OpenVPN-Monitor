#!/bin/bash

# Stop Script for OpenVPN Monitor Web
# This script stops Docker containers and the SSH tunnel

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "========================================="
echo "OpenVPN Monitor Web - Shutdown"
echo "========================================="
echo ""

# Step 1: Stop Docker containers
echo "Step 1: Stopping Docker containers..."
docker compose down

# Check if containers stopped successfully
if ! docker compose ps | grep -q "Up"; then
    echo -e "${GREEN}✓${NC} Docker containers stopped"
else
    echo -e "${YELLOW}⚠${NC}  Some containers are still running"
    echo "  Current status:"
    docker compose ps
fi

# Step 2: Stop SSH tunnel (only if SSH_USER is configured)
if [ -n "$SSH_USER" ]; then
    echo ""
    echo "Step 2: Stopping SSH tunnel..."
    if [ -f ./ssh_tunnel.sh ]; then
        if ./ssh_tunnel.sh status > /dev/null 2>&1; then
            ./ssh_tunnel.sh stop
            echo -e "${GREEN}✓${NC} SSH tunnel stopped"
        else
            echo -e "${GREEN}✓${NC} SSH tunnel was not running"
        fi
    else
        echo -e "${YELLOW}⚠${NC}  ssh_tunnel.sh not found"
    fi
else
    echo ""
    echo -e "${YELLOW}⚠${NC}  SSH_USER not set, skipping SSH tunnel stop"
fi

echo ""
echo "========================================="
echo -e "${GREEN}✓${NC} Shutdown Complete!"
echo "========================================="
echo ""
echo "To start again, run:"
echo "  ./start.sh"
echo ""
