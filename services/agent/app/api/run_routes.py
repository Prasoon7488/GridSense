
from fastapi import APIRouter, HTTPException, Query

from app.repositories.run_repository import (
    get_run,
    list_runs,
)
from app.schemas.approval import ApprovalRequest
from app.services.approval_service import process_approval


router = APIRouter(tags=["Agent Runs"])


@router.get("/api/v1/runs")
def get_all_runs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, max_length=40),
):
    runs = list_runs(limit=limit, offset=offset, status=status)
    return {
        "success": True,
        "items": runs,
        "runs": runs,
    }


@router.get("/api/v1/runs/{run_id}")
def get_run_details(run_id: str):
    run = get_run(run_id)

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="Run not found.",
        )

    return {
        "success": True,
        "run": run,
    }


@router.post("/api/v1/runs/{run_id}/approve")
def approve_or_reject_run(
    run_id: str,
    request: ApprovalRequest,
):
    try:
        result = process_approval(run_id, request)

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Run not found.",
            )

        return {
            "success": True,
            "run": result,
        }

    except LookupError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        )
