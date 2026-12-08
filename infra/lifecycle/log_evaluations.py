"""Log completed GridSense evaluations and their input fingerprints to MLflow."""
import hashlib
import json
from pathlib import Path

import mlflow


def fingerprint(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record(experiment, name, metrics, report, inputs):
    mlflow.set_experiment(experiment)
    with mlflow.start_run(run_name=name, tags={"operation": "offline_evaluation"}) as run:
        mlflow.log_params({key: fingerprint(value) for key, value in inputs.items()})
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(report))
        print(name, run.info.run_id)


if __name__ == "__main__":
    gold = Path("data/gold")
    report = gold / "forecast-comparison.json"
    forecast_inputs = {"test_sha256": gold / "dl_test.csv"}
    for method, metrics in json.loads(report.read_text())["summary"].items():
        inputs = dict(forecast_inputs)
        if method == "GRU":
            inputs["model_sha256"] = "services/dl/models/gru/gru.keras"
        record("gridsense-day-ahead-comparison", method, metrics, report, inputs)
    report = gold / "inspection-evaluation.json"
    record("gridsense-rf-v2-anomaly", "inspection-outcomes-midnight",
           json.loads(report.read_text())["summary"], report,
           {"readings_sha256": gold / "ml_test_labelled.csv",
            "inspections_sha256": gold / "inspection_labels.csv",
            "model_sha256": "services/ml/models/random_forest_v2.joblib"})
