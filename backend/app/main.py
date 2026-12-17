"""Main FastAPI application for OpenVPN Monitor Web Backend."""

import asyncio
import inspect
import logging
import uuid
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, WebSocket, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logger.info("Starting main.py module import...")

from app.config import settings
logger.info("✓ app.config imported")

from app.api import api_router
logger.info("✓ app.api imported")

from app.services import openvpn_service
logger.info("✓ app.services imported")

from app.database import init_database
logger.info("✓ app.database imported")

from app.services.stats_collector import (
    collect_stats_with_retry,
    cleanup_stats_periodically
)
logger.info("✓ app.services.stats_collector imported")

from app.services.connection_log_service import cleanup_connection_logs_periodically, cleanup_orphaned_sessions, synchronize_sessions
logger.info("✓ app.services.connection_log_service imported")

from app.services.geolocation import cleanup_expired_cache
logger.info("✓ app.services.geolocation imported")

from app.auth.jwt_handler import JWTHandler
logger.info("✓ app.auth.jwt_handler imported")

from app.utils.audit_logger import audit_logger
logger.info("✓ app.utils.audit_logger imported")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers to all responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        # CSP header (Content Security Policy)
        csp = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data: https:; "
            "font-src 'self' data:; "
            "connect-src 'self' http://localhost http://localhost:5173 http://localhost:8001 ws://localhost ws://localhost:5173 ws://localhost:8001; "
            "frame-ancestors 'none';"
        )
        response.headers["Content-Security-Policy"] = csp

        return response


# Methods that mutate state: only these plus /api/auth/* requests are audited
# as API_ACCESS. Polling GETs (/api/status, /api/stats) stay out of the audit
# stream on purpose so they cannot drown real security events.
_AUDIT_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_AUDIT_AUTH_PATH_PREFIX = "/api/auth/"

# Reused across requests: JWTHandler only holds settings read at construction.
_audit_jwt_handler = JWTHandler()


def _audit_username(request: Request) -> str:
    """Resolve the JWT subject for audit logging.

    Reads the raw ``Authorization: Bearer <jwt>`` header and, failing that, the
    HttpOnly session cookie, and decodes it synchronously (the async auth
    dependency must not run from middleware).

    Returns:
        The ``sub``/``username`` claim when the token decodes, otherwise
        ``anonymous``. Never raises.
    """
    try:
        header = request.headers.get("Authorization") or ""
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            token = request.cookies.get(settings.session_cookie_name) or ""
        if not token.strip():
            return "anonymous"
        payload = _audit_jwt_handler.decode_token(token.strip())
        if not payload:
            return "anonymous"
        return str(payload.get("sub") or payload.get("username") or "anonymous")
    except Exception:
        return "anonymous"


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware to add correlation IDs and structured request logs."""

    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id

        logger.info(
            f"[{correlation_id}] Incoming request: {request.method} {request.url.path}"
        )

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id

        logger.info(
            f"[{correlation_id}] Completed request: {request.method} {request.url.path} - {response.status_code}"
        )

        # Audit only in-scope requests; the filter runs before any token work.
        if request.method in _AUDIT_METHODS or request.url.path.startswith(_AUDIT_AUTH_PATH_PREFIX):
            try:
                audit_logger.log_api_access(
                    username=_audit_username(request),
                    endpoint=request.url.path,
                    method=request.method,
                    ip_address=audit_logger.get_client_info(request)["ip_address"],
                    params=dict(request.query_params),
                )
            except Exception as audit_exc:
                # Auditing must never turn a successful response into a 500.
                logger.warning(f"[{correlation_id}] API access audit failed: {audit_exc}")

        return response


# Store connected WebSocket clients
connected_clients: List = []


async def broadcast_status():
    """Broadcast status updates to all connected WebSocket clients."""
    if not connected_clients:
        return

    try:
        status_data = openvpn_service.get_status()
        # Parse status (reuse logic from status endpoint)
        from app.api.routes.status import parse_status, enrich_with_geolocation
        status = parse_status(status_data)
        status = await enrich_with_geolocation(status)

        # Convert to dict for JSON serialization
        status_dict = status.model_dump()

        # Broadcast to all connected clients
        disconnected = []
        for client in connected_clients:
            try:
                await client.send_json({
                    "type": "update",
                    "data": status_dict
                })
            except Exception as e:
                logger.debug(f"Failed to send to WebSocket client: {e}")
                disconnected.append(client)

        # Remove disconnected clients
        for client in disconnected:
            if client in connected_clients:
                connected_clients.remove(client)
                logger.debug(f"Removed disconnected WebSocket client. Total clients: {len(connected_clients)}")

    except Exception as e:
        logger.error(f"Broadcast error: {e}")
        # On broadcast error, try to notify remaining clients
        for client in connected_clients[:]:  # Copy list to avoid modification during iteration
            try:
                await client.send_json({
                    "type": "error",
                    "message": "Server error occurred"
                })
            except Exception:
                if client in connected_clients:
                    connected_clients.remove(client)
        for client in connected_clients:
            try:
                await client.send_json({
                    "type": "error",
                    "message": "Server error occurred"
                })
            except Exception:
                pass


async def status_updater():
    """Background task to periodically broadcast status updates."""
    while True:
        await asyncio.sleep(settings.refresh_seconds)
        await broadcast_status()


async def stats_collector():
    """Background task to collect stats every configured interval."""
    while True:
        await asyncio.sleep(settings.stats_collection_interval)
        try:
            await collect_stats_with_retry(max_retries=3)
        except Exception as e:
            logger.error(f"Stats collector error: {e}")


async def session_synchronizer():
    """Background task to synchronize sessions on a configured interval."""
    while True:
        await asyncio.sleep(settings.connection_log_sync_interval)
        try:
            await synchronize_sessions()
        except Exception as e:
            logger.error(f"Session synchronizer error: {e}")


async def cleanup_geolocation_cache(interval_hours: int = 6):
    """Run geolocation cache cleanup every specified hours."""
    while True:
        await asyncio.sleep(interval_hours * 3600)
        try:
            removed = cleanup_expired_cache(max_age_seconds=7*24*3600, max_entries=5000)  # 7 days, 5000 entries
            if removed > 0:
                logger.info(f"Geolocation cache cleanup completed: {removed} entries removed")
        except Exception as e:
            logger.error(f"Geolocation cache cleanup failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan.

    Args:
        app: FastAPI application instance.
    """
    # Startup
    logger.info("Initializing database...")
    try:
        init_database()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise

    # Cleanup orphaned sessions on startup
    logger.info("Cleaning up orphaned sessions...")
    try:
        orphaned_count = cleanup_orphaned_sessions()
        if orphaned_count > 0:
            logger.info(f"Cleaned up {orphaned_count} orphaned sessions")
    except Exception as e:
        logger.error(f"Failed to cleanup orphaned sessions: {e}")

    logger.info("Starting background tasks...")
    # Decide the geolocation path now, at boot, so an operator sees either
    # "enabled: <db>" or the single "disabled: <reason>" warning in the startup
    # log instead of discovering it when someone opens the map.
    try:
        from app.services.geolocation import _init_reader

        _init_reader()
    except Exception as e:  # never block startup for an optional feature
        logger.error(f"Geolocation init failed: {e}")

    task1 = asyncio.create_task(status_updater())
    task2 = asyncio.create_task(stats_collector())
    task3 = asyncio.create_task(cleanup_stats_periodically(settings.stats_cleanup_interval_hours))
    task4 = asyncio.create_task(session_synchronizer())
    task5 = asyncio.create_task(cleanup_connection_logs_periodically(settings.connection_log_cleanup_interval_hours))
    task6 = asyncio.create_task(cleanup_geolocation_cache(6))  # Every 6 hours
    
    logger.info("Background tasks started:")
    logger.info(f"  - Status updater (every {settings.refresh_seconds}s)")
    logger.info("  - Stats collector (every 300s)")
    logger.info("  - Session synchronizer (every 30s)")
    logger.info(f"  - Stats cleanup (every {settings.stats_cleanup_interval_hours}h)")
    logger.info("  - Connection log cleanup (every 24h)")
    logger.info("  - Geolocation cache cleanup (every 6h)")

    yield

    # Shutdown
    logger.info("Starting graceful shutdown...")
    
    # Cancel background tasks with timeout
    shutdown_timeout = 10.0  # seconds
    tasks = [task1, task2, task3, task4, task5, task6]
    task_names = ["status_updater", "stats_collector", "stats_cleanup", "session_synchronizer", "connection_log_cleanup", "geolocation_cache_cleanup"]
    
    for task, name in zip(tasks, task_names):
        if not task.done():
            logger.info(f"Cancelling {name} task...")
            task.cancel()
    
    # Wait for tasks to complete with timeout
    try:
        await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=shutdown_timeout)
        logger.info("All background tasks completed gracefully")
    except asyncio.TimeoutError:
        logger.warning(f"Background tasks did not complete within {shutdown_timeout}s timeout")
        # Force termination of remaining tasks
        for task, name in zip(tasks, task_names):
            if not task.done():
                logger.warning(f"Forcing termination of {name} task")
    
    # Close OpenVPN connection pool
    try:
        openvpn_service.close_pool()
        logger.info("OpenVPN connection pool closed")
    except Exception as e:
        logger.error(f"Error closing OpenVPN connection pool: {e}")
    
    # Close all WebSocket connections
    if connected_clients:
        logger.info(f"Closing {len(connected_clients)} WebSocket connections...")
        close_tasks = []
        for client in connected_clients[:]:  # Copy list
            try:
                close_tasks.append(client.close())
            except Exception as e:
                logger.debug(f"Error closing WebSocket client: {e}")
        
        if close_tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*close_tasks, return_exceptions=True), timeout=5.0)
                logger.info("WebSocket connections closed")
            except asyncio.TimeoutError:
                logger.warning("WebSocket connections did not close within timeout")
        
        connected_clients.clear()
    
    logger.info("Shutdown complete")


# Import rate limiter from separate module to avoid circular imports
from app.limiter import limiter
logger.info("✓ app.limiter imported")

# Create FastAPI application
# Interactive API docs are disabled unless ENABLE_DOCS=true.
app = FastAPI(
    title="OpenVPN Monitor API",
    description="REST API for monitoring OpenVPN connections",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.enable_docs else None,
    redoc_url="/redoc" if settings.enable_docs else None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
)


async def _rate_limit_exceeded_handler_with_audit(
    request: Request, exc: RateLimitExceeded
):
    """Audit a rate-limit hit, then delegate to slowapi's own handler.

    slowapi 0.1.9 ships a synchronous ``_rate_limit_exceeded_handler`` that
    returns the 429 response, so its result is awaited only when it is
    awaitable. The response slowapi builds is passed through untouched.
    """
    try:
        audit_logger.log_rate_limit_exceeded(
            ip_address=audit_logger.get_client_info(request)["ip_address"],
            endpoint=request.url.path,
        )
    except Exception as audit_exc:
        # A failed audit write must never replace slowapi's 429 with a 500.
        logger.warning(f"Rate-limit audit failed: {audit_exc}")

    response = _rate_limit_exceeded_handler(request, exc)
    if inspect.isawaitable(response):
        return await response
    return response


# Configure rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler_with_audit)

# Configure request logging middleware
app.add_middleware(RequestLoggingMiddleware)

# Configure security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# Configure CORS
# Auth is a Bearer token in the Authorization header (no cookies), so
# credentialed cross-origin requests are not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
)

# Configure GZip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Include API router
app.include_router(api_router)


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "OpenVPN Monitor API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.websocket("/ws/clients")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time client status updates.

    Authentication token is taken from the HttpOnly session cookie first (the
    browser path); when the request carries no cookie, the token may still be
    passed as a WebSocket subprotocol (``Sec-WebSocket-Protocol: bearer, <JWT>``)
    so it never appears in URLs or access logs.

    Args:
        websocket: WebSocket connection instance.
    """
    client_added = False
    try:
        # Get client info
        client_host = websocket.client.host if websocket.client else None

        # Extract the JWT: session cookie first, then the offered
        # subprotocols: ["bearer", "<token>"].
        token = websocket.cookies.get(settings.session_cookie_name)
        if not token:
            subprotocols = websocket.scope.get("subprotocols") or []
            if len(subprotocols) >= 2 and subprotocols[0] == "bearer":
                token = subprotocols[1]

        # Verify token
        jwt_handler = JWTHandler()
        user = jwt_handler.verify_token(token) if token else None

        if not user:
            logger.warning("Invalid token provided for WebSocket connection")
            audit_logger.log_websocket_connection(
                username="unknown",
                connected=False,
                ip_address=client_host,
                error="Invalid token"
            )
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        # Check authorization
        user_groups = user.get("groups", [])
        is_authorized = any(
            group in settings.authorized_groups
            for group in user_groups
        )

        if not is_authorized:
            logger.warning(f"User {user.get('username', 'unknown')} not in authorized groups")
            audit_logger.log_websocket_connection(
                username=user.get("username", "unknown"),
                connected=False,
                ip_address=client_host,
                error="Unauthorized - not in required groups"
            )
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        # Only echo back a subprotocol the client actually offered: sending
        # Sec-WebSocket-Protocol for a subprotocol that was not requested makes
        # browsers fail the handshake (RFC 6455 §4.1). Cookie-authenticated
        # connections offer none, so they are accepted with subprotocol=None.
        offered_subprotocols = websocket.scope.get("subprotocols") or []
        accepted_subprotocol = "bearer" if "bearer" in offered_subprotocols else None

        await websocket.accept(subprotocol=accepted_subprotocol)
        connected_clients.append(websocket)
        client_added = True
        logger.info(f"WebSocket connected. Total clients: {len(connected_clients)}")
        
        # Log successful WebSocket connection
        audit_logger.log_websocket_connection(
            username=user.get("username", "unknown"),
            connected=True,
            ip_address=client_host
        )

        try:
            # Send initial status
            status_data = openvpn_service.get_status()
            from app.api.routes.status import parse_status, enrich_with_geolocation
            client_status = parse_status(status_data)
            client_status = await enrich_with_geolocation(client_status)
            await websocket.send_json({
                "type": "update",
                "data": client_status.model_dump()
            })

            # Keep connection alive with ping/pong
            while True:
                try:
                    # Wait for any message (ping) or timeout
                    await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                except asyncio.TimeoutError:
                    # Send ping to keep connection alive
                    try:
                        await websocket.send_json({"type": "ping"})
                    except Exception:
                        # Connection is dead
                        break
                except Exception:
                    # Any other exception means connection is closed
                    break

        except Exception as e:
            logger.error(f"WebSocket error: {e}")
        finally:
            # Ensure client is removed from list
            if websocket in connected_clients:
                connected_clients.remove(websocket)
                logger.info(f"WebSocket disconnected. Total clients: {len(connected_clients)}")
                # Log WebSocket disconnection
                audit_logger.log_websocket_connection(
                    username=user.get("username", "unknown"),
                    connected=False,
                    ip_address=client_host,
                    error="Connection closed"
                )
    
    except Exception as e:
        logger.error(f"WebSocket connection error: {e}")
        # Ensure client is removed even if error occurs during setup
        if client_added and websocket in connected_clients:
            connected_clients.remove(websocket)
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
    )
