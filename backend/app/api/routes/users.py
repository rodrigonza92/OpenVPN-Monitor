"""API endpoints for registered OpenVPN users from CCD directory."""

import logging
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Query, Request, Depends

from app.models import RegisteredUser, RegisteredUsersResponse, UserRoute, UserActivity, UserActivityResponse
from app.services import ccd_service
from app.services.connection_log_service import get_user_activity
from app.auth.dependencies import require_vpn_monitor_admin
from app.limiter import limiter
from app.models import UserFilterParams

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", response_model=RegisteredUsersResponse)
@limiter.limit("120/minute")
async def get_registered_users(
    request: Request,
    params: UserFilterParams = Depends(),
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Get paginated registered users from CCD directory.
    
    Query Parameters:
        status: Filter users by status (enabled/disabled/all)
        search: Search users by common name (case-insensitive)
        refresh: Force cache refresh (default: False)
        limit: Maximum number of users to return (default: 100, max: 1000)
        offset: Number of users to skip for pagination (default: 0)
    
    Returns:
        RegisteredUsersResponse with filtered and paginated user list.
    
    Requires VPN_MONITOR_ADMIN role.
    """
    try:
        users_data = ccd_service.get_all_users(force_refresh=params.refresh)
        
        users = users_data['users']
        
        if params.status and params.status != 'all':
            if params.status == 'enabled':
                users = [u for u in users if u['enabled']]
            else:
                users = [u for u in users if not u['enabled']]
        
        if params.search:
            search_lower = params.search.lower()
            users = [u for u in users if search_lower in u['common_name'].lower()]
        
        sort_desc = params.sort_order == 'desc'
        if params.sort_by == 'common_name':
            users.sort(key=lambda u: u['common_name'].lower(), reverse=sort_desc)
        elif params.sort_by == 'enabled':
            users.sort(key=lambda u: u['enabled'], reverse=sort_desc)
        elif params.sort_by == 'virtual_ip':
            users.sort(key=lambda u: (u['virtual_ip'] or '').lower(), reverse=sort_desc)
        elif params.sort_by == 'file_size':
            users.sort(key=lambda u: u['file_size'] or 0, reverse=sort_desc)
        elif params.sort_by == 'last_modified':
            users.sort(key=lambda u: u['last_modified'] or '', reverse=sort_desc)
        elif params.sort_by == 'routes_count':
            users.sort(key=lambda u: len(u['routes']), reverse=sort_desc)
        
        total_filtered = len(users)
        enabled_count = len([u for u in users if u['enabled']])
        disabled_count = len([u for u in users if not u['enabled']])
        users = users[params.offset:params.offset + params.limit]
        
        registered_users = [
            RegisteredUser(
                filename=u['filename'],
                common_name=u['common_name'],
                enabled=u['enabled'],
                virtual_ip=u['virtual_ip'],
                virtual_netmask=u['virtual_netmask'],
                routes=[UserRoute(**r) for r in u['routes']],
                raw_config=u['raw_config'],
                file_size=u['file_size'],
                last_modified=u['last_modified']
            )
            for u in users
        ]
        
        return RegisteredUsersResponse(
            users=registered_users,
            total=total_filtered,
            enabled_count=enabled_count,
            disabled_count=disabled_count,
            timestamp=users_data['timestamp'],
            cache_ttl=users_data['cache_ttl'],
            limit=params.limit,
            offset=params.offset
        )
        
    except Exception as e:
        logger.error(f"Error fetching registered users: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/activity", response_model=UserActivityResponse)
@limiter.limit("60/minute")
async def get_usage_analytics(
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin),
    range: int = Query(30, ge=1, le=365, description="Number of days to analyze (1-365)"),
    limit: int = Query(100, ge=1, le=500, description="Maximum users to return (1-500)"),
):
    """Get aggregated connection activity stats per user.

    Returns per-user metrics: connection count, active sessions, traffic,
    last seen, and average duration within the specified time window.

    Query Parameters:
        range: Analysis window in days (default: 30, max: 365).
        limit: Max users to return (default: 100, max: 500).

    Returns:
        UserActivityResponse with sorted user activity data.
    """
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=range)

        all_ccd_users = None
        try:
            ccd_data = ccd_service.get_all_users()
            all_ccd_users = [u['common_name'] for u in ccd_data['users']]
        except Exception as ccd_err:
            logger.warning("Could not fetch CCD users for activity merge: %s", ccd_err)

        users_data = get_user_activity(range_days=range, all_users=all_ccd_users)
        limited = users_data[:limit]

        activities = [
            UserActivity(
                common_name=u['common_name'],
                total_connections=u['total_connections'],
                active_connections=u['active_connections'],
                total_bytes=u['total_bytes'],
                last_seen=u['last_seen'],
                avg_duration_seconds=u['avg_duration_seconds'],
                days_since_last_seen=u['days_since_last_seen'],
            )
            for u in limited
        ]

        return UserActivityResponse(
            users=activities,
            total=len(users_data),
            range_days=range,
            start_time=start.isoformat(),
            end_time=end.isoformat(),
        )

    except Exception as e:
        logger.error(f"Error fetching user activity: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/{common_name}", response_model=RegisteredUser)
@limiter.limit("120/minute")
async def get_user_details(
    common_name: str,
    request: Request,
    current_user: dict = Depends(require_vpn_monitor_admin)
):
    """Get detailed configuration for a specific user.
    
    Args:
        common_name: The common name of the user (with or without _deshabilitado suffix)
    
    Returns:
        RegisteredUser with full configuration details.
    
    Requires VPN_MONITOR_ADMIN role.
    """
    try:
        user_data = ccd_service.get_user_by_name(common_name)
        
        if not user_data:
            raise HTTPException(status_code=404, detail=f"User '{common_name}' not found")
        
        return RegisteredUser(
            filename=user_data['filename'],
            common_name=user_data['common_name'],
            enabled=user_data['enabled'],
            virtual_ip=user_data['virtual_ip'],
            virtual_netmask=user_data['virtual_netmask'],
            routes=[UserRoute(**r) for r in user_data['routes']],
            raw_config=user_data['raw_config'],
            file_size=user_data['file_size'],
            last_modified=user_data['last_modified']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching user details for {common_name}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
