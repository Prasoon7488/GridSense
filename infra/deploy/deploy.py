"""Deploy the gated champion to a local Docker endpoint, restoring the old release on failure."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True).strip()


def request(url: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=4) as response:
        return json.load(response)


def wait_ready(base: str) -> None:
    for _ in range(60):
        try:
            if request(base + "/ready")["status"] == "ready":
                return
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(1)
    raise RuntimeError("Serving endpoint did not become ready")


def deploy(args: argparse.Namespace) -> None:
    base = f"http://127.0.0.1:{args.port}"
    slot = f"gridsense-serving-{args.port}"
    previous = slot + "-previous"
    revision = docker("image", "inspect", "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}', args.image)
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Serving image requires a Git revision label")
    image_id = docker("image", "inspect", "--format", "{{.Id}}", args.image)
    alias_url = args.tracking_uri.rstrip("/") + "/api/2.0/mlflow/registered-models/alias?" + urlencode(
        {"name": args.model, "alias": "champion"})
    selected = request(alias_url)["model_version"]
    version = selected["version"]
    if {"key": "gate", "value": "passed"} not in selected.get("tags", []):
        raise ValueError("Champion has not passed the quality gate")
    payload = json.loads(args.smoke.read_text(encoding="utf-8-sig"))
    def owned(name: str) -> bool:
        ids = docker("ps", "-aq", "--filter", f"name=^/{name}$").splitlines()
        if ids and docker("inspect", "--format", '{{index .Config.Labels "gridsense.slot"}}', ids[0]) != slot:
            raise RuntimeError(f"Container name {name} belongs to another application")
        return bool(ids)

    # Docker reserves container names atomically across competing deploy commands.
    lock = slot + "-lock"
    docker("create", "--name", lock, image_id, "true")
    volume = None
    stopped = False
    created = False
    try:
        existing = owned(slot)
        if owned(previous):
            raise RuntimeError(f"Interrupted release: inspect {previous} before continuing")
        volume = docker("volume", "create", "--label", f"gridsense.slot={slot}", slot + "-" + uuid4().hex)
        docker("run", "--rm", "--user", "0:0", "--network", "container:" + args.mlflow_container,
               "-e", "MLFLOW_TRACKING_URI=http://localhost:5000", "-e", "MODEL_NAME=" + args.model,
               "-e", "MODEL_VERSION=" + version, "-e", "IMAGE_REVISION=" + revision,
               "-v", volume + ":/release", image_id, "python", "prepare.py")
        if request(alias_url)["model_version"]["version"] != version:
            raise RuntimeError("Champion changed while packaging the release")
        prior_info = request(base + "/model-info") if existing else None
        if existing:
            docker("rename", slot, previous)
            stopped = True
            docker("stop", previous)
        docker("create", "--name", slot, "--label", "gridsense.slot=" + slot,
               "--restart", "unless-stopped", "-p", f"127.0.0.1:{args.port}:8080",
               "-v", volume + ":/release:ro", image_id)
        created = True
        docker("start", slot)
        wait_ready(base)
        info = request(base + "/model-info")
        if (info["name"], info["version"], info["run_id"], info["image_revision"]) != (
                args.model, version, selected["run_id"], revision):
            raise RuntimeError("Unexpected live model identity")
        response = request(base + "/predict", payload)
        predictions = response["predictions"]
        if (response["model_version"] != version or len(predictions) != len(payload["rows"])
                or not all(map(math.isfinite, predictions))):
            raise RuntimeError("Prediction smoke test failed")
    except Exception:
        if created:
            docker("rm", "-f", slot)
        if stopped:
            docker("rename", previous, slot)
            docker("start", slot)
            wait_ready(base)
            if request(base + "/model-info") != prior_info:
                raise RuntimeError("Rollback did not restore the original model")
            print("Rollback verified:", prior_info, flush=True)
        if volume:
            docker("volume", "rm", volume)
        raise
    else:
        if stopped:
            old_volume = docker("inspect", "--format", '{{range .Mounts}}{{if eq .Destination "/release"}}{{.Name}}{{end}}{{end}}', previous)
            docker("rm", previous)
            if old_volume:
                docker("volume", "rm", old_volume)
        print(json.dumps({"live": info, "smoke": response}))
    finally:
        docker("rm", lock)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--smoke", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8180)
    parser.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    parser.add_argument("--mlflow-container", default="gridsense-tracking-mlflow-1")
    deploy(parser.parse_args())
