"""Kill endpoint for disconnecting OpenVPN clients."""

import re
from fastapi import APIRouter, HTTPException, Request, Depends

from app.models import KillRequest, KillResponse
from app.services import openvpn_service
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter
from app.utils.audit_logger import audit_logger
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


def sanitize_common_name(common_name: str) -> str:
    """Sanitize Common Name to prevent command injection.

    Args:
        common_name: The Common Name to sanitize.

    Returns:
        Sanitized Common Name.

    Raises:
        ValueError: If Common Name contains invalid characters.
    """
    # Only allow alphanumeric, underscore, dash, dot, and at sign
    if not re.match(r'^[a-zA-Z0-9_\-\.@]+$', common_name):
        raise ValueError("Invalid Common Name format")
    return common_name


@router.post("/kill", response_model=KillResponse)
@limiter.limit("10/minute")
async def kill_client(
    request_kill: KillRequest,
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Kill an OpenVPN client connection.

    Requires VPN_MONITOR_ADMIN role.

    Args:
        request: KillRequest with common_name of client to disconnect.
        current_user: Current authenticated user.

    Returns:
        KillResponse with success status and message.
    """
    client_info = audit_logger.get_client_info(request)
    
    try:
        # Sanitize Common Name
        cn = sanitize_common_name(request_kill.common_name)

        # Send kill command
        response = openvpn_service.kill_client(cn)

        # Log the action for audit
        logger.info(
            f"Client killed by {current_user['username']}: {cn}"
        )
        
        # Log privileged action
        audit_logger.log_privileged_action(
            username=current_user['username'],
            action="KILL_CLIENT",
            target=cn,
            ip_address=client_info["ip_address"],
            details={"response": response}
        )

        return KillResponse(success=True, message=response)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Kill client failed: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
