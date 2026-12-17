"""Routes endpoint for getting OpenVPN routing table."""

import logging

from fastapi import APIRouter, HTTPException, Request, Depends

from app.models import RoutesResponse, Route
from app.services import openvpn_service
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter

logger = logging.getLogger(__name__)

router = APIRouter()


def parse_routing_table(status_data: str) -> RoutesResponse:
    """Parse OpenVPN routing table from status output.

    Args:
        status_data: Raw status output from OpenVPN.

    Returns:
        RoutesResponse with parsed routing table data.
    """
    routes = []

    for line in status_data.splitlines():
        if line.startswith("ROUTING_TABLE"):
            parts = line.split(",")
            try:
                routes.append(
                    Route(
                        virtual_address=parts[1],
                        common_name=parts[2],
                        real_address=parts[3],
                        last_ref=parts[4],
                    )
                )
            except (IndexError, ValueError):
                continue

    return RoutesResponse(routes=routes)


@router.get("/routes", response_model=RoutesResponse)
@limiter.limit("100/minute")
async def get_routes(request: Request, current_user: dict = Depends(require_vpn_monitor_admin)):
    """Get OpenVPN routing table.

    Returns:
        RoutesResponse with routing table data.
    """
    try:
        status_data = openvpn_service.get_routing_table()
        return parse_routing_table(status_data)
    except Exception as e:
        logger.error(f"Failed to get routing table: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
