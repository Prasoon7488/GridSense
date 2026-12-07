"""Local serving adapter for a packaged MLflow pyfunc release."""
import json
import math
from pathlib import Path
from typing import Any

import mlflow.pyfunc
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

root = Path("/release")
release = json.loads((root / "release.json").read_text())
model = mlflow.pyfunc.load_model(str(root / release["artifact"]))
app = FastAPI(title="GridSense model serving")


class Batch(BaseModel):
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


@app.get("/health")
@app.get("/ready")
def ready() -> dict:
    return {"status": "ready"}


@app.get("/model-info")
def info() -> dict:
    return {key: value for key, value in release.items() if key != "artifact"}


@app.post("/predict")
def predict(batch: Batch) -> dict:
    try:
        values = [float(value) for value in model.predict(pd.DataFrame(batch.rows))]
        if len(values) != len(batch.rows) or not all(map(math.isfinite, values)):
            raise ValueError("Invalid model output")
    except Exception as exc:
        raise HTTPException(422, "The model could not score the supplied rows") from exc
    return {"model_version": release["version"], "predictions": values}
