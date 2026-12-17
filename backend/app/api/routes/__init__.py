"""API routes package for OpenVPN Monitor Web Backend."""

import logging
from fastapi import APIRouter

logger = logging.getLogger(__name__)

# Debug: Log import start
logger.info("Starting to import route modules...")

from .health import router as health_router
logger.info("✓ health_router imported")

from .status import router as status_router
logger.info("✓ status_router imported")

from .routes import router as routes_router
logger.info("✓ routes_router imported")

from .kill import router as kill_router
logger.info("✓ kill_router imported")

from .stats import router as stats_router
logger.info("✓ stats_router imported")

from .logs import router as logs_router
logger.info("✓ logs_router imported")

from .config import router as config_router
logger.info("✓ config_router imported")

from .auth import router as auth_router
logger.info("✓ auth_router imported")

from .users import router as users_router
logger.info("✓ users_router imported")

# Create main API router
api_router = APIRouter(prefix="/api")

# Include all route modules
api_router.include_router(health_router)
api_router.include_router(status_router)
api_router.include_router(routes_router)
api_router.include_router(kill_router)
api_router.include_router(stats_router, prefix="/stats")
api_router.include_router(config_router, prefix="/config", tags=["config"])

# Include auth router
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])

# Include logs router and log registration
api_router.include_router(logs_router, prefix="/logs")
logger.info("Logs router registered at /api/logs")
logger.info("Config router registered at /api/config")
logger.info("Auth router registered at /api/auth")

# Include users router
api_router.include_router(users_router, prefix="/users", tags=["users"])
logger.info("Users router registered at /api/users")

__all__ = ["api_router"]
