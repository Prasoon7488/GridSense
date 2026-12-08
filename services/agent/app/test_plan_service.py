
from app.services.plan_service import build_operational_plan


def sample_data():
    complaint = {
        "complaint_id": "C001",
        "text": "No electricity in Market Yard",
    }

    extraction = {
        "category": "no_supply",
        "location": "Market Yard",
        "symptom": "No electricity",
        "safety_hazard": False,
    }

    cluster = {
        "feeder_id": "F01",
        "complaint_count": 3,
        "likely_feeder_level_event": True,
    }

    priority = {
        "priority_score": 11.23,
        "priority": "medium",
        "breakdown": {
            "affected_customers": 9.23,
            "critical_facility": 0.0,
            "safety_hazard": 0.0,
            "outage_hours": 2.0,
        },
    }

    evidence = {
        "feeder_status": {
            "success": True,
            "zone": "Z1",
        },
        "forecast": {
            "success": True,
        },
        "anomalies": {
            "success": True,
        },
        "knowledge": {
            "success": True,
        },
    }

    crews = [
        {
            "crew_id": "C06",
            "zone": "Z1",
            "skill": "line",
            "status": "available",
            "base": "Coastal depot",
        }
    ]

    return complaint, extraction, cluster, priority, evidence, crews


def test_normal_plan():
    data = sample_data()

    plan = build_operational_plan(*data)

    assert plan["status"] == "pending_approval"
    assert plan["ticket"]["feeder_id"] == "F01"
    assert plan["crew_recommendation"]["recommended"] is True
    assert plan["crew_recommendation"]["crew"]["crew_id"] == "C06"
    assert plan["approval"]["required"] is True
    assert plan["approval"]["approved"] is False
    assert plan["execution"]["dispatch_requested"] is False

    print("NORMAL PLAN TEST PASSED")
    print(plan)


def test_hazard_plan():
    data = list(sample_data())

    data[1]["category"] = "hazard"
    data[1]["safety_hazard"] = True
    data[1]["symptom"] = "Fallen electrical wire"

    plan = build_operational_plan(*data)

    assert plan["status"] == "escalation_required"
    assert plan["crew_recommendation"]["recommended"] is False
    assert plan["safety"]["dispatch_allowed"] is False
    assert plan["approval"]["approved"] is False
    assert plan["execution"]["dispatch_requested"] is False

    print("HAZARD PLAN TEST PASSED")


def test_missing_crew():
    data = list(sample_data())
    data[5] = []

    plan = build_operational_plan(*data)

    assert plan["status"] == "needs_information"
    assert plan["crew_recommendation"]["recommended"] is False
    assert plan["execution"]["dispatch_requested"] is False

    print("MISSING CREW TEST PASSED")


if __name__ == "__main__":
    test_normal_plan()
    test_hazard_plan()
    test_missing_crew()
