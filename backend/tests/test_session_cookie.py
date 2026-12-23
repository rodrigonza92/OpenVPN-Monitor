"""C5 (tranche 4): the JWT lives in an HttpOnly session cookie.

The browser must never hold the token: POST /api/auth/login sets ``ovpn_session``
(HttpOnly) plus the readable double-submit CSRF cookie ``ovpn_csrf`` and returns
no token in the body. Requests authenticated by the session cookie must present
``X-CSRF-Token`` on mutating methods; Bearer stays accepted everywhere.

Everything runs through the real routes and the real auth dependencies with the
real limiter wiring (the pattern of test_auth_mode_response.py): only the
routers are re-mounted on a small FastAPI app, with the same prefixes app.main
uses. The WebSocket tests drive the real app object from app.main.
"""

import logging

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.routes.auth import router as auth_router
from app.api.routes import auth as auth_routes
from app.api.routes.config import router as config_router
from app.api.routes.kill import router as kill_router
from app.auth.jwt_handler import JWTHandler
from app.config import settings
from app.limiter import limiter

ADMIN_USER = "admin"
ADMIN_PASSWORD = "test-only-strong-password-123"
AUDIT_LOGGER_NAME = "app.utils.audit_logger"


def _test_app() -> FastAPI:
    """Mount the real routers the way app.main wires the real app: the limiter
    instance on ``app.state`` and a handler for ``RateLimitExceeded`` so mounted
    rate-limited routes stay honest."""
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
    app.include_router(config_router, prefix="/api/config", tags=["config"])
    app.include_router(kill_router, prefix="/api", tags=["kill"])
    return app


@pytest.fixture(autouse=True)
def _fresh_limiter():
    """The login and kill routes are rate limited per client IP, and the
    TestClient always connects from the same address. Note that routes/auth.py
    declares its own Limiter instance, so both storages must be reset."""
    limiter.reset()
    auth_routes.limiter.reset()
    yield
    limiter.reset()
    auth_routes.limiter.reset()


@pytest.fixture(autouse=True)
def _auto_cookie_mode(monkeypatch):
    """Most cookie tests exercise the per-request ``auto`` decision; the safe
    production default (``true``) is covered explicitly below."""
    monkeypatch.setattr(settings, "session_cookie_secure", "auto")


@pytest.fixture(autouse=True)
def _local_admin_is_authorized(monkeypatch):
    """LocalAuthClient puts the local admin in the group ``admin``; a real
    deployment lists that group in AUTHORIZED_GROUPS. The suite default is
    ``["vpn-admins"]``, so authorize both here."""
    monkeypatch.setattr(
        settings, "authorized_groups", ["vpn-admins", "admin"]
    )


def _login(client: TestClient, **kwargs):
    return client.post(
        "/api/auth/login",
        json={"username": ADMIN_USER, "password": ADMIN_PASSWORD},
        **kwargs,
    )


def _cookie_header(response, name) -> str:
    for header in response.headers.get_list("set-cookie"):
        if header.lower().startswith(name + "="):
            return header
    return ""


def _cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1]


# --- S1: configuration ------------------------------------------------------


def test_session_cookie_settings_have_the_contract_defaults(make_settings):
    s = make_settings()

    assert s.session_cookie_name == "ovpn_session"
    # MO-02: Secure is the safe default so production cannot silently omit it.
    assert s.session_cookie_secure == "true"
    assert s.session_cookie_samesite == "strict"
    assert s.csrf_cookie_name == "ovpn_csrf"
    assert s.forwarded_allow_ips == ""
    assert s.trusted_proxy_hops == 1


@pytest.mark.parametrize("value", ["auto", "true", "false"])
def test_session_cookie_secure_accepts_auto_true_false(make_settings, value):
    assert make_settings(session_cookie_secure=value).session_cookie_secure == value


@pytest.mark.parametrize("value", ["yes", "1", "Auto", ""])
def test_session_cookie_secure_rejects_anything_else(make_settings, value):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(session_cookie_secure=value)

    assert "SESSION_COOKIE_SECURE" in str(excinfo.value)


@pytest.mark.parametrize("value", ["*", "testclient,*", "127.0.0.1,*"])
def test_forwarded_allow_ips_rejects_wildcard(make_settings, value):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(forwarded_allow_ips=value)

    assert "FORWARDED_ALLOW_IPS" in str(excinfo.value)


@pytest.mark.parametrize("value", [0, -1])
def test_trusted_proxy_hops_rejects_non_positive(make_settings, value):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(trusted_proxy_hops=value)

    assert "TRUSTED_PROXY_HOPS" in str(excinfo.value)


@pytest.mark.parametrize("value", [1, 2, 3])
def test_trusted_proxy_hops_accepts_positive(make_settings, value):
    assert make_settings(trusted_proxy_hops=value).trusted_proxy_hops == value


# --- S2: login sets both cookies and returns no token ----------------------


def test_login_sets_httponly_strict_session_cookie_and_no_token_in_body():
    client = TestClient(_test_app())

    response = _login(client)

    assert response.status_code == 200
    body = response.json()
    # The JWT travels only in the cookie, never in the response body.
    assert set(body) == {
        "username", "display_name", "email", "groups", "expires_in",
    }
    assert body["username"] == ADMIN_USER

    expected_max_age = settings.jwt_expiration_minutes * 60
    header = _cookie_header(response, settings.session_cookie_name)
    assert header, "login must set the session cookie"
    token = _cookie_value(header)
    # It really is the JWT.
    assert token.count(".") == 2
    assert "HttpOnly" in header
    assert "SameSite=strict" in header
    assert "Path=/" in header
    assert f"Max-Age={expected_max_age}" in header
    assert body["expires_in"] == expected_max_age
    # Plain http must not mark the cookie Secure.
    assert "Secure" not in header


def test_login_sets_readable_csrf_cookie_with_the_same_attributes():
    client = TestClient(_test_app())

    response = _login(client)

    assert response.status_code == 200
    expected_max_age = settings.jwt_expiration_minutes * 60
    session_header = _cookie_header(response, settings.session_cookie_name)
    csrf_header = _cookie_header(response, settings.csrf_cookie_name)
    assert csrf_header, "login must set the CSRF cookie"
    csrf_token = _cookie_value(csrf_header)
    # Random double-submit value, not the session token, and readable by the page.
    assert csrf_token
    assert csrf_token != _cookie_value(session_header)
    assert "HttpOnly" not in csrf_header
    assert "SameSite=strict" in csrf_header
    assert "Path=/" in csrf_header
    assert f"Max-Age={expected_max_age}" in csrf_header
    assert "Secure" not in csrf_header


def test_session_cookie_is_secure_on_https():
    client = TestClient(_test_app(), base_url="https://testserver")

    response = _login(client)

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)
    assert "Secure" in _cookie_header(response, settings.csrf_cookie_name)


def test_session_cookie_is_secure_behind_trusted_https_forwarding_proxy(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "testclient")
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https"})

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)
    assert "Secure" in _cookie_header(response, settings.csrf_cookie_name)


def test_direct_client_cannot_control_scheme_with_forwarded_proto(monkeypatch):
    # No proxy is configured, so the header is ignored even over plain http.
    monkeypatch.setattr(settings, "forwarded_allow_ips", "")
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https"})

    assert response.status_code == 200
    assert "Secure" not in _cookie_header(response, settings.session_cookie_name)
    assert "Secure" not in _cookie_header(response, settings.csrf_cookie_name)


def test_untrusted_peer_cannot_control_scheme_with_forwarded_proto(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "10.0.0.5")
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https"})

    assert response.status_code == 200
    assert "Secure" not in _cookie_header(response, settings.session_cookie_name)


def test_trusted_proxy_uses_the_last_configured_hop_for_forwarded_proto(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "testclient")
    client = TestClient(_test_app())

    # With one trusted proxy hop, the rightmost value is the proxy's view.
    response = _login(client, headers={"X-Forwarded-Proto": "http,https"})

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)


def test_forwarded_proto_with_fewer_values_than_hops_is_not_trusted(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "testclient")
    monkeypatch.setattr(settings, "trusted_proxy_hops", 2)
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https"})

    assert response.status_code == 200
    assert "Secure" not in _cookie_header(response, settings.session_cookie_name)


def test_forwarded_proto_respects_the_configured_hop_count(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "testclient")
    monkeypatch.setattr(settings, "trusted_proxy_hops", 2)
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https,http"})

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)


def test_session_cookie_true_forces_secure_even_over_http(monkeypatch):
    monkeypatch.setattr(settings, "session_cookie_secure", "true")
    client = TestClient(_test_app())

    response = _login(client)

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)


def test_session_cookie_false_suppresses_secure_even_on_https(monkeypatch):
    monkeypatch.setattr(settings, "session_cookie_secure", "false")
    client = TestClient(_test_app(), base_url="https://testserver")

    response = _login(client)

    assert response.status_code == 200
    assert "Secure" not in _cookie_header(response, settings.session_cookie_name)


# --- S4: cookie-authenticated reads ---------------------------------------


def test_me_with_session_cookie_only():
    client = TestClient(_test_app())
    _login(client)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "username", "display_name", "email", "groups", "expires_in",
    }
    assert body["username"] == ADMIN_USER


def test_config_endpoint_with_session_cookie_only():
    client = TestClient(_test_app())
    _login(client)

    response = client.get("/api/config/")

    assert response.status_code == 200
    assert response.json()["alert_hours"] == settings.alert_hours


def test_no_credentials_at_all_is_401_and_is_audited(caplog):
    client = TestClient(_test_app())

    with caplog.at_level(logging.WARNING, logger=AUDIT_LOGGER_NAME):
        response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired token"
    assert any(
        "Invalid or expired token" in record.getMessage()
        for record in caplog.records
    )


# --- S5: CSRF for cookie-authenticated mutations, Bearer exempt -------------

INVALID_CN = "bad name!"  # fails sanitize_common_name after auth, never the network


def _kill(client: TestClient, **kwargs):
    return client.post("/api/kill", json={"common_name": INVALID_CN}, **kwargs)


def test_bearer_get_still_accepted_without_csrf():
    client = TestClient(_test_app())
    token = _cookie_value(_cookie_header(_login(client), settings.session_cookie_name))

    response = TestClient(_test_app()).get(
        "/api/config/", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200


def test_bearer_post_still_accepted_without_csrf():
    client = TestClient(_test_app())
    token = _cookie_value(_cookie_header(_login(client), settings.session_cookie_name))

    response = TestClient(_test_app()).post(
        "/api/kill",
        json={"common_name": INVALID_CN},
        headers={"Authorization": f"Bearer {token}"},
    )

    # Auth passed (no 401/403); the request only failed CN validation.
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Common Name format"


def test_cookie_post_without_csrf_token_is_403(caplog):
    client = TestClient(_test_app())
    _login(client)

    with caplog.at_level(logging.WARNING, logger=AUDIT_LOGGER_NAME):
        response = _kill(client)

    assert response.status_code == 403
    assert response.json()["detail"] == "Missing or invalid CSRF token"
    assert any(
        "Missing or invalid CSRF token" in record.getMessage()
        for record in caplog.records
    )


def test_cookie_post_with_wrong_csrf_token_is_403():
    client = TestClient(_test_app())
    _login(client)

    response = _kill(client, headers={"X-CSRF-Token": "not-the-cookie-value"})

    assert response.status_code == 403
    assert response.json()["detail"] == "Missing or invalid CSRF token"


def test_cookie_post_with_matching_csrf_token_is_not_403():
    client = TestClient(_test_app())
    _login(client)
    csrf_token = client.cookies.get(settings.csrf_cookie_name)

    response = _kill(client, headers={"X-CSRF-Token": csrf_token})

    # CSRF passed; the request only failed CN validation.
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Common Name format"


# --- S3: logout ------------------------------------------------------------


def test_logout_clears_both_cookies_and_ends_the_session():
    client = TestClient(_test_app())
    _login(client)

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    session_header = _cookie_header(response, settings.session_cookie_name)
    csrf_header = _cookie_header(response, settings.csrf_cookie_name)
    assert session_header, "logout must delete the session cookie"
    assert csrf_header, "logout must delete the CSRF cookie"
    assert "Max-Age=0" in session_header
    assert "Max-Age=0" in csrf_header
    # The client jar dropped both cookies, so the session is really gone.
    assert client.cookies.get(settings.session_cookie_name) is None
    assert client.cookies.get(settings.csrf_cookie_name) is None
    assert client.get("/api/auth/me").status_code == 401


def test_logout_works_without_any_authentication():
    client = TestClient(_test_app())

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert _cookie_header(response, settings.session_cookie_name)
    assert _cookie_header(response, settings.csrf_cookie_name)


def test_logout_works_with_an_expired_jwt_cookie():
    client = TestClient(_test_app())
    expired_handler = JWTHandler()
    expired_handler.expiration_minutes = -1
    expired_token = expired_handler.create_token({
        "username": ADMIN_USER,
        "display_name": "Administrator",
        "email": "admin@localhost",
        "groups": ["admin"],
    })
    client.cookies.set(settings.session_cookie_name, expired_token)

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert _cookie_header(response, settings.session_cookie_name)
    assert _cookie_header(response, settings.csrf_cookie_name)


# --- S6: WebSocket accepts the cookie first, subprotocol after --------------


def _ws_client() -> TestClient:
    from app.main import app as real_app

    return TestClient(real_app)


def test_websocket_accepts_the_session_cookie():
    client = _ws_client()
    token = _cookie_value(_cookie_header(_login(client), settings.session_cookie_name))

    with client.websocket_connect(
        "/ws/clients", cookies={settings.session_cookie_name: token}
    ):
        pass


def test_websocket_falls_back_to_the_bearer_subprotocol():
    client = _ws_client()
    login_client = TestClient(_test_app())
    token = _cookie_value(
        _cookie_header(_login(login_client), settings.session_cookie_name)
    )

    with client.websocket_connect(
        "/ws/clients", subprotocols=["bearer", token]
    ):
        pass


def test_websocket_rejects_an_invalid_token():
    client = _ws_client()

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            "/ws/clients", cookies={settings.session_cookie_name: "not-a-jwt"}
        ):
            pass


def _ws_accept_message(subprotocols, cookies):
    """Drive the real ASGI app for one WS handshake and return the accept frame."""
    import asyncio

    from app.main import app as real_app

    sent = []

    async def _run():
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "path": "/ws/clients",
            "raw_path": b"/ws/clients",
            "root_path": "",
            "scheme": "ws",
            "query_string": b"",
            "headers": [
                (b"cookie", f"{name}={value}".encode())
                for name, value in cookies.items()
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "subprotocols": subprotocols,
        }
        queue = asyncio.Queue()
        await queue.put({"type": "websocket.connect"})
        await queue.put({"type": "websocket.disconnect", "code": 1000})

        async def send(message):
            sent.append(message)

        await real_app(scope, queue.get, send)

    asyncio.run(_run())
    return next((message for message in sent if message["type"] == "websocket.accept"), None)


def test_websocket_cookie_connection_does_not_force_an_unrequested_subprotocol():
    token = _cookie_value(
        _cookie_header(_login(TestClient(_test_app())), settings.session_cookie_name)
    )

    accept = _ws_accept_message([], {settings.session_cookie_name: token})

    assert accept is not None
    # Sending a Sec-WebSocket-Protocol the client did not offer makes browsers
    # fail the handshake (RFC 6455 §4.1), so cookie-only clients get None.
    assert accept.get("subprotocol") is None


def test_websocket_echoes_the_offered_bearer_subprotocol():
    token = _cookie_value(
        _cookie_header(_login(TestClient(_test_app())), settings.session_cookie_name)
    )

    accept = _ws_accept_message(["bearer", token], {})

    assert accept is not None
    assert accept.get("subprotocol") == "bearer"


def test_session_cookie_is_not_secure_when_the_trusted_hop_is_http(monkeypatch):
    monkeypatch.setattr(settings, "forwarded_allow_ips", "testclient")
    client = TestClient(_test_app())

    response = _login(client, headers={"X-Forwarded-Proto": "https,http"})

    assert response.status_code == 200
    assert "Secure" not in _cookie_header(response, settings.session_cookie_name)
    assert "Secure" not in _cookie_header(response, settings.csrf_cookie_name)


def test_production_default_marks_cookies_secure_even_over_plain_http(monkeypatch, make_settings):
    monkeypatch.setattr(settings, "session_cookie_secure", make_settings().session_cookie_secure)
    client = TestClient(_test_app())

    response = _login(client)

    assert response.status_code == 200
    assert "Secure" in _cookie_header(response, settings.session_cookie_name)
    assert "Secure" in _cookie_header(response, settings.csrf_cookie_name)


def test_invalid_bearer_with_a_valid_session_cookie_is_401_not_a_csrf_bypass():
    client = TestClient(_test_app())
    _login(client)

    response = _kill(client, headers={"Authorization": "Bearer invalid.jwt.token"})

    assert response.status_code == 401
