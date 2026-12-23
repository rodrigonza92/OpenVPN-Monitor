#!/bin/bash
set -e

# Fix SSH key permissions if SSH key is provided.
# The key is usually bind-mounted read-only, so chmod may fail; in that case
# the host file must already be 600. Never abort startup because of it.
SSH_KEY="${HOME:-/home/app}/.ssh/id_rsa"
if [ -f "$SSH_KEY" ]; then
    echo "SSH key found at $SSH_KEY"

    PERMS=$(stat -c "%a" "$SSH_KEY" 2>/dev/null || echo "000")
    if [ "$PERMS" != "600" ]; then
        echo "Attempting to fix SSH key permissions (currently $PERMS)..."
        chmod 600 "$SSH_KEY" 2>/dev/null || \
            echo "WARNING: could not chmod $SSH_KEY (read-only mount). Set it to 600 on the host."
    else
        echo "SSH key permissions are correct (600)"
    fi
fi

# Known hosts bootstrap (C9): the real host keys are no longer shipped in
# the repository. If SSH_HOST is configured but the known_hosts file is
# missing or empty, seed it with ssh-keyscan. That scan is NOT authenticated
# (trust-on-first-use): for production pre-seed a verified file and point
# SSH_KNOWN_HOSTS_PATH at it. Without SSH_HOST there is nothing to scan; the
# backend then refuses SSH access until a known_hosts file exists (fails
# closed), so startup is never blocked here either.
KNOWN_HOSTS_FILE="${SSH_KNOWN_HOSTS_PATH:-/app/data/ssh_known_hosts}"
if [ -n "${SSH_HOST:-}" ] && [ ! -s "$KNOWN_HOSTS_FILE" ]; then
    echo "WARNING: no SSH known_hosts at '$KNOWN_HOSTS_FILE'; seeding it from ${SSH_HOST}:${SSH_PORT:-22} with ssh-keyscan. This is trust-on-first-use (the scan is NOT authenticated): verify the fingerprint out of band, or pre-seed the file and set SSH_KNOWN_HOSTS_PATH for production." >&2
    if command -v ssh-keyscan >/dev/null 2>&1; then
        # Write to a temp file and only move it into place on success: a failed
        # scan must not leave an empty file behind (the backend would treat it
        # as a valid known_hosts and fail later with a confusing error).
        KNOWN_HOSTS_TMP="${KNOWN_HOSTS_FILE}.tmp.$$"
        mkdir -p "$(dirname "$KNOWN_HOSTS_FILE")" 2>/dev/null || true
        if ssh-keyscan -p "${SSH_PORT:-22}" -T 10 "$SSH_HOST" > "$KNOWN_HOSTS_TMP" 2>/dev/null \
            && [ -s "$KNOWN_HOSTS_TMP" ]; then
            mv "$KNOWN_HOSTS_TMP" "$KNOWN_HOSTS_FILE"
        else
            rm -f "$KNOWN_HOSTS_TMP"
        fi
    else
        echo "WARNING: ssh-keyscan is not available; '$KNOWN_HOSTS_FILE' was NOT seeded." >&2
    fi
    if [ ! -s "$KNOWN_HOSTS_FILE" ]; then
        echo "WARNING: '$KNOWN_HOSTS_FILE' is still empty; SSH access will keep failing until the file is seeded (see ssh_known_hosts.example)." >&2
    fi
fi

# Start the application.
# --proxy-headers: trust X-Forwarded-For from the reverse proxy so the login
# rate limit and the audit log record the real client IP, not nginx's.
# --forwarded-allow-ips: uvicorn compares this against the peer IP as an exact
# host list (0.24 has no CIDR support), so a range such as 172.16.0.0/12 would
# never match. When FORWARDED_ALLOW_IPS is unset we resolve the frontend
# container's IP at boot and trust exactly that peer; an explicit
# FORWARDED_ALLOW_IPS still wins. Never "*".
resolve_forwarded_allow_ips() {
    if [ -n "${FORWARDED_ALLOW_IPS:-}" ]; then
        printf '%s' "$FORWARDED_ALLOW_IPS"
        return 0
    fi

    local resolved=""
    if command -v python3 >/dev/null 2>&1; then
        resolved=$(python3 -c "import socket; print(socket.gethostbyname('frontend'))" 2>/dev/null || true)
    fi
    if [ -z "$resolved" ] && command -v getent >/dev/null 2>&1; then
        resolved=$(getent hosts frontend 2>/dev/null | head -n1 | cut -d' ' -f1 || true)
    fi

    if [ -z "$resolved" ]; then
        echo "WARNING: could not resolve the 'frontend' container; only 127.0.0.1 will be trusted for X-Forwarded-For. Set FORWARDED_ALLOW_IPS to the proxy IP." >&2
        resolved="127.0.0.1"
    fi

    printf '%s' "$resolved"
}

FORWARDED_IPS=$(resolve_forwarded_allow_ips)
case "$FORWARDED_IPS" in
    */*)
        echo "WARNING: FORWARDED_ALLOW_IPS='$FORWARDED_IPS' is a CIDR range and uvicorn 0.24 only matches exact IPs; X-Forwarded-For will NOT be trusted until it is set to the proxy IP or uvicorn is upgraded to >=0.30." >&2
        ;;
esac

# Export the resolved allowlist so app.config trusts the same proxy peers that
# uvicorn trusts for --proxy-headers (MO-02: X-Forwarded-Proto from only them).
export FORWARDED_ALLOW_IPS="$FORWARDED_IPS"

echo "Starting OpenVPN Monitor Backend..."
exec uvicorn app.main:app --host 0.0.0.0 --port ${API_PORT} --proxy-headers --forwarded-allow-ips "$FORWARDED_IPS"
