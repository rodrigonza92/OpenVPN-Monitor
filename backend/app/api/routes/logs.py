"""Connection logs endpoint for querying and exporting session history."""

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import Response

logger = logging.getLogger(__name__)
logger.info("Starting logs.py module import...")

from app.models import ConnectionLogsResponse, ConnectionLog, ConnectionLogFilterParams
logger.info("✓ app.models imported")

from app.services.connection_log_service import query_connection_history, export_to_csv
logger.info("✓ app.services.connection_log_service imported")

from app.auth.dependencies import require_vpn_monitor_admin
logger.info("✓ app.auth.dependencies imported")

# Import from separate module to avoid circular dependency
from app.limiter import limiter
logger.info("✓ app.limiter imported")

from app.utils.audit_logger import audit_logger
logger.info("✓ app.utils.audit_logger imported")

router = APIRouter()


@router.get("/connections", response_model=ConnectionLogsResponse)
@limiter.limit("50/minute")
async def get_connection_logs(
    request: Request,
    params: ConnectionLogFilterParams = Depends(),
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Get paginated connection history with filters.

    Args:
        user: Filter by common name (partial match).
        start_date: Start date in ISO format (e.g., "2026-03-01T00:00:00Z").
        end_date: End date in ISO format (e.g., "2026-03-05T23:59:59Z").
        ip_address: Filter by real IP address (partial match).
        limit: Number of records per page (default: 50, max: 500).
        offset: Page offset for pagination (default: 0).

    Returns:
        ConnectionLogsResponse with paginated logs and total count.
    """
    try:
        # Query connection history
        logs, total = query_connection_history(
            user=params.user,
            start_date=datetime.fromisoformat(params.start_date.replace('Z', '+00:00')) if params.start_date else None,
            end_date=datetime.fromisoformat(params.end_date.replace('Z', '+00:00')) if params.end_date else None,
            ip_address=params.ip_address,
            limit=params.limit,
            offset=params.offset
        )

        # Convert to response model
        connection_logs = [
            ConnectionLog(
                id=log["id"],
                common_name=log["common_name"],
                real_address=log["real_address"],
                virtual_address=log["virtual_address"],
                connected_since=log["connected_since"],
                connected_since_ts=log["connected_since_ts"],
                disconnected_at=log["disconnected_at"],
                bytes_received=log["bytes_received"],
                bytes_sent=log["bytes_sent"],
                created_at=log["created_at"],
                updated_at=log["updated_at"]
            )
            for log in logs
        ]

        # Calculate page number
        page = params.offset // params.limit if params.limit > 0 else 0

        return ConnectionLogsResponse(
            logs=connection_logs,
            total=total,
            page=page,
            page_size=params.limit
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get connection logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve connection logs")


@router.get("/connections/export")
@limiter.limit("50/minute")
async def export_connection_logs(
    request: Request,
    params: ConnectionLogFilterParams = Depends(),
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Export connection history to CSV file.

    Args:
        user: Filter by common name (partial match).
        start_date: Start date in ISO format (e.g., "2026-03-01T00:00:00Z").
        end_date: End date in ISO format (e.g., "2026-03-05T23:59:59Z").
        ip_address: Filter by real IP address (partial match).

    Returns:
        CSV file as downloadable attachment.
    """
    try:
        # Export to CSV
        csv_data = export_to_csv(
            user=params.user,
            start_date=datetime.fromisoformat(params.start_date.replace('Z', '+00:00')) if params.start_date else None,
            end_date=datetime.fromisoformat(params.end_date.replace('Z', '+00:00')) if params.end_date else None,
            ip_address=params.ip_address
        )

        if not csv_data:
            raise HTTPException(status_code=404, detail="No connection logs found")

        # Generate filename with timestamp
        filename = f"connection_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        # Log privileged action (export)
        client_info = audit_logger.get_client_info(request)
        audit_logger.log_privileged_action(
            username=current_user['username'],
            action="EXPORT_LOGS",
            target="connection_logs",
            ip_address=client_info["ip_address"],
            details={
                "user_filter": params.user,
                "start_date": params.start_date,
                "end_date": params.end_date,
                "ip_filter": params.ip_address,
                "filename": filename
            }
        )

        # Return CSV file
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to export connection logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to export connection logs")
