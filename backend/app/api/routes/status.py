"""Status endpoint for getting client connections."""

import time
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException, Request, Depends

logger = logging.getLogger(__name__)

from app.models import StatusResponse, Client, Location, AlertConfig
from app.services import openvpn_service, get_geo_many
from app.config import settings
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter

router = APIRouter()


def calculate_client_status(hours: float) -> str:
    """Calculate client status based on connection hours.
    
    Args:
        hours: Connection duration in hours.
        
    Returns:
        Status string: 'danger', 'warning', or 'normal'.
    """
    if hours >= settings.alert_hours:
        return 'danger'
    if hours >= settings.warning_hours:
        return 'warning'
    return 'normal'


def parse_status(status_data: str) -> StatusResponse:
    """Parse OpenVPN status output.

    Args:
        status_data: Raw status output from OpenVPN.

    Returns:
        StatusResponse with parsed client data.
    """
    clients = []
    total_in = 0
    total_out = 0
    now_ts = int(time.time())

    for line in status_data.splitlines():
        if line.startswith("CLIENT_LIST"):
            parts = line.split(",")
            try:
                cn = parts[1]
                real_addr = parts[2]
                bytes_in = int(parts[5])
                bytes_out = int(parts[6])
                date_str = parts[7]
                start_ts = int(parts[8])

                total_in += bytes_in
                total_out += bytes_out

                diff = now_ts - start_ts
                diff = max(0, diff)
                hours = diff // 3600
                mins = (diff % 3600) // 60
                secs = diff % 60
                duration_fmt = f"{hours:02d}:{mins:02d}:{secs:02d}"

                # Calculate status based on configured thresholds
                status = calculate_client_status(hours)

                clients.append(
                    Client(
                        common_name=cn,
                        real_address=real_addr,
                        bytes_received=bytes_in,
                        bytes_sent=bytes_out,
                        connected_since=date_str,
                        duration=duration_fmt,
                        hours=hours,
                        status=status
                    )
                )
            except (IndexError, ValueError):
                continue

    # Create alert config object
    alert_config = AlertConfig(
        alert_hours=settings.alert_hours,
        warning_hours=settings.warning_hours
    )

    return StatusResponse(
        clients=clients,
        total_in=total_in,
        total_out=total_out,
        timestamp=datetime.utcnow().isoformat() + "Z",
        config=alert_config
    )


async def enrich_with_geolocation(status: StatusResponse) -> StatusResponse:
    """Enrich client data with geolocation information.

    Resolves all client IPs through the local MaxMind database in one pass.

    Args:
        status: StatusResponse with client data.

    Returns:
        StatusResponse with geolocation data added to clients.
    """
    if not status.clients:
        return status

    # Collect all client IPs
    client_ips = [c.real_address for c in status.clients]

    # Resolve all geolocations in one pass
    geo_results = await get_geo_many(client_ips, ttl=settings.geo_ttl_seconds)

    # Assign results to clients
    for client, geo in zip(status.clients, geo_results):
        if not geo or not isinstance(geo, dict):
            continue
        if geo.get("status") == "success":
            client.location = Location(
                city=geo.get("city"),
                region=geo.get("region"),
                region_name=geo.get("regionName"),
                country=geo.get("country"),
                lat=geo.get("lat"),
                lon=geo.get("lon"),
                isp=geo.get("isp"),
                status="success",
            )
        # If status is "fail", location stays None (frontend shows "Unknown")

    return status


@router.get("/status", response_model=StatusResponse)
@limiter.limit("1000/minute")
async def get_status(
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Get current OpenVPN client status.

    Requires VPN_MONITOR_ADMIN role.
    
    Returns:
        StatusResponse with client connection data including geolocation.
    """
    try:
        status_data = openvpn_service.get_status()
        status = parse_status(status_data)
        status = await enrich_with_geolocation(status)
        return status
    except Exception as e:
        logger.error(f"Failed to get status: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
