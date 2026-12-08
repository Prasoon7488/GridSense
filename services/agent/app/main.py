
import os
import re
import uuid
import logging

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.api.run_routes import router as run_router
from app.repositories.run_repository import (
    initialize_database,
    create_run,
    list_runs,
)


# ---------------------------------------------------------
# 1. APPLICATION CONFIGURATION
# ---------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gridsense-agent")

APP_NAME = "GridSense Operations Agent"
APP_VERSION = os.getenv("AGENT_VERSION", "1.0.0")

AGENT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = AGENT_ROOT.parents[1]
DATA_DIR = PROJECT_ROOT / "data" / "raw"

REQUIRED_DATA_FILES = [
    "complaints.csv",
    "complaints_labelled_examples.csv",
    "crews.csv",
    "outage_events.csv",
    "feeders.csv",
    "meters.csv",
]


# ---------------------------------------------------------
# 2. STARTUP AND SHUTDOWN
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s", APP_NAME)

    try:
        initialize_database()
        logger.info("Agent PostgreSQL database connection is ready.")
    except Exception:
        logger.exception("Could not initialize Agent database.")
        raise

    yield

    logger.info("Shutting down %s", APP_NAME)


# ---------------------------------------------------------
# 3. CREATE FASTAPI APPLICATION
# ---------------------------------------------------------

app = FastAPI(
    title=APP_NAME,
    description=(
        "GridSense Agentic AI service for complaint triage, "
        "evidence gathering, operational planning and human approval."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)


# ---------------------------------------------------------
# 4. REQUEST ID MIDDLEWARE
# ---------------------------------------------------------

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

    request.state.request_id = request_id

    response = await call_next(request)

    response.headers["X-Request-ID"] = request_id

    return response


# ---------------------------------------------------------
# 5. REQUEST SCHEMA
# ---------------------------------------------------------

class TriageRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    complaint_text: str = Field(
        min_length=3,
        max_length=5000,
        validation_alias=AliasChoices("complaint_text", "text"),
    )

    complaint_id: Optional[str] = None

    consumer_ref: Optional[str] = None

    area_text: Optional[str] = None

    channel: Optional[str] = "api"


# ---------------------------------------------------------
# 6. ROOT ENDPOINT
# ---------------------------------------------------------

@app.get("/")
def root():
    return {
        "success": True,
        "service": APP_NAME,
        "version": APP_VERSION,
        "message": "GridSense Agent is running.",
        "docs": "/docs",
    }


# ---------------------------------------------------------
# 7. HEALTH ENDPOINT
# ---------------------------------------------------------

@app.get("/health")
def health():
    return {
        "success": True,
        "service": "agent",
        "status": "healthy",
    }


# ---------------------------------------------------------
# 8. READINESS ENDPOINT
# ---------------------------------------------------------

@app.get("/ready")
def readiness():
    missing_files = [
        filename
        for filename in REQUIRED_DATA_FILES
        if not (DATA_DIR / filename).exists()
    ]

    database_ready = False

    try:
        initialize_database()
        database_ready = True
    except Exception:
        logger.exception("Database readiness check failed.")

    ready = database_ready and not missing_files

    return {
        "success": ready,
        "service": "agent",
        "ready": ready,
        "database_ready": database_ready,
        "data_directory": str(DATA_DIR),
        "missing_data_files": missing_files,
    }


# ---------------------------------------------------------
# 9. MODEL INFORMATION ENDPOINT
# ---------------------------------------------------------

@app.get("/model-info")
def model_info():
    return {
        "success": True,
        "service": "agent",
        "llm_provider": "groq",
        "llm_model": os.getenv(
            "GROQ_MODEL",
            "not_configured",
        ),
        "embedding_model": os.getenv(
            "EMBEDDING_MODEL",
            "not_configured",
        ),
        "agent_version": APP_VERSION,
    }


def fallback_extraction(complaint_text: str) -> dict:
    """Fail closed when the LLM provider is missing or unavailable."""
    hazard = bool(re.search(
        r"\b(fallen wire|live wire|exposed wire|electric shock|"
        r"sparks?|electrical fire|burning electrical|electrocut)\b",
        complaint_text,
        flags=re.IGNORECASE,
    ))
    from app.schemas.complaint import ComplaintExtraction

    return ComplaintExtraction(
        category="hazard" if hazard else "unknown",
        location=None,
        symptom=complaint_text[:500],
        safety_hazard=hazard,
        hazard_description="Possible electrical danger" if hazard else None,
        duration_hours=None,
        consumer_ref=None,
        confidence=0,
        requires_human_review=True,
        reasoning="Automated extraction was unavailable; manual review is required.",
    ).model_dump(mode="json")


# ---------------------------------------------------------
# 10. COMPLAINT TRIAGE ENDPOINT
# ---------------------------------------------------------

@app.post("/api/v1/triage")
def triage_complaint(
    payload: TriageRequest,
    request: Request,
):
    """
    Extract complaint information and run the evidence-gathering agent.

    Extract the complaint, gather local and service evidence, calculate
    priority, and persist a human-reviewable draft. This route never dispatches.
    """

    request_id = request.state.request_id

    try:
        from app.services.complaint_extractor import extract_complaint
        from app.services.safety_guard import check_safety_guard

        from app.schemas.complaint import ComplaintExtraction
        from app.services.triage_service import gather_triage_evidence

        extraction_error = None
        try:
            extraction = extract_complaint(payload.complaint_text)
            extraction_data = extraction.model_dump(mode="json")
        except Exception as error:
            logger.warning(
                "Complaint extraction unavailable; using safe fallback (%s)",
                type(error).__name__,
            )
            extraction_error = "Automated extraction unavailable; manual review is required."
            extraction_data = fallback_extraction(payload.complaint_text)

        if not extraction_data.get("location") and payload.area_text:
            extraction_data["location"] = payload.area_text

        validated_extraction = ComplaintExtraction.model_validate(
            extraction_data
        )
        safety_result = check_safety_guard(validated_extraction)

        complaint_record = {
            "complaint_id": payload.complaint_id,
            "consumer_ref": payload.consumer_ref,
            "area_text": payload.area_text,
            "channel": payload.channel,
            "text": payload.complaint_text,
            "request_id": request_id,
        }

        plan_record = gather_triage_evidence(
            complaint_record,
            extraction_data,
            request_id,
        )
        plan_record["extraction"] = extraction_data
        plan_record["safety"] = safety_result | plan_record.get("safety", {})
        if extraction_error:
            plan_record["extraction_warning"] = extraction_error

        saved_run = create_run(
            complaint=complaint_record,
            plan=plan_record,
        )

        return {
            "success": True,
            "request_id": request_id,
            "run_id": saved_run["run_id"],
            "status": saved_run["status"],
            "extraction": extraction_data,
            "safety": safety_result,
            "plan": saved_run["plan"],
            "agent_result": saved_run["plan"].get("agent_result"),
            "message": (
                "Complaint triage completed. Human review is required "
                "before operational action."
            ),
        }

    except Exception as error:
        logger.exception(
            "Complaint triage failed. Request ID: %s",
            request_id,
        )

        raise HTTPException(
            status_code=500,
            detail={
                "code": "TRIAGE_FAILED",
                "message": str(error),
                "request_id": request_id,
            },
        )


# ---------------------------------------------------------
# 11. REGISTER RUN AND APPROVAL ROUTES
# ---------------------------------------------------------

app.include_router(run_router)


@app.post("/api/v1/briefing")
def morning_briefing():
    runs = list_runs(limit=100)
    counts = {}
    for run in runs:
        counts[run["status"]] = counts.get(run["status"], 0) + 1

    attention_statuses = {
        "pending_approval", "needs_information", "escalation_required"
    }
    attention_count = sum(
        count for status, count in counts.items()
        if status in attention_statuses
    )
    if not runs:
        summary = "There are no recorded agent triage runs."
    else:
        summary = (
            f"There are {len(runs)} recent triage runs; "
            f"{attention_count} need operator review."
        )

    return {
        "text": summary,
        "sources": ["PostgreSQL agent_runs", "PostgreSQL agent_steps"],
        "status_counts": counts,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------
# 12. LOCAL DEVELOPMENT ENTRY POINT
# ---------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
