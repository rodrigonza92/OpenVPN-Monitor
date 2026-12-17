from typing import Optional, List
from pydantic import BaseModel, Field


class UserActivity(BaseModel):
    common_name: str = Field(..., description="Client common name")
    total_connections: int = Field(..., description="Total connection sessions in period")
    active_connections: int = Field(..., description="Currently active sessions")
    total_bytes: int = Field(..., description="Total bytes transferred")
    last_seen: Optional[str] = Field(None, description="Last connection timestamp (ISO format)")
    avg_duration_seconds: Optional[float] = Field(None, description="Average session duration in seconds")
    days_since_last_seen: Optional[int] = Field(None, description="Days since last connection")


class UserActivityResponse(BaseModel):
    users: List[UserActivity] = Field(default_factory=list, description="List of user activity stats")
    total: int = Field(0, description="Total unique users with activity")
    range_days: int = Field(..., description="Number of days in the analysis window")
    start_time: str = Field(..., description="Start of analysis window (ISO format)")
    end_time: str = Field(..., description="End of analysis window (ISO format)")
