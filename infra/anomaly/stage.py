"""Stage the merged pretrained artifact and verify parity before assigning challenger."""
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from prefect import flow
from sklearn.metrics import average_precision_score

from infra.lifecycle.pipeline import lock

NAME = "gridsense-rf-v2-anomaly"
ARTIFACT = Path("services/ml/models/random_forest_v2.joblib")
DIGEST = "de6466167a0bf3b6498dd44c7a481c1e67a93fd463c530bd88d924b26e15f3f0"
SOURCE = "6fe71d97fec70982c81493644415a307c70b2de3"
COLUMNS = ["lag_1", "lag_24", "previous_temp", "previous_humidity", "previous_feeder_load",
           "previous_ratio", "previous_missing", "sanctioned_kw", "hour", "day_of_week"]


def evaluate(targets: pd.Series, predictions: pd.Series) -> dict[str, float]:
    if set(targets.unique()) != {0, 1}:
        raise ValueError("Anomaly evaluation requires both positive and negative labelled observations")
    return {"average_precision": float(average_precision_score(targets, predictions))}


@flow(name="stage-gridsense-anomaly")
def stage() -> dict:
    if hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected artifact digest")
    if version("scikit-learn") != "1.9.1":
        raise ValueError("Use the RF V2 runner with the original scikit-learn version")
    native = joblib.load(ARTIFACT)
    if list(native.feature_names_in_) != COLUMNS or set(native.classes_) != {0, 1}:
        raise ValueError("Unexpected Random Forest V2 schema")
    inputs = pd.DataFrame([
        [1.2, 1.1, 27, 60, 250, .4, 0, 3, 10, 0],
        [9, 1.1, 29, 75, 600, 3, 0, 3, 23, 5],
        [np.nan, np.nan, 22, 65, 340, np.nan, 1, 4, 2, 1],
    ], columns=COLUMNS, dtype=float)
    expected = native.predict_proba(inputs.astype("float32"))[:, list(native.classes_).index(1)]
    mlflow.set_experiment(NAME)
    client = MlflowClient()
    with lock(NAME), TemporaryDirectory() as tmp:
        tags = {"artifact_sha256": DIGEST, "artifact_source_commit": SOURCE,
                "operation": "import_pretrained", "labels": "rule-based pseudo-labels"}
        with mlflow.start_run(tags=tags) as run:
            path = Path(tmp) / "model"
            requirements = [f"{p}=={version(p)}" for p in (
                "mlflow", "scikit-learn", "joblib", "numpy", "pandas", "scipy", "threadpoolctl")]
            mlflow.pyfunc.save_model(str(path), python_model=str(Path(__file__).with_name("model.py")),
                                     artifacts={"forest": str(ARTIFACT.resolve())}, pip_requirements=requirements,
                                     signature=mlflow.models.infer_signature(inputs, expected))
            np.testing.assert_allclose(mlflow.pyfunc.load_model(str(path)).predict(inputs), expected,
                                       rtol=0, atol=1e-12)
            mlflow.log_artifacts(str(path), "model")
            registered = mlflow.register_model(f"runs:/{run.info.run_id}/model", NAME)
            scores = mlflow.pyfunc.load_model(f"models:/{NAME}/{registered.version}").predict(inputs)
            np.testing.assert_allclose(scores, expected, rtol=0, atol=1e-12)
            for key, value in {**tags, "gate": "pending_holdout"}.items():
                client.set_model_version_tag(NAME, registered.version, key, value)
            client.set_registered_model_alias(NAME, "challenger", registered.version)
            result = {"model": NAME, "version": registered.version, "run_id": run.info.run_id,
                      "parity_rows": len(inputs), "scores": list(scores), "gate": "pending_holdout"}
            mlflow.log_dict(result, "integration-check.json")
            return result


if __name__ == "__main__":
    print(json.dumps(stage()))
