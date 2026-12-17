"""Stats endpoints for historical traffic data."""

from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Query, Request, Depends

from app.models import GlobalStats, ClientStats, StatsResponse
from app.database import get_db
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter

router = APIRouter()


def get_time_range(range_param: str) -> tuple[datetime, datetime]:
    """Convert range parameter to start and end timestamps.

    Args:
        range_param: Range value (24h, 7d, 30d).

    Returns:
        Tuple of (start_time, end_time).

    Raises:
        HTTPException: If range parameter is invalid.
    """
    end_time = datetime.now(timezone.utc)

    if range_param == "24h":
        start_time = end_time - timedelta(hours=24)
    elif range_param == "7d":
        start_time = end_time - timedelta(days=7)
    elif range_param == "30d":
        start_time = end_time - timedelta(days=30)
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid range parameter: {range_param}. Must be 24h, 7d, or 30d"
        )

    return start_time, end_time


@router.get("/global", response_model=StatsResponse)
@limiter.limit("100/minute")
async def get_global_stats(
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin),
    range: str = Query("24h", description="Time range: 24h, 7d, or 30d")
) -> StatsResponse:
    """Get global traffic statistics for the specified time range.

    Args:
        range: Time range for the stats.

    Returns:
        StatsResponse with global traffic data.
    """
    start_time, end_time = get_time_range(range)

    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, timestamp, bytes_in, bytes_out, client_count
            FROM global_stats
            WHERE timestamp >= ? AND timestamp <= ?
            ORDER BY timestamp ASC
        """, (start_time, end_time))

        rows = cursor.fetchall()

    data = [
        GlobalStats(
            id=row["id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            bytes_in=row["bytes_in"],
            bytes_out=row["bytes_out"],
            client_count=row["client_count"]
        )
        for row in rows
    ]

    return StatsResponse(
        data=data,
        range=range,
        start_time=start_time,
        end_time=end_time
    )


@router.get("/client/{common_name}", response_model=StatsResponse)
@limiter.limit("100/minute")
async def get_client_stats(
    common_name: str,
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin),
    range: str = Query("24h", description="Time range: 24h, 7d, or 30d")
) -> StatsResponse:
    """Get traffic statistics for a specific client.

    Args:
        common_name: Client's Common Name.
        range: Time range for the stats.

    Returns:
        StatsResponse with client traffic data.
    """
    start_time, end_time = get_time_range(range)

    with get_db() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, common_name, timestamp, bytes_received, bytes_sent
            FROM client_stats
            WHERE common_name = ? AND timestamp >= ? AND timestamp <= ?
            ORDER BY timestamp ASC
        """, (common_name, start_time, end_time))

        rows = cursor.fetchall()

    data = [
        ClientStats(
            id=row["id"],
            common_name=row["common_name"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            bytes_received=row["bytes_received"],
            bytes_sent=row["bytes_sent"]
        )
        for row in rows
    ]

    return StatsResponse(
        data=data,
        range=range,
        start_time=start_time,
        end_time=end_time
    )
