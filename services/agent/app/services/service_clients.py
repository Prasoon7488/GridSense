
from typing import Optional

import httpx

from app.core.config import (
    FORECAST_SERVICE_URL,
    ANOMALY_SERVICE_URL,
    KNOWLEDGE_SERVICE_URL,
    GRID_SENSE_SERVICE_TOKEN,
    SERVICE_TIMEOUT_SECONDS
)


def get_headers() -> dict:
    """
    Create headers for authenticated GridSense service requests.
    """

    headers = {
        "Accept": "application/json"
    }

    if GRID_SENSE_SERVICE_TOKEN:
        headers["Authorization"] = (
            f"Bearer {GRID_SENSE_SERVICE_TOKEN}"
        )

    return headers


def service_error(service_name: str, error: Exception) -> dict:
    """
    Standard degraded response when another service is unavailable.
    """

    return {
        "success": False,
        "available": False,
        "service": service_name,
        "error": str(error),
        "degraded": True
    }


def get_forecast(
    feeder_id: str,
    horizon: int = 24
) -> dict:
    """
    Fetch hourly feeder demand forecast.

    Contract:
    GET /api/v1/forecast/{feeder_id}?horizon=24
    """

    if not GRID_SENSE_SERVICE_TOKEN:
        return service_error(
            "forecast",
            RuntimeError("GridSense service JWT is not configured")
        )

    if not 1 <= horizon <= 168:
        return service_error(
            "forecast",
            ValueError("horizon must be between 1 and 168")
        )

    url = (
        f"{FORECAST_SERVICE_URL}/api/v1/forecast/"
        f"{feeder_id}"
    )

    try:
        response = httpx.get(
            url,
            params={"horizon": horizon},
            headers=get_headers(),
            timeout=SERVICE_TIMEOUT_SECONDS
        )

        response.raise_for_status()

        data = response.json()

        return {
            "success": True,
            "available": True,
            "service": "forecast",
            "data": data,
            "degraded": False
        }

    except (httpx.HTTPError, ValueError) as error:
        return service_error("forecast", error)


def get_anomaly_flags(
    feeder_id: Optional[str] = None,
    top_k: int = 10,
    since: Optional[str] = None
) -> dict:
    """
    Fetch ranked suspicious meters.

    Contract:
    GET /api/v1/anomalies?feeder_id=...&top_k=...&since=...
    """

    if not GRID_SENSE_SERVICE_TOKEN:
        return service_error(
            "anomaly",
            RuntimeError("GridSense service JWT is not configured")
        )

    if not 1 <= top_k <= 100:
        return service_error(
            "anomaly",
            ValueError("top_k must be between 1 and 100")
        )

    params = {
        "top_k": top_k
    }

    if feeder_id:
        params["feeder_id"] = feeder_id

    if since:
        params["since"] = since

    url = f"{ANOMALY_SERVICE_URL}/api/v1/anomalies"

    try:
        response = httpx.get(
            url,
            params=params,
            headers=get_headers(),
            timeout=SERVICE_TIMEOUT_SECONDS
        )

        response.raise_for_status()

        data = response.json()

        return {
            "success": True,
            "available": True,
            "service": "anomaly",
            "data": data,
            "degraded": False
        }

    except (httpx.HTTPError, ValueError) as error:
        return service_error("anomaly", error)


def ask_knowledge(
    question: str,
    filters: Optional[dict] = None
) -> dict:
    """
    Ask the Knowledge/RAG service for a cited answer.

    Contract:
    POST /api/v1/ask

    Request:
    {
        "question": "...",
        "filters": {}
    }
    """

    if not GRID_SENSE_SERVICE_TOKEN:
        return service_error(
            "knowledge",
            RuntimeError("GridSense service JWT is not configured")
        )

    if not question or not question.strip():
        return service_error(
            "knowledge",
            ValueError("Question cannot be empty")
        )

    url = f"{KNOWLEDGE_SERVICE_URL}/api/v1/ask"

    payload = {
        "question": question.strip(),
        "filters": filters or {}
    }

    try:
        response = httpx.post(
            url,
            json=payload,
            headers=get_headers(),
            timeout=SERVICE_TIMEOUT_SECONDS
        )

        response.raise_for_status()

        data = response.json()

        # Never silently treat a refusal as a successful answer.
        return {
            "success": True,
            "available": True,
            "service": "knowledge",
            "data": data,
            "refused": bool(data.get("refused", False)),
            "degraded": False
        }

    except (httpx.HTTPError, ValueError) as error:
        return service_error("knowledge", error)
