
import os
import uuid
import logging

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.run_routes import router as run_router
from app.repositories.run_repository import (
    initialize_database,
    create_run,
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
    complaint_text: str = Field(min_length=3, max_length=5000)

    complaint_id: Optional[str] = None

    consumer_ref: Optional[str] = None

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

    This initial route persists the extraction and tool trace.
    It deliberately does not create an approval-ready operational plan
    or dispatch a crew. Full plan integration is the next step.
    """

    request_id = request.state.request_id

    try:
        from app.services.complaint_extractor import extract_complaint
        from app.services.safety_guard import check_safety_guard

        from app.agent.agent_orchestrator import run_agent

        # ---------------------------------------------
        # A. EXTRACT COMPLAINT INFORMATION
        # ---------------------------------------------

        extraction = extract_complaint(payload.complaint_text)

        if hasattr(extraction, "model_dump"):
            extraction_data = extraction.model_dump(mode="json")
        else:
            extraction_data = extraction

        if not isinstance(extraction_data, dict):
            raise ValueError(
                "Complaint extractor returned an invalid result."
            )

        # ---------------------------------------------
        # B. CHECK SAFETY GUARD
        # ---------------------------------------------

        from app.schemas.complaint import ComplaintExtraction

        validated_extraction = ComplaintExtraction.model_validate(
            extraction_data
        )

        safety_result = check_safety_guard(validated_extraction)

        # ---------------------------------------------
        # C. RUN AGENT ONLY IF NOT A HAZARD
        # ---------------------------------------------

        agent_result = None

        if safety_result["escalation_required"]:
            status = "escalation_required"

        else:
            context = {
                "extraction": extraction_data,
                "safety_guard": safety_result,
                "request_id": request_id,
            }

            agent_result = run_agent(
                payload.complaint_text,
                context=context,
            )

            status = "needs_information"

        # ---------------------------------------------
        # D. PREPARE PERSISTENT RUN RECORD
        # ---------------------------------------------

        complaint_record = {
            "complaint_id": payload.complaint_id,
            "consumer_ref": payload.consumer_ref,
            "channel": payload.channel,
            "text": payload.complaint_text,
            "request_id": request_id,
        }

        plan_record = {
            "status": status,
            "extraction": extraction_data,
            "safety": safety_result,
            "agent_result": agent_result,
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
            "note": (
                "Evidence gathering has been recorded. "
                "This initial triage endpoint does not yet create "
                "an approval-ready operational plan."
            ),
        }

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
            "agent_result": agent_result,
            "message": (
                "Complaint triage completed. "
                "Human review is required."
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
