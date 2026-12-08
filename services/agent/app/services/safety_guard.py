
from app.schemas.complaint import (
    ComplaintExtraction,
    ComplaintCategory
)


def check_safety_guard(extraction: ComplaintExtraction) -> dict:
    """
    Deterministic safety check.

    A possible electrical hazard always requires human review.
    The agent is never allowed to dispatch directly.
    """

    is_hazard = (
        extraction.safety_hazard
        or extraction.category == ComplaintCategory.HAZARD
    )

    if is_hazard:
        return {
            "escalation_required": True,
            "reason": "Potential electrical safety hazard",
            "requires_human_review": True,
            "dispatch_allowed": False
        }

    return {
        "escalation_required": False,
        "reason": None,
        "requires_human_review": extraction.requires_human_review,
        "dispatch_allowed": False
    }
