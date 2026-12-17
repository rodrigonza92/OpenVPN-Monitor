"""C8 (tranche 2): the public /api/auth/mode response must not leak
authorized_groups.

The admin-only /api/config/ endpoint still exposes them; only the pre-auth
response is reduced.
"""

from fastapi import FastAPI
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.testclient import TestClient

from app.api.routes.auth import router
from app.limiter import limiter


def _test_app() -> FastAPI:
    """Mount just the auth router the way app.main wires the real app:
    the limiter instance on ``app.state`` and a handler for
    ``RateLimitExceeded`` so mounted rate-limited routes stay honest.
    """
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(router, prefix="/api/auth", tags=["auth"])
    return app


def test_auth_mode_response_has_no_authorized_groups():
    client = TestClient(_test_app())

    response = client.get("/api/auth/mode")

    assert response.status_code == 200
    data = response.json()
    assert "authorized_groups" not in data
    # The rest of the contract is unchanged.
    assert set(data) == {"auth_mode", "mode_label"}
    assert isinstance(data["auth_mode"], str)
    assert isinstance(data["mode_label"], str)
