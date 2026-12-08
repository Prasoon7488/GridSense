
from datetime import datetime, timezone
from typing import Any


def recommend_crew(
    crews: list[dict],
    zone: str | None,
    required_skill: str | None = None,
) -> dict:
    """
    Recommend an available crew using the CSV snapshot.

    This is only a recommendation. It does not reserve or dispatch
    the crew. CSV availability is not guaranteed to be live.
    """

    if not zone:
        return {
            "recommended": False,
            "crew": None,
            "reason": "Zone is unknown. Human review is required.",
        }

    candidates = []

    for crew in crews:
        if str(crew.get("zone", "")).strip().lower() != zone.strip().lower():
            continue

        if str(crew.get("status", "")).strip().lower() != "available":
            continue

        if required_skill:
            crew_skill = str(crew.get("skill", "")).strip().lower()
            if required_skill.strip().lower() not in crew_skill:
                continue

        candidates.append(crew)

    if not candidates:
        return {
            "recommended": False,
            "crew": None,
            "reason": "No matching available crew found in the CSV snapshot.",
        }

    # Stable ordering makes the recommendation reproducible.
    candidates.sort(key=lambda item: str(item.get("crew_id", "")))
    selected = candidates[0]

    return {
        "recommended": True,
        "crew": {
            "crew_id": selected.get("crew_id"),
            "zone": selected.get("zone"),
            "skill": selected.get("skill"),
            "base": selected.get("base"),
        },
        "reason": (
            "First matching available crew in the CSV snapshot. "
            "Availability must be confirmed before assignment."
        ),
    }


def build_operational_plan(
    complaint: dict,
    extraction: dict,
    cluster: dict,
    priority: dict,
    evidence: dict,
    crew_records: list[dict] | None = None,
) -> dict:
    """
    Build a draft operational plan from verified evidence.

    This function does not dispatch crews or create live tickets.
    """

    crew_records = crew_records or []

    category = extraction.get("category", "unknown")
    location = extraction.get("location") or "Location not confirmed"
    symptom = extraction.get("symptom") or complaint.get("text", "")
    feeder_id = cluster.get("feeder_id")

    safety_hazard = bool(
        extraction.get("safety_hazard")
        or category == "hazard"
    )

    # A hazard must be escalated. Do not recommend routine dispatch.
    if safety_hazard:
        crew_recommendation = {
            "recommended": False,
            "crew": None,
            "reason": (
                "Potential electrical safety hazard. "
                "Escalate to the authorised control-room operator."
            ),
        }
        status = "escalation_required"
    else:
        feeder_status = evidence.get("feeder_status", {})
        feeder_data = (feeder_status.get("data") or {}).get("feeder", {})
        zone = feeder_data.get("zone") or feeder_status.get("zone")

        crew_recommendation = recommend_crew(
            crews=crew_records,
            zone=zone,
            required_skill="line",
        )

        # Do not create an approval-ready plan if essential evidence
        # is missing or the crew recommendation cannot be supported.
        if not feeder_id:
            status = "needs_information"
        elif not crew_recommendation["recommended"]:
            status = "needs_information"
        else:
            status = "pending_approval"

    forecast = evidence.get("forecast", {})
    anomalies = evidence.get("anomalies", {})
    knowledge = evidence.get("knowledge", {})
    feeder_status = evidence.get("feeder_status", {})

    evidence_gaps = []

    outage_categories = {"no_supply", "partial_supply", "voltage_problem"}
    meter_categories = {"meter", "billing"}

    if not safety_hazard:
        if not feeder_status.get("success", False):
            evidence_gaps.append("Feeder status could not be verified.")
        if category in outage_categories and not forecast.get("success", False):
            evidence_gaps.append("Forecast service unavailable or unverified.")
        if category in meter_categories and not anomalies.get("success", False):
            evidence_gaps.append("Anomaly service unavailable or unverified.")
        if not knowledge.get("success", False):
            evidence_gaps.append("Current operating procedure could not be verified.")
        if not feeder_id:
            evidence_gaps.append("Feeder ID is not confirmed.")
        if not crew_recommendation["recommended"]:
            evidence_gaps.append("No matching crew recommendation is available.")

    if evidence_gaps and not safety_hazard:
        status = "needs_information"

    ticket = {
        "ticket_id": None,
        "title": f"{category.replace('_', ' ').title()} - {location}",
        "description": symptom,
        "feeder_id": feeder_id,
        "location": location,
        "category": category,
        "priority": priority.get("priority"),
        "priority_score": priority.get("priority_score"),
        "status": "draft",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    if safety_hazard:
        customer_message = (
            "We have received your report of a possible electrical safety "
            "hazard. Please keep away from the reported area and do not "
            "touch fallen wires or electrical equipment. The report has "
            "been escalated for urgent human review."
        )
    else:
        customer_message = (
            "We have received your electricity service complaint. "
            "Our operations team is reviewing the available information. "
            "This message does not confirm a restoration time."
        )

    return {
        "status": status,
        "ticket": ticket,
        "priority": priority,
        "cluster": cluster,
        "crew_recommendation": crew_recommendation,
        "customer_message": customer_message,
        "evidence_gaps": evidence_gaps,
        "approval": {
            "required": True,
            "approved": False,
            "approved_by": None,
            "approved_at": None,
        },
        "execution": {
            "dispatch_requested": False,
            "dispatch_id": None,
        },
        "safety": {
            "hazard_detected": safety_hazard,
            "dispatch_allowed": False,
            "human_review_required": True,
        },
    }
