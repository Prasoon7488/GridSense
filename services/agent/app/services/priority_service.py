
from datetime import datetime, timezone
from math import log1p
from typing import Any


# Initial weights for development and testing.
# These are configurable assumptions, not official GridSense policy.
WEIGHTS = {
    "affected_customers": 2.0,
    "critical_facility": 5.0,
    "safety_hazard": 10.0,
    "outage_hours": 1.0,
}

DEFAULT_CLUSTER_WINDOW_HOURS = 6
DEFAULT_CLUSTER_THRESHOLD = 3


def parse_timestamp(value: Any) -> datetime | None:
    """Parse an ISO timestamp and normalize it to UTC."""
    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))

        # Do not silently interpret a naive timestamp as UTC.
        # The caller must supply an offset-aware timestamp.
        if parsed.tzinfo is None:
            return None

        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def cluster_complaints(
    complaints: list[dict],
    feeder_id: str,
    reference_ts: str,
    window_hours: int = DEFAULT_CLUSTER_WINDOW_HOURS,
    minimum_complaints: int = DEFAULT_CLUSTER_THRESHOLD,
) -> dict:
    """
    Group complaints for the same feeder within a time window.

    Each complaint should contain:
      complaint_id
      feeder_id
      received_ts

    Complaints without a valid feeder ID or timestamp are excluded.
    """

    reference_time = parse_timestamp(reference_ts)

    if reference_time is None:
        raise ValueError(
            "reference_ts must be a valid ISO timestamp with timezone"
        )

    if window_hours <= 0:
        raise ValueError("window_hours must be greater than zero")

    matching = []

    for complaint in complaints:
        if complaint.get("feeder_id") != feeder_id:
            continue

        complaint_time = parse_timestamp(
            complaint.get("received_ts")
        )

        if complaint_time is None:
            continue

        age_hours = (
            reference_time - complaint_time
        ).total_seconds() / 3600

        if 0 <= age_hours <= window_hours:
            matching.append(complaint)

    # Count distinct complaint IDs, not duplicate rows.
    unique_complaints = {}
    for complaint in matching:
        complaint_id = complaint.get("complaint_id")
        if complaint_id:
            unique_complaints[complaint_id] = complaint

    cluster = list(unique_complaints.values())

    unique_consumers = {
        item.get("consumer_ref")
        for item in cluster
        if item.get("consumer_ref")
    }

    return {
        "feeder_id": feeder_id,
        "window_hours": window_hours,
        "complaint_count": len(cluster),
        "unique_consumer_count": len(unique_consumers),
        "complaint_ids": list(unique_complaints.keys()),
        "likely_feeder_level_event": (
            len(cluster) >= minimum_complaints
        ),
        "minimum_complaints_required": minimum_complaints,
        "evidence_limitation": (
            "Complaint volume is an indicator, not proof of a feeder outage."
        ),
    }


def calculate_priority(
    affected_customers: int,
    critical_facility: bool,
    safety_hazard: bool,
    outage_hours: float,
) -> dict:
    """
    Calculate priority deterministically in Python.

    The LLM must never calculate or override this score.
    """

    if affected_customers < 0:
        raise ValueError("affected_customers cannot be negative")

    if outage_hours < 0:
        raise ValueError("outage_hours cannot be negative")

    breakdown = {
        "affected_customers": (
            WEIGHTS["affected_customers"]
            * log1p(affected_customers)
        ),
        "critical_facility": (
            WEIGHTS["critical_facility"]
            if critical_facility else 0.0
        ),
        "safety_hazard": (
            WEIGHTS["safety_hazard"]
            if safety_hazard else 0.0
        ),
        "outage_hours": (
            WEIGHTS["outage_hours"] * outage_hours
        ),
    }

    score = sum(breakdown.values())

    # Initial development bands. Calibrate using domain review
    # and the evaluation scenarios before production use.
    if safety_hazard:
        priority = "critical"
    elif score >= 15:
        priority = "high"
    elif score >= 7:
        priority = "medium"
    else:
        priority = "low"

    return {
        "priority_score": round(score, 3),
        "priority": priority,
        "breakdown": {
            key: round(value, 3)
            for key, value in breakdown.items()
        },
        "weights_used": WEIGHTS.copy(),
    }
