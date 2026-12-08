
import json

from app.services.service_clients import (
    get_forecast,
    get_anomaly_flags,
    ask_knowledge
)


def print_result(name, result):
    print("\n" + "=" * 65)
    print(name)
    print("=" * 65)

    print(json.dumps(
        result,
        indent=4,
        default=str
    ))


if __name__ == "__main__":

    # Test 1: Forecast
    forecast_result = get_forecast(
        feeder_id="F01",
        horizon=24
    )

    print_result(
        "FORECAST SERVICE",
        forecast_result
    )

    # Test 2: Anomaly
    anomaly_result = get_anomaly_flags(
        feeder_id="F01",
        top_k=10
    )

    print_result(
        "ANOMALY SERVICE",
        anomaly_result
    )

    # Test 3: Knowledge / RAG
    knowledge_result = ask_knowledge(
        question=(
            "According to the current SOP-02 feeder trip "
            "response procedure, what should the control room "
            "do immediately after a feeder trips, and what "
            "are the conditions for re-energisation?"
        )
    )

    print_result(
        "KNOWLEDGE SERVICE",
        knowledge_result
    )
