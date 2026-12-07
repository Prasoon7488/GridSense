"""Integration coverage against the existing Docker tracking server."""
from pathlib import Path
from uuid import uuid4

import mlflow
import pytest
from mlflow import MlflowClient

from infra.lifecycle import synthetic
from .contracts import Job
from .evaluation import holdout, reasons
from .pipeline import champion, lifecycle, rollback


@pytest.fixture
def job():
    config = Job.model_validate_json(Path("infra/lifecycle/forecast.json").read_text())
    return config.model_copy(update={"namespace": "test-" + uuid4().hex[:10]})


def test_promote_compare_reject_and_rollback(job):
    client = MlflowClient()
    first = lifecycle(job)
    assert first["previous"] == "" and first["status"] == "promoted"
    assert client.get_run(first["run_id"]).data.tags["data_version"] == job.dataset_version
    job.parameters = {"strategy": "quantile", "quantile": 0.75}
    second = lifecycle(job)
    assert second["status"] == "promoted"
    metrics = client.get_run(second["run_id"]).data.metrics
    assert metrics["candidate.wape"] < metrics["champion.wape"]
    third = lifecycle(job)
    assert third["status"] == "rejected" and "improvement" in third["reasons"][0]
    assert champion(client, job.name) == second["candidate"]
    assert rollback(job, second["candidate"])["to"] == first["candidate"]
    with pytest.raises(ValueError, match="changed"):
        rollback(job, second["candidate"])
    assert champion(client, job.name) == first["candidate"]


@pytest.mark.parametrize("missing", [True, False])
def test_training_failure(job, monkeypatch, missing):
    def broken(*args):
        if not missing:
            raise RuntimeError("Training failed")

    monkeypatch.setattr(synthetic, "train", broken)
    with pytest.raises((ValueError, RuntimeError), match="Missing MLmodel|Training failed"):
        lifecycle(job)
    run = mlflow.search_runs(experiment_names=[job.name], output_format="list")[0]
    assert run.info.status == "FAILED"
    assert run.data.tags["training_attempt"] == "2"


def test_invalid_metric_rejected(job, monkeypatch):
    monkeypatch.setattr(synthetic, "evaluate", lambda *args: {"wape": float("nan")})
    result = lifecycle(job)
    assert result["status"] == "rejected" and "Non-finite" in result["reasons"][0]
    assert champion(MlflowClient(), job.name) is None


def test_holdout_digest(job):
    job.holdout_sha256 = "0" * 64
    with pytest.raises(ValueError, match="digest"):
        holdout(job)


def test_resource_and_required_metric_limits(job):
    failures = reasons(job.policy, {"latency_ms": 101, "size_bytes": 2000001}, None)
    assert len(failures) == 4


def test_anomaly_lifecycle():
    job = Job.model_validate_json(Path("infra/lifecycle/anomaly.json").read_text())
    job.namespace = "test-" + uuid4().hex[:10]
    result = lifecycle(job)
    assert result["status"] == "promoted"
    assert "candidate.average_precision" in MlflowClient().get_run(result["run_id"]).data.metrics

@pytest.mark.parametrize("script,marker", [
    ("example_run.py", "Verified run"),
    ("registry_demo.py", "Verified promotion and rollback"),
])
def test_existing_tracking_examples(script, marker):
    import os
    import subprocess
    import sys

    result = subprocess.run([sys.executable, f"infra/{script}", os.environ["GIT_COMMIT"]],
                            text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, result.stderr
    assert marker in result.stdout
