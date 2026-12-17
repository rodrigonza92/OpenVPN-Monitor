"""Audit logging utility for security events."""

import logging
from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import Request

logger = logging.getLogger(__name__)


class AuditLogger:
    """Audit logger for security events and privileged actions."""
    
    @staticmethod
    def log_login(
        username: str,
        success: bool,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        error: Optional[str] = None
    ):
        """Log login attempt.
        
        Args:
            username: Username attempting to login.
            success: Whether login was successful.
            ip_address: IP address of the request.
            user_agent: User agent string.
            error: Error message if login failed.
        """
        log_data = {
            "event_type": "LOGIN",
            "username": username,
            "success": success,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "timestamp": datetime.utcnow().isoformat(),
            "error": error
        }
        
        if success:
            logger.info(f"LOGIN_SUCCESS: {username} from {ip_address}", extra=log_data)
        else:
            logger.warning(f"LOGIN_FAILED: {username} from {ip_address} - {error}", extra=log_data)
    
    @staticmethod
    def log_api_access(
        username: str,
        endpoint: str,
        method: str,
        ip_address: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None
    ):
        """Log API endpoint access.
        
        Args:
            username: Username of authenticated user.
            endpoint: API endpoint accessed.
            method: HTTP method.
            ip_address: IP address of the request.
            params: Request parameters (sanitized).
        """
        log_data = {
            "event_type": "API_ACCESS",
            "username": username,
            "endpoint": endpoint,
            "method": method,
            "ip_address": ip_address,
            "timestamp": datetime.utcnow().isoformat(),
            "params": params
        }
        
        logger.info(f"API_ACCESS: {username} accessed {method} {endpoint}", extra=log_data)
    
    @staticmethod
    def log_privileged_action(
        username: str,
        action: str,
        target: str,
        ip_address: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log privileged action.
        
        Args:
            username: Username performing the action.
            action: Type of action (e.g., KILL_CLIENT, EXPORT_LOGS).
            target: Target of the action (e.g., client common name).
            ip_address: IP address of the request.
            details: Additional details about the action.
        """
        log_data = {
            "event_type": "PRIVILEGED_ACTION",
            "username": username,
            "action": action,
            "target": target,
            "ip_address": ip_address,
            "timestamp": datetime.utcnow().isoformat(),
            "details": details
        }
        
        logger.warning(f"PRIVILEGED_ACTION: {username} performed {action} on {target}", extra=log_data)
    
    @staticmethod
    def log_websocket_connection(
        username: str,
        connected: bool,
        ip_address: Optional[str] = None,
        error: Optional[str] = None
    ):
        """Log WebSocket connection attempt.
        
        Args:
            username: Username attempting to connect.
            connected: Whether connection was successful.
            ip_address: IP address of the request.
            error: Error message if connection failed.
        """
        log_data = {
            "event_type": "WEBSOCKET_CONNECTION",
            "username": username,
            "connected": connected,
            "ip_address": ip_address,
            "timestamp": datetime.utcnow().isoformat(),
            "error": error
        }
        
        if connected:
            logger.info(f"WEBSOCKET_CONNECTED: {username} from {ip_address}", extra=log_data)
        else:
            logger.warning(f"WEBSOCKET_DISCONNECTED: {username} from {ip_address} - {error}", extra=log_data)
    
    @staticmethod
    def log_rate_limit_exceeded(
        ip_address: Optional[str] = None,
        endpoint: Optional[str] = None
    ):
        """Log rate limit exceeded.
        
        Args:
            ip_address: IP address that exceeded rate limit.
            endpoint: Endpoint that was rate limited.
        """
        log_data = {
            "event_type": "RATE_LIMIT_EXCEEDED",
            "ip_address": ip_address,
            "endpoint": endpoint,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.warning(f"RATE_LIMIT_EXCEEDED: {ip_address} on {endpoint}", extra=log_data)
    
    @staticmethod
    def log_unauthorized_access(
        ip_address: Optional[str] = None,
        endpoint: Optional[str] = None,
        reason: Optional[str] = None
    ):
        """Log unauthorized access attempt.
        
        Args:
            ip_address: IP address of unauthorized attempt.
            endpoint: Endpoint that was accessed.
            reason: Reason for denial (e.g., invalid token, insufficient permissions).
        """
        log_data = {
            "event_type": "UNAUTHORIZED_ACCESS",
            "ip_address": ip_address,
            "endpoint": endpoint,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.warning(f"UNAUTHORIZED_ACCESS: {ip_address} attempted to access {endpoint} - {reason}", extra=log_data)
    
    @staticmethod
    def get_client_info(request: Request) -> Dict[str, str]:
        """Extract client information from request.
        
        Args:
            request: FastAPI Request object.
            
        Returns:
            Dictionary with client information.
        """
        return {
            "ip_address": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent"),
            "referer": request.headers.get("referer")
        }


# Convenience functions
audit_logger = AuditLogger()
