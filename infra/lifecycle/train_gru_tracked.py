"""Run GRU training with MLflow tracking in an environment with the tracking client."""
from pathlib import Path
import runpy

import mlflow

from infra.lifecycle.log_evaluations import fingerprint


def main():
    root = Path(__file__).resolve().parents[2]
    gold = root / "data/gold"
    datasets = {f"{split}_sha256": fingerprint(gold / f"dl_{split}.csv")
                for split in ("train", "test")}
    mlflow.set_experiment("gridsense-gru-training")
    with mlflow.start_run(run_name="train-gru"):
        mlflow.log_params(datasets)
        trainer = root / "services/dl/train_gru.py"
        mlflow.log_artifact(str(trainer), "source")
        state = runpy.run_path(str(trainer), run_name="__main__")
        mlflow.log_params({"lookback": state["LOOKBACK"], "horizon": state["HORIZON"],
                           "epochs_completed": len(state["history"].epoch)})
        for key, values in state["history"].history.items():
            for epoch, value in enumerate(values, start=1):
                mlflow.log_metric(key, value, step=epoch)
        mlflow.log_metrics({key: value for key, value in state["metrics"].items()
                            if isinstance(value, (int, float))})
        mlflow.log_artifacts(str(state["models"]), "forecast")


if __name__ == "__main__":
    main()
