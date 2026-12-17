"""FastAPI dependencies for authentication and authorization."""

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Dict, Tuple
import hmac
import time
from app.auth.ldap_client import LDAPAuthClient
from app.auth.jwt_handler import JWTHandler
from app.config import settings
from app.utils.audit_logger import audit_logger
import logging

logger = logging.getLogger(__name__)

# Initialize authentication components
ldap_client = LDAPAuthClient()
jwt_handler = JWTHandler()
# auto_error=False: a request without an Authorization header must reach
# get_current_user so it can fall back to the session cookie (and, failing
# that, answer 401 with its own audit record instead of HTTPBearer's bare 403).
security = HTTPBearer(auto_error=False)

# Methods that mutate state: when authenticated by the session cookie they
# must present the CSRF double-submit token in the X-CSRF-Token header.
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# username -> (authorized: bool, checked_at: monotonic seconds)
_authz_cache: Dict[str, Tuple[bool, float]] = {}


def _is_still_authorized(user: Dict) -> bool:
    """Re-check group membership in the identity provider, cached briefly.

    Access was already proven at login, so on a directory error this fails
    open (using the last decision when available) to avoid locking everyone
    out during a transient outage. It fails closed when the user is found and
    is no longer in an authorized group.
    """
    if settings.auth_mode != "ldap" or settings.auth_revalidate_seconds <= 0:
        return True

    username = user.get("username")
    if not username:
        return False

    now = time.monotonic()
    cached = _authz_cache.get(username)
    if cached and (now - cached[1]) < settings.auth_revalidate_seconds:
        return cached[0]

    groups = ldap_client.get_user_groups(username)
    if groups is None:
        if cached:
            return cached[0]
        logger.warning("LDAP unreachable; allowing %s based on token claims", username)
        return True

    authorized = any(group in settings.authorized_groups for group in groups)
    _authz_cache[username] = (authorized, now)
    if not authorized:
        logger.warning("User %s is no longer in an authorized group; denying", username)
    return authorized


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    request: Request = None
) -> Dict:
    """
    Dependency to get current authenticated user from JWT token.

    The token comes from the ``Authorization: Bearer`` header when present;
    otherwise from the HttpOnly session cookie. Requests authenticated by the
    session cookie must present the CSRF double-submit token (the value of the
    CSRF cookie in the ``X-CSRF-Token`` header) on mutating methods; requests
    authenticated by Bearer are exempt.

    Args:
        credentials: HTTP Bearer credentials (None without an Authorization header)
        request: FastAPI Request object

    Returns:
        User information dictionary

    Raises:
        HTTPException: If token is invalid or user is not authorized
    """
    # Debug: Log that we are attempting to authenticate the request
    logger.debug(f"get_current_user called for endpoint: {request.url.path if request else 'unknown'}")

    token_source = "bearer"
    token = credentials.credentials if credentials else None
    if not token and request:
        token = request.cookies.get(settings.session_cookie_name)
        token_source = "cookie"

    user = jwt_handler.verify_token(token) if token else None

    if not user:
        # Log unauthorized access attempt
        if request:
            client_info = audit_logger.get_client_info(request)
            audit_logger.log_unauthorized_access(
                ip_address=client_info["ip_address"],
                endpoint=str(request.url.path),
                reason="Invalid or expired token"
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if token_source == "cookie" and request and request.method in _MUTATING_METHODS:
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name) or ""
        csrf_header = request.headers.get("X-CSRF-Token") or ""
        # compare_digest on bytes: a header with non-ASCII bytes must not 500.
        if not csrf_cookie or not hmac.compare_digest(
            csrf_cookie.encode("utf-8"), csrf_header.encode("utf-8")
        ):
            if request:
                client_info = audit_logger.get_client_info(request)
                audit_logger.log_unauthorized_access(
                    ip_address=client_info["ip_address"],
                    endpoint=str(request.url.path),
                    reason="Missing or invalid CSRF token",
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing or invalid CSRF token",
            )

    if not _is_still_authorized(user):
        if request:
            client_info = audit_logger.get_client_info(request)
            audit_logger.log_unauthorized_access(
                ip_address=client_info["ip_address"],
                endpoint=str(request.url.path),
                reason="No longer in an authorized group",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access revoked: no longer in an authorized group",
        )

    logger.debug(f"User authenticated successfully: {user.get('username', 'unknown')}")
    return user


async def require_vpn_monitor_admin(
    current_user: Dict = Depends(get_current_user),
    request: Request = None
) -> Dict:
    """
    Dependency to require VPN_MONITOR_ADMIN role.
    
    Args:
        current_user: Current authenticated user
        request: FastAPI Request object
        
    Returns:
        User information dictionary
        
    Raises:
        HTTPException: If user is not authorized
    """
    # Debug: check if the user belongs to an authorized group
    logger.debug(f"require_vpn_monitor_admin called for user: {current_user.get('username', 'unknown')}")
    logger.debug(f"User groups: {current_user.get('groups', [])}")
    logger.debug(f"Authorized groups: {settings.authorized_groups}")
    
    # Check if user has any authorized group
    user_groups = current_user.get("groups", [])
    is_authorized = any(
        group in settings.authorized_groups
        for group in user_groups
    )
    
    logger.debug(f"Is authorized: {is_authorized}")
    
    if not is_authorized:
        logger.warning(
            f"Unauthorized access attempt by user: {current_user['username']}, "
            f"Groups: {user_groups}"
        )
        # Log unauthorized access attempt
        if request:
            client_info = audit_logger.get_client_info(request)
            audit_logger.log_unauthorized_access(
                ip_address=client_info["ip_address"],
                endpoint=str(request.url.path) if request else "unknown",
                reason=f"Insufficient permissions. User groups: {user_groups}, Required: {settings.authorized_groups}"
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions. Required groups: "
                   f"{settings.authorized_groups}",
        )
    
    logger.debug(f"User {current_user.get('username', 'unknown')} authorized successfully")
    return current_user
