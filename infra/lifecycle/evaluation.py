"""Evaluate restored artifacts on a pinned holdout and apply the release policy."""
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

import mlflow.pyfunc
import numpy as np
import pandas as pd

from .contracts import Adapter, Job, Policy


def holdout(job: Job) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    raw = job.holdout.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != job.holdout_sha256:
        raise ValueError("Holdout digest mismatch")
    data = json.loads(raw)
    frames = [pd.DataFrame(data[key]) for key in ("rows", "edges")]
    for frame in frames:
        if frame.empty or frame.dtypes.astype(str).to_dict() != job.features:
            raise ValueError("Holdout feature schema mismatch")
    target = pd.Series(data["values"], name=data["target"], dtype=float)
    if len(target) != len(frames[0]) or not np.isfinite(target).all():
        raise ValueError("Invalid holdout targets")
    return frames[0], target, frames[1]


def measure(path: Path, job: Job, adapter: Adapter, data: tuple) -> dict[str, float]:
    size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    model = mlflow.pyfunc.load_model(str(path))
    schema = model.metadata.get_input_schema()
    if schema is None or schema.input_names() != list(job.features):
        raise ValueError("Missing or incompatible model input signature")
    frame, targets, edges = data

    def predict(batch: pd.DataFrame) -> np.ndarray:
        result = np.asarray(model.predict(batch.copy()))
        if result.shape != (len(batch),) or result.dtype.kind not in "fiu":
            raise ValueError("Invalid prediction shape or dtype")
        if not np.isfinite(result).all() or (result < job.policy.prediction_min).any():
            raise ValueError("Invalid prediction range")
        if job.policy.prediction_max is not None and (result > job.policy.prediction_max).any():
            raise ValueError("Prediction exceeds configured maximum")
        return result

    if not np.array_equal(predict(edges), predict(edges)):
        raise ValueError("Unstable edge predictions")
    start = perf_counter()
    predictions = predict(frame)
    latency = (perf_counter() - start) * 1000
    metrics = adapter.evaluate(targets.copy(), pd.Series(predictions))
    if not all(math.isfinite(v) for v in metrics.values()):
        raise ValueError("Non-finite evaluation metrics")
    return {**metrics, "latency_ms": latency, "size_bytes": size}


def reasons(policy: Policy, candidate: dict, champion: dict | None) -> list[str]:
    failures = []
    for key, limit in policy.lower.items():
        if key not in candidate or candidate[key] < limit:
            failures.append(f"{key} below required minimum {limit} or missing")
    for key, limit in {**policy.upper, "size_bytes": policy.max_bytes,
                       "latency_ms": policy.max_latency_ms}.items():
        if key not in candidate or candidate[key] > limit:
            failures.append(f"{key} above maximum {limit} or missing")
    if champion is not None and policy.primary in candidate:
        old, new = champion[policy.primary], candidate[policy.primary]
        gain = old - new if policy.minimize else new - old
        if gain <= 0 or gain < abs(old) * policy.improvement:
            failures.append("Insufficient improvement over champion")
    return failures
