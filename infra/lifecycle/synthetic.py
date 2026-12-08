"""Synthetic adapter using the original four-observation DummyRegressor baseline."""
from pathlib import Path
import mlflow.sklearn
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.metrics import average_precision_score, mean_squared_error


def train(dataset_version: str, configuration: dict, parameters: dict, destination: Path) -> None:
    if dataset_version != "synthetic-v1":
        raise ValueError("Unsupported synthetic training dataset")
    values = [80, 90, 100, 110] if configuration["task"] == "forecast" else [0, 0, 1, 1]
    frame = pd.DataFrame({"hour": range(4)})
    model = DummyRegressor(**parameters).fit(frame, values)
    mlflow.sklearn.save_model(model, str(destination),
                              signature=mlflow.models.infer_signature(frame, model.predict(frame)))


def evaluate(targets: pd.Series, predictions: pd.Series) -> dict[str, float]:
    if targets.name == "label":
        return {"average_precision": float(average_precision_score(targets, predictions))}
    return {"wape": float((targets - predictions).abs().sum() / targets.abs().sum()),
            "rmse_kw": float(mean_squared_error(targets, predictions) ** 0.5)}
