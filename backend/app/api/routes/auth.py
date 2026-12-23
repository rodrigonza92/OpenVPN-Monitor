"""Authentication endpoints."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from typing import Dict
from app.auth import get_auth_provider
from app.auth.dependencies import get_current_user
from app.auth.jwt_handler import JWTHandler
from app.config import settings
from app.utils.audit_logger import audit_logger
from slowapi import Limiter
from slowapi.util import get_remote_address
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


class LoginRequest(BaseModel):
    """Login request model."""
    username: str = Field(..., description="Username")
    password: str = Field(..., description="Password")


class LoginResponse(BaseModel):
    """Login response model.

    The JWT itself is never returned: it travels only in the HttpOnly session
    cookie set by the login response.
    """
    username: str
    display_name: str
    email: str
    groups: list
    expires_in: int


def _is_trusted_proxy_peer(request: Request) -> bool:
    """Whether the direct peer is in the configured proxy allowlist."""
    client = request.client
    peer = client.host if client else None
    if not peer:
        return False
    allowed = {
        token.strip()
        for token in (settings.forwarded_allow_ips or "").split(",")
        if token.strip()
    }
    return peer in allowed


def _cookie_secure(request: Request) -> bool:
    """Decide the cookies' Secure attribute for this request.

    ``SESSION_COOKIE_SECURE=true`` (the safe default) always marks them Secure;
    ``false`` forces it off. ``auto`` marks them Secure when the request is
    https directly, or when the direct peer is a configured trusted proxy and
    its ``X-Forwarded-Proto`` entry (taken ``TRUSTED_PROXY_HOPS`` entries from
    the right) is https. A direct or untrusted client cannot control it via
    headers.
    """
    mode = settings.session_cookie_secure
    if mode == "true":
        return True
    if mode == "false":
        return False
    if request.url.scheme == "https":
        return True
    if not _is_trusted_proxy_peer(request):
        return False
    forwarded_proto = request.headers.get("X-Forwarded-Proto", "")
    values = [
        value.strip().lower()
        for value in forwarded_proto.split(",")
        if value.strip()
    ]
    hops = settings.trusted_proxy_hops
    if hops < 1 or len(values) < hops:
        return False
    return values[-hops] == "https"


@router.get("/mode")
async def get_auth_mode():
    """Public endpoint to expose auth mode to the login page."""
    mode_labels = {
        "ldap": "Active Directory",
        "local": "local credentials",
    }
    return {
        "auth_mode": settings.auth_mode,
        "mode_label": mode_labels.get(settings.auth_mode, settings.auth_mode),
    }


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/minute")  # Rate limit: 5 attempts per minute
async def login(request: Request, login_request: LoginRequest, response: Response):
    """
    Authenticate the user and open an HttpOnly session.

    The JWT is set in the session cookie (never returned in the body) together
    with the CSRF double-submit cookie, which the page must echo back in
    ``X-CSRF-Token`` on cookie-authenticated mutating requests.

    Rate limited to prevent brute force attacks.
    """
    client_info = audit_logger.get_client_info(request)
    
    logger.debug("Login attempt received")
    logger.debug(f"Username: {login_request.username}")
    logger.debug(f"Client IP: {client_info['ip_address']}")
    
    try:
        # Authenticate via configured provider (LDAP or local)
        auth_provider = get_auth_provider()
        user_info = auth_provider.authenticate(login_request.username, login_request.password)

        if not user_info:
            # Don't reveal if user exists or password is wrong
            audit_logger.log_login(
                username=login_request.username,
                success=False,
                ip_address=client_info["ip_address"],
                user_agent=client_info["user_agent"],
                error="Invalid credentials"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        # Generate JWT token
        jwt_handler = JWTHandler()
        token = jwt_handler.create_token(user_info)

        # Log successful login
        audit_logger.log_login(
            username=login_request.username,
            success=True,
            ip_address=client_info["ip_address"],
            user_agent=client_info["user_agent"]
        )

        logger.info(f"User logged in successfully: {login_request.username}")

        # Both cookies share lifetime, Path, Secure and SameSite; only the
        # session cookie is HttpOnly (the page must read the CSRF value).
        cookie_max_age = settings.jwt_expiration_minutes * 60
        secure = _cookie_secure(request)
        response.set_cookie(
            settings.session_cookie_name,
            token,
            max_age=cookie_max_age,
            path="/",
            secure=secure,
            httponly=True,
            samesite=settings.session_cookie_samesite,
        )
        response.set_cookie(
            settings.csrf_cookie_name,
            secrets.token_urlsafe(32),
            max_age=cookie_max_age,
            path="/",
            secure=secure,
            httponly=False,
            samesite=settings.session_cookie_samesite,
        )

        return LoginResponse(
            username=user_info["username"],
            display_name=user_info["display_name"],
            email=user_info["email"],
            groups=user_info["groups"],
            expires_in=cookie_max_age,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        audit_logger.log_login(
            username=login_request.username,
            success=False,
            ip_address=client_info["ip_address"],
            user_agent=client_info["user_agent"],
            error=str(e)
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service error",
        )


@router.get("/me", response_model=LoginResponse)
async def get_me(current_user: Dict = Depends(get_current_user)):
    """Return the current session's user (session cookie or Bearer), or 401.

    Same fields as the login response (which no longer carries the token
    itself).
    """
    return LoginResponse(
        username=current_user["username"],
        display_name=current_user["display_name"],
        email=current_user["email"],
        groups=current_user["groups"],
        expires_in=settings.jwt_expiration_minutes * 60,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response):
    """Close the session by clearing both cookies.

    Depends only on the cookies, never on a valid JWT: the browser must be
    able to drop an expired session at any time. The deletion mirrors the
    attributes the cookies were set with so browsers that refuse to overwrite
    Secure cookies from plain responses still accept it.
    """
    secure = _cookie_secure(request)
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/",
        secure=secure,
        httponly=False,
        samesite=settings.session_cookie_samesite,
    )
    return None
