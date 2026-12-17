"""Shared fixtures for the backend test suite.

The suite is hermetic: settings come from explicit keyword arguments, never from
a `.env` file, the network or the ambient environment. `app.config` builds a
module-level `Settings()` on import, so the required values are also provided as
in-process environment defaults *before* any application module is imported.
"""

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Values used only by the import-time Settings() and as a base for tests. They
# are obviously fake and never leave the process.
_IMPORT_ENV = {
    "OPENVPN_HOST": "127.0.0.1",
    "OPENVPN_PORT": "7505",
    "API_HOST": "127.0.0.1",
    "API_PORT": "8001",
    "JWT_SECRET_KEY": "test-" + "a" * 40,
    "AUTHORIZED_GROUPS": '["vpn-admins"]',
    "CORS_ORIGINS": '["http://localhost:5173"]',
    "AUTH_MODE": "local",
    "LOCAL_ADMIN_USERNAME": "admin",
    "LOCAL_ADMIN_PASSWORD": "test-only-strong-password-123",
}

for _key, _value in _IMPORT_ENV.items():
    os.environ.setdefault(_key, _value)

from app.config import Settings  # noqa: E402  (import after the environment is ready)

BASE_KWARGS = {
    "openvpn_host": "127.0.0.1",
    "openvpn_port": 7505,
    "api_host": "127.0.0.1",
    "api_port": 8001,
    "jwt_secret_key": "test-" + "a" * 40,
    "authorized_groups": ["vpn-admins"],
    "cors_origins": ["http://localhost:5173"],
    "auth_mode": "local",
    "local_admin_password": "test-only-strong-password-123",
}


@pytest.fixture
def make_settings():
    """Build a Settings instance from explicit kwargs, ignoring any .env file."""

    def _make(**overrides) -> Settings:
        return Settings(**{**BASE_KWARGS, **overrides}, _env_file=None)

    return _make
