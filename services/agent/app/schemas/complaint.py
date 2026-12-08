
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from pydantic import model_validator

# Add this method inside ComplaintExtraction:

@model_validator(mode="after")
def enforce_hazard_review(self):
    if self.safety_hazard:
        self.requires_human_review = True
    return self



class ComplaintCategory(str, Enum):

    NO_SUPPLY = "no_supply"
    PARTIAL_SUPPLY = "partial_supply"
    VOLTAGE_PROBLEM = "voltage_problem"
    HAZARD = "hazard"
    BILLING = "billing"

    SERVICE_REQUEST = "service_request"
    METER = "meter"
    ACKNOWLEDGEMENT = "acknowledgement"
    UNKNOWN = "unknown"


class ComplaintExtraction(BaseModel):

    category: ComplaintCategory

    location: Optional[str] = None

    symptom: str = Field(
        min_length=1,
        max_length=500
    )

    safety_hazard: bool

    hazard_description: Optional[str] = None

    duration_hours: Optional[float] = Field(
        default=None,
        ge=0,
        le=8760
    )

    consumer_ref: Optional[str] = None

    confidence: float = Field(
        ge=0,
        le=1
    )

    requires_human_review: bool

    reasoning: str = Field(
        min_length=1,
        max_length=500
    )
