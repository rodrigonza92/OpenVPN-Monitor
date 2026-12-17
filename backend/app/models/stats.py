"""Pydantic models for stats data."""

from datetime import datetime
from typing import List, Union
from pydantic import BaseModel, Field, field_serializer


class GlobalStats(BaseModel):
    """Global traffic statistics at a point in time."""

    id: int = Field(..., description="Record ID")
    timestamp: datetime = Field(..., description="Timestamp of the record")
    bytes_in: int = Field(..., description="Total bytes received")
    bytes_out: int = Field(..., description="Total bytes sent")
    client_count: int = Field(..., description="Number of connected clients")

    @field_serializer('timestamp')
    def serialize_timestamp(self, value: datetime) -> str:
        return value.isoformat()


class ClientStats(BaseModel):
    """Client-specific traffic statistics at a point in time."""

    id: int = Field(..., description="Record ID")
    common_name: str = Field(..., description="Client's Common Name")
    timestamp: datetime = Field(..., description="Timestamp of the record")
    bytes_received: int = Field(..., description="Bytes received from client")
    bytes_sent: int = Field(..., description="Bytes sent to client")

    @field_serializer('timestamp')
    def serialize_timestamp(self, value: datetime) -> str:
        return value.isoformat()


class StatsResponse(BaseModel):
    """Response containing stats data."""

    data: List[Union[GlobalStats, ClientStats]] = Field(
        default_factory=list,
        description="List of stats records"
    )
    range: str = Field(..., description="Time range requested (24h, 7d, 30d)")
    start_time: datetime = Field(..., description="Start time of the range")
    end_time: datetime = Field(..., description="End time of the range")
