"""Authentication module for OpenVPN Monitor Web Backend."""

import logging
from app.config import settings

from .ldap_client import LDAPAuthClient
from .local_client import LocalAuthClient
from .jwt_handler import JWTHandler
from .dependencies import get_current_user, require_vpn_monitor_admin

logger = logging.getLogger(__name__)


def get_auth_provider():
    """Return the appropriate auth provider based on AUTH_MODE."""
    if settings.auth_mode == "local":
        logger.debug("Using LocalAuthClient")
        return LocalAuthClient()
    logger.debug("Using LDAPAuthClient")
    return LDAPAuthClient()


__all__ = [
    "LDAPAuthClient",
    "LocalAuthClient",
    "JWTHandler",
    "get_current_user",
    "require_vpn_monitor_admin",
    "get_auth_provider",
]
