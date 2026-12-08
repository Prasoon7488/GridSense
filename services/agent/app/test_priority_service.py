
from app.services.priority_service import (
    cluster_complaints,
    calculate_priority,
)


def test_cluster_complaints():
    complaints = [
        {
            "complaint_id": "C001",
            "feeder_id": "F01",
            "received_ts": "2026-12-08T09:00:00+05:30",
            "consumer_ref": "M001",
        },
        {
            "complaint_id": "C002",
            "feeder_id": "F01",
            "received_ts": "2026-12-08T09:15:00+05:30",
            "consumer_ref": "M002",
        },
        {
            "complaint_id": "C003",
            "feeder_id": "F01",
            "received_ts": "2026-12-08T09:30:00+05:30",
            "consumer_ref": "M003",
        },
        {
            "complaint_id": "C004",
            "feeder_id": "F02",
            "received_ts": "2026-12-08T09:30:00+05:30",
            "consumer_ref": "M004",
        },
    ]

    result = cluster_complaints(
        complaints=complaints,
        feeder_id="F01",
        reference_ts="2026-12-08T10:00:00+05:30",
        window_hours=6,
        minimum_complaints=3,
    )

    assert result["complaint_count"] == 3
    assert result["unique_consumer_count"] == 3
    assert result["likely_feeder_level_event"] is True

    print("CLUSTER TEST PASSED")
    print(result)


def test_priority():
    result = calculate_priority(
        affected_customers=100,
        critical_facility=False,
        safety_hazard=False,
        outage_hours=2,
    )

    assert result["priority_score"] > 0
    assert result["priority"] in [
        "low",
        "medium",
        "high",
        "critical",
    ]

    print("PRIORITY TEST PASSED")
    print(result)


def test_hazard_is_critical():
    result = calculate_priority(
        affected_customers=1,
        critical_facility=False,
        safety_hazard=True,
        outage_hours=0,
    )

    assert result["priority"] == "critical"

    print("HAZARD TEST PASSED")


if __name__ == "__main__":
    test_cluster_complaints()
    test_priority()
    test_hazard_is_critical()
