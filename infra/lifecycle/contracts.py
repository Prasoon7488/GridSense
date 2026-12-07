"""Contracts for trusted team adapters and versioned evaluation inputs."""
from pathlib import Path
from typing import Any, Literal, Protocol

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    primary: str
    lower: dict[str, float] = {}  # inclusive minimums
    upper: dict[str, float] = {}  # inclusive maximums
    minimize: bool
    improvement: float = Field(gt=0, le=1)
    max_latency_ms: float = Field(gt=0)
    max_bytes: int = Field(gt=0)
    prediction_min: float = 0
    prediction_max: float | None = None

    @model_validator(mode="after")
    def check_limits(self) -> "Policy":
        if self.primary not in (self.upper if self.minimize else self.lower):
            raise ValueError("Primary metric requires an absolute first-release threshold")
        return self


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: Literal["anomaly", "forecast"]
    namespace: str = Field(pattern=r"^[a-z0-9-]+$")
    adapter: str
    dataset_version: str = Field(min_length=1, pattern=r"\S")
    configuration: dict[str, Any]
    parameters: dict[str, Any]
    holdout: Path
    holdout_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    features: dict[str, str]
    policy: Policy
    retries: int = Field(default=1, ge=0, le=5)

    @property
    def name(self) -> str:
        return f"gridsense-{self.namespace}-{self.task}"


class Adapter(Protocol):
    def train(self, dataset_version: str, configuration: dict, parameters: dict,
              destination: Path) -> None:
        """Write a self-contained MLflow pyfunc model directory to destination."""

    def evaluate(self, targets: pd.Series, predictions: pd.Series) -> dict[str, float]:
        """Return named finite metrics. Prediction is the saved model's pyfunc interface."""
