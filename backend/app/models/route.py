"""Pydantic models for OpenVPN routing table data."""

from typing import List
from pydantic import BaseModel, Field


class Route(BaseModel):
    """OpenVPN routing table entry."""

    virtual_address: str = Field(..., description="Virtual IP address assigned to client")
    common_name: str = Field(..., description="Client's Common Name")
    real_address: str = Field(..., description="Client's real IP address and port")
    last_ref: str = Field(..., description="Last reference time")


class RoutesResponse(BaseModel):
    """Response containing routing table data."""

    routes: List[Route] = Field(default_factory=list, description="List of routing entries")
