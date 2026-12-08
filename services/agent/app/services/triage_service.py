from datetime import datetime, timezone

from app.agent.agent_orchestrator import run_agent
from app.repositories.csv_repository import repository
from app.services.plan_service import build_operational_plan
from app.services.priority_service import calculate_priority, cluster_complaints
from app.services.service_clients import (
    ask_knowledge,
    get_anomaly_flags,
    get_forecast,
)
from app.tools.operational_tools import (
    get_crew_availability,
    get_feeder_status,
    get_meter_details,
    get_nearby_complaints,
)


def _as_dict(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _find_feeder(location):
    if not location:
        return None

    exact = repository.find_feeder_by_area(location)
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None

    normalized = location.strip().casefold()
    matches = []
    for feeder in repository.get_all("feeders").to_dict(orient="records"):
        areas = [area.strip() for area in str(feeder["areas"]).split(";")]
        if any(area.casefold() in normalized or normalized in area.casefold()
               for area in areas if area):
            matches.append(feeder)
    return matches[0] if len(matches) == 1 else None


def gather_triage_evidence(complaint, extraction, request_id):
    category = extraction.get("category", "unknown")
    hazard = bool(extraction.get("safety_hazard") or category == "hazard")
    if hazard:
        priority = calculate_priority(
            affected_customers=1,
            critical_facility=False,
            safety_hazard=True,
            outage_hours=extraction.get("duration_hours") or 0,
        )
        plan = build_operational_plan(
            complaint=complaint,
            extraction=extraction,
            cluster={"feeder_id": None, "complaint_count": 1},
            priority=priority,
            evidence={},
            crew_records=[],
        )
        plan["evidence"] = {}
        plan["agent_result"] = None
        return plan

    reference_ts = datetime.now(timezone.utc).isoformat()
    meter_id = complaint.get("consumer_ref") or extraction.get("consumer_ref")
    meter_result = _as_dict(get_meter_details(meter_id)) if meter_id else None

    feeder = None
    if meter_result and meter_result.get("success"):
        feeder = repository.get_feeder(meter_result["data"]["feeder_id"])
    if feeder is None:
        feeder = _find_feeder(extraction.get("location"))

    feeder_id = str(feeder["feeder_id"]) if feeder is not None else None
    feeder_status = (
        get_feeder_status(feeder_id, reference_ts)
        if feeder_id else
        {"success": False, "error": "Feeder could not be identified."}
    )
    zone = feeder.get("zone") if feeder is not None else None
    crew_result = (
        _as_dict(get_crew_availability(zone, "line"))
        if zone else {"success": False, "data": {"crews": []}}
    )
    forecast = get_forecast(feeder_id) if feeder_id else {
        "success": False, "available": False, "service": "forecast",
        "error": "Feeder could not be identified.", "degraded": True,
    }
    anomaly = get_anomaly_flags(meter_id=meter_id, feeder_id=feeder_id) if (meter_id or feeder_id) else {
        "success": False, "available": False, "service": "anomaly",
        "error": "No feeder or meter reference is available.", "degraded": True,
    }

    knowledge = ask_knowledge(
        "What approved GridSense operating procedure applies to a "
        f"{category.replace('_', ' ')} complaint? Summarize the safe next steps."
    )

    nearby = (
        _as_dict(get_nearby_complaints(
            feeder_id=feeder_id,
            area=extraction.get("location"),
            reference_ts=reference_ts,
            window_hours=6,
        ))
        if feeder_id or extraction.get("location") else
        {"success": False, "data": {"complaints": []}}
    )
    neighbor_records = (nearby.get("data") or {}).get("complaints", [])
    cluster_input = [
        {**record, "feeder_id": feeder_id}
        for record in neighbor_records
    ]
    if feeder_id:
        cluster_input.append({
            "complaint_id": complaint.get("complaint_id") or request_id,
            "consumer_ref": meter_id,
            "received_ts": reference_ts,
            "feeder_id": feeder_id,
        })
        cluster = cluster_complaints(
            cluster_input, feeder_id, reference_ts
        )
    else:
        cluster = {
            "feeder_id": None,
            "complaint_count": 1,
            "unique_consumer_count": 1,
            "likely_feeder_level_event": False,
            "evidence_limitation": "Feeder could not be identified.",
        }

    priority = calculate_priority(
        affected_customers=max(1, cluster.get("unique_consumer_count", 1)),
        critical_facility=False,
        safety_hazard=hazard,
        outage_hours=extraction.get("duration_hours") or 0,
    )
    evidence = {
        "meter": meter_result,
        "feeder_status": feeder_status,
        "nearby_complaints": nearby,
        "forecast": forecast,
        "anomalies": anomaly,
        "knowledge": knowledge,
        "crew_availability": crew_result,
    }

    crew_records = (crew_result.get("data") or {}).get("crews", [])
    plan = build_operational_plan(
        complaint=complaint,
        extraction=extraction,
        cluster=cluster,
        priority=priority,
        evidence=evidence,
        crew_records=crew_records,
    )
    plan["evidence"] = evidence

    if extraction.get("requires_human_review") and not hazard:
        plan["status"] = "needs_information"
    if category not in {"no_supply", "partial_supply", "voltage_problem", "hazard"}:
        plan["status"] = "needs_information"

    agent_result = None
    try:
        agent_result = run_agent(
            complaint.get("text", ""),
            context={
                "extraction": extraction,
                "evidence": evidence,
                "request_id": request_id,
            },
        )
    except Exception as error:
        agent_result = {
            "status": "degraded",
            "summary": "LLM tool investigation was unavailable; deterministic evidence was retained.",
            "error": type(error).__name__,
            "trace": [],
        }

    plan["agent_result"] = agent_result
    return plan
