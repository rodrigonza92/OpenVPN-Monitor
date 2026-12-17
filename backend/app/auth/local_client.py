"""Local authentication client for single-admin setup."""

import hmac
from typing import Optional, Dict
import bcrypt as _bcrypt
from app.config import settings
import logging

logger = logging.getLogger(__name__)

# One message, no username and no cause: an operator reading the logs must not
# learn whether an account exists, and a caller must not learn it either.
AUTH_FAILED_MESSAGE = "Local auth failed"

# bcrypt only uses the first 72 bytes of the password; anything longer is
# truncated, so a 72-byte prefix would otherwise authenticate.
BCRYPT_MAX_PASSWORD_BYTES = 72


class LocalAuthClient:
    """Local authentication with a single admin user defined via env vars."""

    def __init__(self):
        self.admin_user = settings.local_admin_username
        self.admin_password = settings.local_admin_password
        self.admin_email = settings.local_admin_email
        self.admin_display = settings.local_admin_display_name

        raw = self.admin_password.encode("utf-8")
        self._admin_hash = _bcrypt.hashpw(raw, _bcrypt.gensalt()).decode("utf-8")
        logger.info(f"Local auth configured for user: {self.admin_user}")

    def authenticate(self, username: str, password: str) -> Optional[Dict]:
        logger.debug(f"Local auth attempt for user: {username}")

        # Both checks always run and in constant time for the username, so the
        # response time and the log line do not reveal which one failed.
        user_matches = isinstance(username, str) and hmac.compare_digest(
            username.encode("utf-8"), self.admin_user.encode("utf-8")
        )
        password_matches = (
            isinstance(password, str)
            and len(password.encode("utf-8")) <= BCRYPT_MAX_PASSWORD_BYTES
            and _bcrypt.checkpw(
                password.encode("utf-8"), self._admin_hash.encode("utf-8")
            )
        )

        if not (user_matches and password_matches):
            logger.warning(AUTH_FAILED_MESSAGE)
            return None

        logger.info(f"Local auth successful: {username}")
        return {
            "username": username,
            "dn": "",
            "groups": ["admin"],
            "is_authorized": True,
            "display_name": self.admin_display,
            "email": self.admin_email,
        }
