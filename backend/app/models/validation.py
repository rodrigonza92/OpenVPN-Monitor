"""Validation models for API request parameters."""

from typing import Optional
from pydantic import BaseModel, Field, validator
from datetime import datetime
import re


SORT_FIELDS = {'common_name', 'enabled', 'virtual_ip', 'file_size', 'last_modified', 'routes_count'}
SORT_ORDERS = {'asc', 'desc'}


class UserFilterParams(BaseModel):
    """Validation model for user filtering parameters."""
    
    status: Optional[str] = Field(None, description="Filter by status: enabled, disabled, or all")
    search: Optional[str] = Field(None, description="Search by common name", max_length=100)
    refresh: bool = Field(False, description="Force cache refresh")
    limit: int = Field(100, ge=1, le=1000, description="Maximum number of users to return")
    offset: int = Field(0, ge=0, description="Number of users to skip")
    sort_by: str = Field("common_name", description="Field to sort by")
    sort_order: str = Field("asc", description="Sort order: asc or desc")
    
    @validator('sort_by')
    def validate_sort_by(cls, v):
        if v not in SORT_FIELDS:
            raise ValueError(f"sort_by must be one of: {', '.join(sorted(SORT_FIELDS))}")
        return v
    
    @validator('sort_order')
    def validate_sort_order(cls, v):
        if v not in SORT_ORDERS:
            raise ValueError("sort_order must be 'asc' or 'desc'")
        return v
    
    @validator('status')
    def validate_status(cls, v):
        if v is not None and v not in ['enabled', 'disabled', 'all']:
            raise ValueError("Status must be 'enabled', 'disabled', or 'all'")
        return v
    
    @validator('search')
    def validate_search(cls, v):
        if v is not None:
            # Sanitize search input - only allow alphanumeric, spaces, dots, underscores, hyphens
            if not re.match(r'^[a-zA-Z0-9\s._-]+$', v):
                raise ValueError("Search query contains invalid characters")
        return v


class ConnectionLogFilterParams(BaseModel):
    """Validation model for connection log filtering parameters."""
    
    user: Optional[str] = Field(None, description="Filter by common name", max_length=100)
    start_date: Optional[str] = Field(None, description="Start date (ISO format)")
    end_date: Optional[str] = Field(None, description="End date (ISO format)")
    ip_address: Optional[str] = Field(None, description="Filter by real IP address", max_length=50)
    limit: int = Field(50, ge=1, le=500, description="Records per page")
    offset: int = Field(0, ge=0, description="Page offset")
    
    @validator('user')
    def validate_user(cls, v):
        if v is not None:
            # Sanitize common name - only allow safe characters
            if not re.match(r'^[a-zA-Z0-9._-]+$', v):
                raise ValueError("Common name contains invalid characters")
        return v
    
    @validator('ip_address')
    def validate_ip_address(cls, v):
        if v is not None:
            # Basic IP validation (IPv4 or IPv6 with optional port)
            ip_pattern = r'^([0-9]{1,3}\.){3}[0-9]{1,3}(:\d{1,5})?$|^([0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(:\d{1,5})?$'
            if not re.match(ip_pattern, v):
                raise ValueError("Invalid IP address format")
        return v
    
    @validator('start_date', 'end_date')
    def validate_date(cls, v):
        if v is not None:
            try:
                # Parse ISO format date
                datetime.fromisoformat(v.replace('Z', '+00:00'))
            except ValueError:
                raise ValueError("Invalid date format. Use ISO format (e.g., '2026-03-01T00:00:00Z')")
        return v


class KillRequestValidated(BaseModel):
    """Validation model for kill client requests."""
    
    common_name: str = Field(..., description="Client's Common Name to disconnect", max_length=100)
    
    @validator('common_name')
    def validate_common_name(cls, v):
        if not v or not v.strip():
            raise ValueError("Common name cannot be empty")
        
        # Sanitize common name - only allow safe characters for OpenVPN
        if not re.match(r'^[a-zA-Z0-9._-]+$', v):
            raise ValueError("Common name contains invalid characters")
        
        return v.strip()


class WebSocketMessageValidated(BaseModel):
    """Validation model for WebSocket messages."""
    
    type: str = Field(..., description="Message type", max_length=50)
    data: Optional[dict] = Field(None, description="Message data")
    
    @validator('type')
    def validate_type(cls, v):
        allowed_types = ['update', 'error', 'ping', 'pong']
        if v not in allowed_types:
            raise ValueError(f"Invalid message type. Must be one of: {', '.join(allowed_types)}")
        return v