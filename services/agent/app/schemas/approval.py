
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


class ApprovalRequest(BaseModel):
    action: Literal["approve", "reject", "edit"]

    approved_by: str = Field(min_length=2, max_length=100)

    reason: Optional[str] = Field(
        default=None,
        max_length=1000,
    )

    edits: Optional[dict] = None

    @model_validator(mode="after")
    def validate_request(self):
        if self.action == "edit" and not self.edits:
            raise ValueError(
                "Provide at least one field to edit."
            )

        if self.action == "reject" and not self.reason:
            raise ValueError(
                "A reason is required when rejecting a plan."
            )

        return self
