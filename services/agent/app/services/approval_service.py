
from datetime import datetime, timezone

from app.repositories.run_repository import (
    get_run,
    update_run_decision,
)


ALLOWED_PLAN_EDITS = {
    "customer_message",
    "ticket_description",
    "ticket_title",
}


def process_approval(run_id: str, request) -> dict:
    run = get_run(run_id)

    if run is None:
        raise LookupError("Run not found.")

    if run["status"] != "pending_approval":
        raise ValueError(
            f"Run cannot be reviewed from status: {run['status']}"
        )

    plan = run["plan"]

    if request.action == "edit":
        edits = request.edits or {}

        unknown_fields = set(edits) - ALLOWED_PLAN_EDITS

        if unknown_fields:
            raise ValueError(
                f"These fields cannot be edited: {sorted(unknown_fields)}"
            )

        if "customer_message" in edits:
            plan["customer_message"] = edits["customer_message"]

        if "ticket_description" in edits:
            plan["ticket"]["description"] = edits["ticket_description"]

        if "ticket_title" in edits:
            plan["ticket"]["title"] = edits["ticket_title"]

        return update_run_decision(
            run_id=run_id,
            new_status="pending_approval",
            updated_plan=plan,
            actor=request.approved_by,
            event_type="plan_edited",
            details={
                "edits": edits,
                "reason": request.reason,
            },
        )

    if request.action == "approve":
        if plan.get("safety", {}).get("hazard_detected"):
            raise ValueError(
                "Safety hazard plans cannot be approved for routine execution."
            )

        if plan.get("status") != "pending_approval":
            raise ValueError(
                "This plan is not eligible for approval."
            )

        if plan.get("evidence_gaps"):
            raise ValueError(
                "Resolve evidence gaps before approving this plan."
            )

        plan["approval"] = {
            "required": True,
            "approved": True,
            "approved_by": request.approved_by,
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "reason": request.reason,
        }

        return update_run_decision(
            run_id=run_id,
            new_status="approved",
            updated_plan=plan,
            actor=request.approved_by,
            event_type="plan_approved",
            details={"reason": request.reason},
        )

    if request.action == "reject":
        plan["approval"] = {
            "required": True,
            "approved": False,
            "approved_by": request.approved_by,
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "reason": request.reason,
        }

        return update_run_decision(
            run_id=run_id,
            new_status="rejected",
            updated_plan=plan,
            actor=request.approved_by,
            event_type="plan_rejected",
            details={"reason": request.reason},
        )

    raise ValueError("Unsupported approval action.")
