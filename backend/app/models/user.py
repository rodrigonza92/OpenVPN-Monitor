"""Pydantic models for registered OpenVPN users from CCD directory."""

from typing import Optional, List
from pydantic import BaseModel, Field


class UserRoute(BaseModel):
    """Route configuration for a user."""

    destination: str = Field(..., description="Destination network or host")
    netmask: str = Field(..., description="Network mask")
    gateway: Optional[str] = Field(None, description="Gateway (e.g., vpn_gateway)")


class RegisteredUser(BaseModel):
    """Registered user from CCD directory."""

    filename: str = Field(..., description="Original filename in CCD directory")
    common_name: str = Field(..., description="Clean common name (without _deshabilitado suffix)")
    enabled: bool = Field(..., description="Whether user is enabled")
    virtual_ip: Optional[str] = Field(None, description="Virtual IP address")
    virtual_netmask: Optional[str] = Field(None, description="Virtual netmask")
    routes: List[UserRoute] = Field(default_factory=list, description="Push routes")
    raw_config: Optional[str] = Field(None, description="Full file content")
    file_size: Optional[int] = Field(None, description="File size in bytes")
    last_modified: Optional[str] = Field(None, description="Last modified timestamp")


class RegisteredUsersResponse(BaseModel):
    """Response containing all registered users."""

    users: List[RegisteredUser] = Field(default_factory=list, description="List of registered users")
    total: int = Field(default=0, description="Total number of users")
    enabled_count: int = Field(default=0, description="Number of enabled users")
    disabled_count: int = Field(default=0, description="Number of disabled users")
    timestamp: str = Field(..., description="Timestamp of data retrieval")
    cache_ttl: int = Field(default=300, description="Cache time-to-live in seconds")
    limit: Optional[int] = Field(None, description="Applied limit for pagination")
    offset: Optional[int] = Field(None, description="Applied offset for pagination")
