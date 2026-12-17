"""Pydantic models for connection log."""

from typing import List, Optional
from pydantic import BaseModel, Field


class ConnectionLog(BaseModel):
    """Model representing a connection log entry."""
    
    id: int
    common_name: str = Field(..., description="Client common name")
    real_address: str = Field(..., description="Client real address (IP:port)")
    virtual_address: str = Field(..., description="Client virtual address")
    connected_since: str = Field(..., description="Connection start timestamp (ISO format)")
    connected_since_ts: int = Field(..., description="Connection start timestamp (Unix timestamp)")
    disconnected_at: Optional[str] = Field(None, description="Disconnection timestamp (ISO format)")
    bytes_received: int = Field(..., description="Total bytes received")
    bytes_sent: int = Field(..., description="Total bytes sent")
    created_at: str = Field(..., description="Record creation timestamp (ISO format)")
    updated_at: str = Field(..., description="Record update timestamp (ISO format)")


class ConnectionLogsResponse(BaseModel):
    """Model representing paginated connection logs response."""
    
    logs: List[ConnectionLog] = Field(..., description="List of connection logs")
    total: int = Field(..., description="Total number of records")
    page: int = Field(..., description="Current page number (0-based)")
    page_size: int = Field(..., description="Number of records per page")
