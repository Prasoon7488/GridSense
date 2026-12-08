"""Publish synthetic monitoring windows and trigger the gated training workflow."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from math import isfinite, log
from pathlib import Path
from time import time

from filelock import FileLock


def psi(reference: list[float], current: list[float], boundaries: list[float]) -> float:
    if not reference or not current or not boundaries or boundaries != sorted(set(boundaries)):
        raise ValueError("Expected nonempty samples and increasing bin boundaries")
    if not all(isfinite(x) for x in reference + current + boundaries):
        raise ValueError("Expected finite input values")
    # Half a count per bin keeps empty bins finite for this small demonstration.
    def shares(values: list[float]) -> list[float]:
        counts = Counter(bisect_right(boundaries, x) for x in values)
        n = len(boundaries) + 1
        return [(counts[i] + 0.5) / (len(values) + 0.5*n) for i in range(n)]

    return sum((b-a)*log(b/a) for a, b in zip(shares(reference), shares(current)))


def wape(rows: list[dict]) -> float | None:
    pairs = [(r["prediction_kw"], r["actual_kw"]) for r in rows if r["actual_kw"] is not None]
    if not all(isfinite(p) and isfinite(a) for p, a in pairs):
        raise ValueError("Expected finite paired predictions and actuals")
    denominator = sum(abs(a) for _, a in pairs)
    return sum(abs(p-a) for p, a in pairs) / denominator if denominator else None


def publish(window: Path) -> dict:
    from infra.lifecycle.contracts import Job
    from infra.lifecycle.pipeline import lifecycle

    root = Path("/state/monitoring")
    root.mkdir(exist_ok=True, parents=True)
    policy = json.loads(Path("infra/monitoring/reference.json").read_text())
    rows = json.loads(window.read_text())
    drift = psi(policy["recent_load_kw"], [r["recent_load_kw"] for r in rows], policy["bins_kw"])
    error = wape(rows)
    metrics = {"input_psi": drift, "psi_limit": policy["psi_limit"], "wape_limit": policy["wape_limit"],
               "observation_timestamp_seconds": time()}
    if error is not None:
        metrics["forecast_wape"] = error
    breach = drift >= policy["psi_limit"] or (error is not None and error >= policy["wape_limit"])
    with FileLock(root / "publish.lock"):
        temporary = root / "latest.tmp"
        temporary.write_text("".join(f"gridsense_{k} {v}\n" for k, v in metrics.items()))
        temporary.replace(root / "latest.prom")
        state = root / "episode.json"
        active = state.exists() and json.loads(state.read_text())["active"]
        result = {"active": breach, "psi": drift, "wape": error}
        if breach and not active:
            job = Job.model_validate_json(Path("infra/lifecycle/forecast.json").read_text())
            job.namespace = "monitor-demo"
            result["training"] = lifecycle(job)
        elif active and breach:
            result["training"] = json.loads(state.read_text()).get("training")
        temporary.write_text(json.dumps(result))
        temporary.replace(state)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("window", type=Path)
    print(json.dumps(publish(parser.parse_args().window)))
