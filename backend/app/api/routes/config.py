"""Configuration endpoint to expose alert thresholds."""

from fastapi import APIRouter, Request, Depends
from app.config import settings
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter

router = APIRouter()


@router.get("/")
@limiter.limit("50/minute")
async def get_config(request: Request, current_user: dict = Depends(require_vpn_monitor_admin)):
    """Get current alert threshold configuration.
    
    Returns:
        Dictionary with alert_hours and warning_hours from environment.
    """
    return {
        "alert_hours": settings.alert_hours,
        "warning_hours": settings.warning_hours,
        "authorized_groups": settings.authorized_groups,
    }
