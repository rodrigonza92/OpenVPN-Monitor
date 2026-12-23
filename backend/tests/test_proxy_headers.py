"""C4 (tranche 2): uvicorn must trust and consume X-Forwarded-For.

Two levels of proof:

1. The entrypoint starts uvicorn with ``--proxy-headers`` and a bounded
   ``--forwarded-allow-ips`` sourced from ``FORWARDED_ALLOW_IPS`` (never ``*``).
2. The mechanism itself: uvicorn's real ``ProxyHeadersMiddleware`` rewrites the
   ASGI scope so ``audit_logger.get_client_info`` records the forwarded client
   IP, and the limiter keys are per client IP.

uvicorn's proxy handling lives in the server process and cannot be exercised
through starlette's TestClient, so level 2 drives the real middleware with a
raw ASGI scope instead of faking it. Note: uvicorn 0.24 matches
``trusted_hosts`` as exact host strings, not CIDR ranges, which is why the
entrypoint resolves the frontend container IP at boot (see
``test_entrypoint_forwarded_allow_ips.py``).
"""

import asyncio
import json
from pathlib import Path

from slowapi.util import get_remote_address
from starlette.requests import Request

from app.limiter import limiter
from app.utils.audit_logger import audit_logger

BACKEND_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = BACKEND_ROOT / "docker-entrypoint.sh"


def _uvicorn_line() -> str:
    """Return the single ``exec uvicorn`` line of the entrypoint."""
    for line in ENTRYPOINT.read_text().splitlines():
        if "exec uvicorn" in line:
            return line
    return ""


def test_entrypoint_enables_proxy_headers_with_bounded_allow_list():
    line = _uvicorn_line()
    assert line, "docker-entrypoint.sh must keep a single exec uvicorn line"
    assert "--proxy-headers" in line
    assert "--forwarded-allow-ips" in line
    # uvicorn 0.24 matches this as an exact host list, so the entrypoint must
    # resolve a concrete proxy IP instead of passing a CIDR range.
    assert '--forwarded-allow-ips "$FORWARDED_IPS"' in line
    # A wildcard trust would let any direct caller forge X-Forwarded-For.
    assert "*" not in line
    # The port expansion must keep working.
    assert "${API_PORT}" in line


def test_entrypoint_exports_the_resolved_proxy_allowlist_to_the_app():
    script = ENTRYPOINT.read_text()
    assert 'export FORWARDED_ALLOW_IPS="$FORWARDED_IPS"' in script


async def _whoami(scope, receive, send):
    """Tiny ASGI app answering with audit_logger's view of the client."""
    info = audit_logger.get_client_info(Request(scope))
    body = json.dumps(info).encode()
    await send({
        "type": "http.response.start",
        "status": 200,
        "headers": [(b"content-type", b"application/json")],
    })
    await send({"type": "http.response.body", "body": body})


def _run_asgi(app, scope):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    return messages


def _scope(x_forwarded_for, client):
    headers = []
    if x_forwarded_for is not None:
        headers.append((b"x-forwarded-for", x_forwarded_for.encode("latin1")))
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/whoami",
        "raw_path": b"/whoami",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": client,
        "server": ("172.16.0.1", 8001),
    }


def _client_ip(messages):
    body = b"".join(m.get("body", b"") for m in messages)
    return json.loads(body)["ip_address"]


def test_proxy_headers_middleware_feeds_audit_logger():
    """A trusted proxy's X-Forwarded-For becomes the audited client IP."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = ProxyHeadersMiddleware(_whoami, trusted_hosts="172.16.0.5")
    messages = _run_asgi(app, _scope("203.0.113.9", ("172.16.0.5", 41000)))
    assert _client_ip(messages) == "203.0.113.9"


def test_untrusted_caller_cannot_forge_forwarded_for():
    """A caller outside the allow list keeps its own IP in the audit record."""
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = ProxyHeadersMiddleware(_whoami, trusted_hosts="172.16.0.5")
    messages = _run_asgi(app, _scope("203.0.113.9", ("192.168.1.99", 41000)))
    assert _client_ip(messages) == "192.168.1.99"


def _request_from(host):
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/api/auth/login",
        "headers": [],
        "query_string": b"",
        "client": (host, 50000),
    })


def test_limiter_key_is_per_client_ip():
    """The rate limiter keys on the (possibly forwarded) client IP."""
    assert limiter._key_func is get_remote_address

    same_again = limiter._key_func(_request_from("203.0.113.9"))
    same = limiter._key_func(_request_from("203.0.113.9"))
    other = limiter._key_func(_request_from("198.51.100.7"))

    assert same == same_again
    assert same != other
