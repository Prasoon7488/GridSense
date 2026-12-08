
from typing import Optional

from pydantic import BaseModel, Field


class FeederStatusInput(BaseModel):
    feeder_id: str = Field(min_length=1)
    reference_ts: Optional[str] = None


class NearbyComplaintsInput(BaseModel):
    feeder_id: Optional[str] = None
    area: Optional[str] = None
    reference_ts: str
    window_hours: float = Field(default=6, gt=0, le=168)


class CrewAvailabilityInput(BaseModel):
    zone: str = Field(min_length=1)
    required_skill: Optional[str] = None


class MeterDetailsInput(BaseModel):
    meter_id: str = Field(min_length=1)


class ToolResult(BaseModel):
    success: bool
    tool_name: str
    data: Optional[dict] = None
    error: Optional[str] = None
