"""Evaluate a staged RF V2 version with team-approved holdout, provenance and limits."""
import argparse
import json
import re
from pathlib import Path

import mlflow
from mlflow import MlflowClient
from prefect import flow

from infra.anomaly.stage import COLUMNS, DIGEST, NAME
from infra.lifecycle.contracts import Job
from infra.lifecycle.pipeline import decision, lock


@flow(name="evaluate-gridsense-anomaly")
def release(config: Path, candidate: str, training_commit: str) -> dict:
    job = Job.model_validate_json(config.read_text(encoding="utf-8-sig"))
    if (job.name != NAME or job.adapter != "infra.anomaly.stage"
            or list(job.features) != COLUMNS or job.policy.primary != "average_precision"
            or job.policy.minimize or job.policy.prediction_min != 0 or job.policy.prediction_max != 1):
        raise ValueError("Expected the RF V2 anomaly schema and average-precision gate")
    if not re.fullmatch("[0-9a-f]{40}", training_commit):
        raise ValueError("Provide the confirmed training-code Git SHA")
    client = MlflowClient()
    mlflow.set_experiment(NAME)
    with lock(NAME):
        registered = client.get_model_version(NAME, candidate)
        aliases = client.get_registered_model(NAME).aliases
        if (registered.tags.get("artifact_sha256") != DIGEST or aliases.get("challenger") != candidate
                or aliases.get("champion") == candidate):
            raise ValueError("Expected the staged RF V2 challenger")
        with mlflow.start_run(tags={"operation": "evaluate_pretrained", "import_run": registered.run_id,
                                    "training_commit": training_commit, "data_version": job.dataset_version,
                                    "holdout_sha256": job.holdout_sha256}) as run:
            mlflow.log_dict(job.model_dump(mode="json"), "configuration.json")
            return decision(job, candidate, run.info.run_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--training-commit", required=True)
    args = parser.parse_args()
    result = release(args.config, args.candidate, args.training_commit)
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "promoted" else 2)
