from datetime import datetime, timedelta
from typing import Optional

import httpx

from app.core.config import (
    ANOMALY_SERVICE_URL,
    FORECAST_SERVICE_URL,
    GRID_SENSE_SERVICE_TOKEN,
    KNOWLEDGE_SERVICE_URL,
    SERVICE_TIMEOUT_SECONDS,
)


def get_headers() -> dict:
    headers = {"Accept": "application/json"}
    if GRID_SENSE_SERVICE_TOKEN:
        headers["Authorization"] = f"Bearer {GRID_SENSE_SERVICE_TOKEN}"
    return headers


def service_error(service_name: str, error: Exception) -> dict:
    return {
        "success": False,
        "available": False,
        "service": service_name,
        "error": str(error),
        "degraded": True,
    }


def _get_json(url: str, params: Optional[dict] = None) -> dict:
    response = httpx.get(
        url,
        params=params,
        headers=get_headers(),
        timeout=SERVICE_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


def get_forecast(
    feeder_id: str,
    horizon: int = 24,
    forecast_date: Optional[str] = None,
) -> dict:
    """Call the running DL API's GET /forecast query endpoint."""
    if not feeder_id:
        return service_error("forecast", ValueError("feeder_id is required"))
    if horizon != 24:
        return service_error(
            "forecast", ValueError("The configured forecasting model returns 24 hours")
        )

    try:
        if not forecast_date:
            dates = _get_json(
                f"{FORECAST_SERVICE_URL}/dates", {"feeder_id": feeder_id}
            )
            forecast_date = dates["latest_possible_forecast_date"]

        data = _get_json(
            f"{FORECAST_SERVICE_URL}/forecast",
            {"feeder_id": feeder_id, "forecast_date": forecast_date},
        )
        return {
            "success": True,
            "available": True,
            "service": "forecast",
            "data": data,
            "degraded": False,
        }
    except (httpx.HTTPError, ValueError, KeyError) as error:
        return service_error("forecast", error)


def get_anomaly_flags(
    meter_id: Optional[str] = None,
    feeder_id: Optional[str] = None,
    top_k: int = 10,
    prediction_date: Optional[str] = None,
    hour: Optional[int] = None,
) -> dict:
    """Use the ML API's per-meter endpoint for a meter or feeder sample."""
    if not meter_id and not feeder_id:
        return service_error(
            "anomaly", ValueError("meter_id or feeder_id is required")
        )
    if not 1 <= top_k <= 100:
        return service_error("anomaly", ValueError("top_k must be between 1 and 100"))
    if hour is not None and not 0 <= hour <= 23:
        return service_error("anomaly", ValueError("hour must be between 0 and 23"))

    try:
        if meter_id:
            meter_ids = [meter_id]
        else:
            from app.repositories.csv_repository import repository

            meters = repository.get_all("meters")
            feeder_meters = meters.loc[
                meters["feeder_id"].astype(str) == str(feeder_id), "meter_id"
            ].astype(str)
            meter_ids = feeder_meters.drop_duplicates().head(top_k).tolist()
            if not meter_ids:
                return service_error(
                    "anomaly", ValueError(f"No meters found for feeder {feeder_id}")
                )

        predictions = []
        failures = []
        for current_meter in meter_ids:
            try:
                current_date = prediction_date
                current_hour = hour
                if current_date is None:
                    dates = _get_json(
                        f"{ANOMALY_SERVICE_URL}/dates",
                        {"meter_id": current_meter},
                    )
                    last_reading = datetime.fromisoformat(
                        dates["historical_end"].replace("Z", "+00:00")
                    )
                    next_hour = last_reading + timedelta(hours=1)
                    current_date = next_hour.date().isoformat()
                    if current_hour is None:
                        current_hour = next_hour.hour

                prediction = _get_json(
                    f"{ANOMALY_SERVICE_URL}/predict",
                    {
                        "meter_id": current_meter,
                        "prediction_date": current_date,
                        "hour": 12 if current_hour is None else current_hour,
                    },
                )
                predictions.append(prediction)
            except (httpx.HTTPError, ValueError, KeyError) as error:
                failures.append({"meter_id": current_meter, "error": str(error)})

        if not predictions:
            return service_error(
                "anomaly", RuntimeError(f"No meter predictions succeeded: {failures[:3]}")
            )

        predictions.sort(
            key=lambda item: float(item.get("anomaly_score", 0)), reverse=True
        )
        data = predictions[0] if meter_id else {
            "feeder_id": feeder_id,
            "sampled_meter_count": len(meter_ids),
            "scored_meter_count": len(predictions),
            "anomaly_count": sum(bool(item.get("anomaly")) for item in predictions),
            "predictions": predictions,
            "failed_meter_count": len(failures),
            "note": (
                "Predictions are per-meter model risk scores, not proof of fraud. "
                "A feeder result is only the sampled meter set."
            ),
        }
        return {
            "success": True,
            "available": True,
            "service": "anomaly",
            "data": data,
            "degraded": False,
        }
    except (httpx.HTTPError, ValueError, KeyError) as error:
        return service_error("anomaly", error)


def ask_knowledge(question: str, filters: Optional[dict] = None) -> dict:
    """Ask the Knowledge API for an answer with citations."""
    if not question or not question.strip():
        return service_error("knowledge", ValueError("Question cannot be empty"))
    if filters:
        return service_error(
            "knowledge", ValueError("The running Knowledge API does not support filters")
        )

    try:
        response = httpx.post(
            f"{KNOWLEDGE_SERVICE_URL}/api/v1/ask",
            json={"question": question.strip(), "filters": {}},
            headers=get_headers(),
            timeout=SERVICE_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        return {
            "success": not bool(data.get("refused", False)),
            "available": True,
            "service": "knowledge",
            "data": data,
            "refused": bool(data.get("refused", False)),
            "degraded": False,
        }
    except (httpx.HTTPError, ValueError) as error:
        return service_error("knowledge", error)
