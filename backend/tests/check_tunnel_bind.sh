#!/bin/bash
# Regression check for the SSH tunnel bind address (audit finding C2).
#
# It extracts the REAL address-selection lines from ssh_tunnel.sh and
# evaluates them in a subshell with a stubbed `docker` binary on PATH, so it
# never starts a tunnel and never talks to the real Docker daemon.
#
# Cases:
#   (a) no LOCAL_BIND_ADDRESS + working docker  -> the stub bridge gateway
#   (b) no LOCAL_BIND_ADDRESS + failing docker  -> 127.0.0.1
#   (c) LOCAL_BIND_ADDRESS exported             -> the override wins
#   (d) in every case the result is never 0.0.0.0

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TUNNEL_SCRIPT="$SCRIPT_DIR/../../ssh_tunnel.sh"

fail() {
    echo "✗ check_tunnel_bind: $1" >&2
    exit 1
}

[ -f "$TUNNEL_SCRIPT" ] || fail "ssh_tunnel.sh not found at $TUNNEL_SCRIPT"

# Extract the real address-selection lines from ssh_tunnel.sh
SELECTION_LINES=$(grep -E '^(docker_gw=|LOCAL_BIND_ADDRESS=)' "$TUNNEL_SCRIPT" || true)
[ -n "$SELECTION_LINES" ] || fail "no docker_gw/LOCAL_BIND_ADDRESS lines found in ssh_tunnel.sh"
echo "$SELECTION_LINES" | grep -q '^docker_gw=' \
    || fail "ssh_tunnel.sh does not query the docker bridge gateway"
echo "$SELECTION_LINES" | grep -q '^LOCAL_BIND_ADDRESS=' \
    || fail "ssh_tunnel.sh does not set LOCAL_BIND_ADDRESS"
if grep -q 'LOCAL_BIND_ADDRESS=0\.0\.0\.0' "$TUNNEL_SCRIPT"; then
    fail "ssh_tunnel.sh still hardcodes LOCAL_BIND_ADDRESS=0.0.0.0"
fi

run_selection() {
    # $1: stub behaviour (ok | fail); $2: LOCAL_BIND_ADDRESS override ("" = unset)
    # Prints the address selected by the real ssh_tunnel.sh lines.
    local mode="$1" override="$2" stub_dir result
    stub_dir=$(mktemp -d) || fail "mktemp failed"
    if [ "$mode" = "ok" ]; then
        printf '#!/bin/bash\n[ "$1" = network ] || exit 1\necho 172.17.0.1\n' > "$stub_dir/docker"
    else
        printf '#!/bin/bash\nexit 1\n' > "$stub_dir/docker"
    fi
    chmod +x "$stub_dir/docker"
    result=$(
        PATH="$stub_dir:$PATH" LOCAL_BIND_ADDRESS="$override" bash -c '
            if [ -z "$LOCAL_BIND_ADDRESS" ]; then unset LOCAL_BIND_ADDRESS; fi
            eval "$1"
            printf "%s" "$LOCAL_BIND_ADDRESS"
        ' _ "$SELECTION_LINES"
    )
    rm -rf "$stub_dir"
    printf '%s' "$result"
}

echo "Checking tunnel bind address selection in ssh_tunnel.sh..."

# (a) No env var, working docker: the bridge gateway from the stub wins
GOT=$(run_selection ok "")
[ "$GOT" = "172.17.0.1" ] || fail "(a) working docker: expected 172.17.0.1, got '$GOT'"
[ "$GOT" != "0.0.0.0" ] || fail "(a) bind address is 0.0.0.0"

# (b) No env var, failing docker: fall back to loopback
GOT=$(run_selection fail "")
[ "$GOT" = "127.0.0.1" ] || fail "(b) failing docker: expected 127.0.0.1, got '$GOT'"
[ "$GOT" != "0.0.0.0" ] || fail "(b) bind address is 0.0.0.0"

# (c) Explicit env override wins even when docker works
GOT=$(run_selection ok "10.9.8.7")
[ "$GOT" = "10.9.8.7" ] || fail "(c) env override: expected 10.9.8.7, got '$GOT'"
[ "$GOT" != "0.0.0.0" ] || fail "(c) bind address is 0.0.0.0"

echo "✓ check_tunnel_bind: all cases passed"
exit 0
