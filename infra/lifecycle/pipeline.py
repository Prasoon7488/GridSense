"""Serialize local registry decisions and retain per-action MLflow audit runs."""
import importlib
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import mlflow
from filelock import FileLock
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from prefect import flow, task, get_run_logger
from prefect.runtime import flow_run, task_run

from .contracts import Job
from .evaluation import holdout, measure, reasons


def lock(name: str) -> FileLock:
    root = Path(os.environ["LIFECYCLE_LOCK_DIR"])
    root.mkdir(exist_ok=True, parents=True)
    return FileLock(root / f"{name}.lock", timeout=300)


def champion(client: MlflowClient, name: str) -> str | None:
    registered = client.get_registered_model(name)
    return registered.aliases.get("champion")


@task
def train(job: Job, run_id: str) -> str:
    client = MlflowClient()
    attempt = task_run.run_count
    client.set_tag(run_id, "training_attempt", str(attempt))
    artifact = f"attempt-{attempt}/model"
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "model"
        importlib.import_module(job.adapter).train(job.dataset_version, job.configuration,
                                                  job.parameters, path)
        if not (path / "MLmodel").is_file():
            raise ValueError("Missing MLmodel artifact")
        client.log_artifacts(run_id, str(path), artifact)
    return f"runs:/{run_id}/{artifact}"


def evaluate_version(version: str, job: Job, data: tuple) -> dict:
    with TemporaryDirectory() as tmp:
        path = mlflow.artifacts.download_artifacts(
            artifact_uri=f"models:/{job.name}/{version}", dst_path=tmp)
        return measure(Path(path), job, importlib.import_module(job.adapter), data)


def decision(job: Job, version: str, run_id: str) -> dict:
    client = MlflowClient()
    previous = champion(client, job.name)
    client.set_registered_model_alias(job.name, "challenger", version)
    tags = {"candidate": version, "previous": previous or "", "model": job.name}
    mlflow.set_tags(tags)
    try:
        data = holdout(job)
        candidate = evaluate_version(version, job, data)
        mlflow.log_metrics({f"candidate.{k}": v for k, v in candidate.items()})
        current = evaluate_version(previous, job, data) if previous else None
        if current:
            mlflow.log_metrics({f"champion.{k}": v for k, v in current.items()})
        failures = reasons(job.policy, candidate, current)
    except (ValueError, TypeError, KeyError, MlflowException, OSError) as exc:
        failures = [str(exc)]
    status = "rejected" if failures else "promoted"
    client.set_model_version_tag(job.name, version, "gate", "rejected" if failures else "passed")
    # Persist the intended transition before the single alias write. An interrupted
    # client can reconcile intent with the registry's current champion.
    mlflow.log_dict({**tags, "intended": status, "reasons": failures}, "intent.json")
    if not failures:
        client.set_model_version_tag(job.name, version, "previous", previous or "")
        client.set_registered_model_alias(job.name, "champion", version)
    result = {**tags, "run_id": run_id, "status": status, "reasons": failures}
    mlflow.log_dict(result, "decision.json")
    mlflow.set_tags({"decision": status, "reasons": json.dumps(failures)[:4900]})
    get_run_logger().info(json.dumps(result))
    return result


@flow(name="gridsense-training", persist_result=False)
def lifecycle(job: Job) -> dict:
    revision = os.environ.get("GIT_COMMIT", "")
    mlflow.set_experiment(job.name)
    with mlflow.start_run(tags={"git_commit": revision, "data_version": job.dataset_version,
                                "holdout_sha256": job.holdout_sha256, "prefect_flow": str(flow_run.id),
                                "task": job.task}) as run:
        mlflow.log_dict(job.model_dump(mode="json"), "configuration.json")
        mlflow.log_params(job.parameters)
        try:
            if not re.fullmatch("[0-9a-f]{40}", revision):
                raise ValueError("Missing or invalid Git commit")
            uri = train.with_options(retries=job.retries)(job, run.info.run_id)
            with lock(job.name):
                registered = mlflow.register_model(uri, job.name)
                return decision(job, registered.version, run.info.run_id)
        except Exception as exc:
            mlflow.set_tags({"decision": "failed", "failure": str(exc)[:4900]})
            raise


@flow(name="gridsense-rollback", persist_result=False)
def rollback(job: Job, expected: str) -> dict:
    client = MlflowClient()
    mlflow.set_experiment(job.name)
    with lock(job.name), mlflow.start_run(tags={"action": "rollback", "model": job.name,
                                               "expected": expected}):
        current = champion(client, job.name)
        if current != expected:
            raise ValueError("Champion changed or missing")
        previous = client.get_model_version(job.name, current).tags.get("previous")
        if not previous or client.get_model_version(job.name, previous).tags.get("gate") != "passed":
            raise ValueError("No previously accepted champion")
        evaluate_version(previous, job, holdout(job))
        mlflow.log_dict({"from": current, "to": previous}, "intent.json")
        client.set_registered_model_alias(job.name, "champion", previous)
        result = {"status": "rolled_back", "from": current, "to": previous}
        mlflow.log_dict(result, "decision.json")
        mlflow.set_tags(result)
        return result
