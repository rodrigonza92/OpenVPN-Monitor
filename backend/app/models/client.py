"""Pydantic models for OpenVPN client data."""

from typing import Optional
from pydantic import BaseModel, Field


class Location(BaseModel):
    """Geolocation data for a client."""

    city: Optional[str] = None
    region: Optional[str] = None
    region_name: Optional[str] = None
    country: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    isp: Optional[str] = None
    status: str = "unknown"


class AlertConfig(BaseModel):
    """Alert threshold configuration."""

    alert_hours: int = Field(..., description="Hours threshold for danger status")
    warning_hours: int = Field(..., description="Hours threshold for warning status")


class Client(BaseModel):
    """OpenVPN client connection data."""

    common_name: str = Field(..., description="Client's Common Name")
    real_address: str = Field(..., description="Client's real IP address and port")
    bytes_received: int = Field(..., description="Bytes received from client")
    bytes_sent: int = Field(..., description="Bytes sent to client")
    connected_since: str = Field(..., description="Connection start date/time")
    duration: str = Field(..., description="Connection duration in HH:MM:SS format")
    hours: float = Field(..., description="Connection duration in hours")
    location: Optional[Location] = None
    status: Optional[str] = Field(None, description="Connection status: normal, warning, or danger")


class StatusResponse(BaseModel):
    """Response containing all client status data."""

    clients: list[Client] = Field(default_factory=list, description="List of connected clients")
    total_in: int = Field(default=0, description="Total bytes received from all clients")
    total_out: int = Field(default=0, description="Total bytes sent to all clients")
    timestamp: str = Field(..., description="Timestamp of the status update")
    config: AlertConfig = Field(..., description="Alert threshold configuration")


class KillRequest(BaseModel):
    """Request to kill a client connection."""

    common_name: str = Field(..., description="Common Name of the client to disconnect")


class KillResponse(BaseModel):
    """Response from kill command."""

    success: bool = Field(..., description="Whether the kill command was successful")
    message: str = Field(..., description="Response message from the server")
