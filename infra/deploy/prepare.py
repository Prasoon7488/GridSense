"""Download the selected immutable registry version into a fresh release volume."""
import json
import os
from pathlib import Path
import mlflow
from mlflow import MlflowClient

name, version = os.environ["MODEL_NAME"], os.environ["MODEL_VERSION"]
client = MlflowClient()
registered = client.get_model_version(name, version)
if registered.tags.get("gate") != "passed":
    raise RuntimeError("Model quality gate has not passed")
root = Path("/release")
model = Path(mlflow.artifacts.download_artifacts(artifact_uri=f"models:/{name}/{version}", dst_path=str(root)))
(root / "release.json").write_text(json.dumps({
    "name": name, "version": version, "run_id": registered.run_id,
    "artifact": str(model.relative_to(root)), "image_revision": os.environ["IMAGE_REVISION"],
}))
