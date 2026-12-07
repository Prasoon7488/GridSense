"""End-to-end release check for an empty local port and an isolated model registry name."""
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen
from uuid import uuid4

revision = os.environ["GIT_COMMIT"]
namespace = "release-check-" + uuid4().hex[:10]
port = os.getenv("RELEASE_TEST_PORT", "18180")
slot = "gridsense-serving-" + port
if subprocess.check_output(["docker", "ps", "-aq", "--filter", f"name=^/{slot}$"]).strip():
    raise SystemExit("Release test requires an unused container slot")
train_command = """
from pathlib import Path
import sys
from infra.lifecycle.contracts import Job
from infra.lifecycle.pipeline import lifecycle
job = Job.model_validate_json(Path("infra/lifecycle/forecast.json").read_text())
job.namespace = sys.argv[1]
if sys.argv[2] == "2":
    job.parameters = {"strategy":"quantile","quantile":0.75}
assert lifecycle(job)["status"] == "promoted"
"""
deploy = [sys.executable, "infra/deploy/deploy.py", "--port", port, "--model",
          f"gridsense-{namespace}-forecast", "--image", "gridsense-serving:" + revision, "--smoke"]


def train(version: str) -> None:
    subprocess.run(["docker", "compose", "-f", "infra/compose.mlflow.yaml", "-f",
                    "infra/compose.lifecycle.yaml", "run", "--rm", "-T", "lifecycle",
                    "python", "-c", train_command, namespace, version], check=True)


def info() -> dict:
    with urlopen(f"http://127.0.0.1:{port}/model-info", timeout=5) as response:
        return json.load(response)


train("1")
subprocess.run(deploy + ["infra/deploy/forecast-smoke.json"], check=True)
original = info()
assert original["version"] == "1"
train("2")
failure = subprocess.run(deploy + ["infra/deploy/invalid-smoke.json"], capture_output=True, text=True)
if failure.returncode == 0 or "Rollback verified:" not in failure.stdout or info() != original:
    raise RuntimeError(f"Rollback check failed: {failure.stdout} {failure.stderr}")
subprocess.run(deploy + ["infra/deploy/forecast-smoke.json"], check=True)
assert info()["version"] == "2"
print("Verified deployment v1, failed v2 smoke, restored v1, successful v2 deployment")
