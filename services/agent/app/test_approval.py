
from app.repositories.run_repository import create_run
from app.schemas.approval import ApprovalRequest
from app.services.approval_service import process_approval


def create_sample_run():
    complaint = {
        "complaint_id": "TEST001",
        "text": "No electricity in Market Yard",
    }

    plan = {
        "status": "pending_approval",
        "ticket": {
            "title": "No Supply - Market Yard",
            "description": "No electricity",
        },
        "customer_message": "We are reviewing your complaint.",
        "evidence_gaps": [],
        "safety": {
            "hazard_detected": False,
            "dispatch_allowed": False,
        },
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
    }

    return create_run(complaint, plan)


def test_edit_then_approve():
    run = create_sample_run()
    run_id = run["run_id"]

    edit_request = ApprovalRequest(
        action="edit",
        approved_by="operator_01",
        reason="Clarifying customer communication",
        edits={
            "customer_message": (
                "Our operations team is reviewing your complaint."
            )
        },
    )

    edited = process_approval(run_id, edit_request)

    assert edited["status"] == "pending_approval"
    assert edited["plan"]["customer_message"] == (
        "Our operations team is reviewing your complaint."
    )

    approve_request = ApprovalRequest(
        action="approve",
        approved_by="operator_01",
        reason="Reviewed and approved",
    )

    approved = process_approval(run_id, approve_request)

    assert approved["status"] == "approved"
    assert approved["plan"]["approval"]["approved"] is True
    assert approved["plan"]["approval"]["approved_by"] == "operator_01"
    assert approved["plan"]["execution"]["dispatch_requested"] is False

    print("EDIT AND APPROVAL TEST PASSED")


def test_rejection():
    run = create_sample_run()

    request = ApprovalRequest(
        action="reject",
        approved_by="operator_02",
        reason="Insufficient operational evidence",
    )

    rejected = process_approval(run["run_id"], request)

    assert rejected["status"] == "rejected"
    assert rejected["plan"]["approval"]["approved"] is False

    print("REJECTION TEST PASSED")


def test_double_approval_blocked():
    run = create_sample_run()

    request = ApprovalRequest(
        action="approve",
        approved_by="operator_01",
    )

    process_approval(run["run_id"], request)

    try:
        process_approval(run["run_id"], request)
        raise AssertionError("Second approval should have been blocked.")
    except ValueError:
        print("DOUBLE APPROVAL TEST PASSED")


if __name__ == "__main__":
    test_edit_then_approve()
    test_rejection()
    test_double_approval_blocked()
