"""Log and reload a baseline trained on a small synthetic load series."""
import hashlib
import json
import sys

import mlflow
from sklearn.dummy import DummyRegressor

loads = [80, 90, 100, 110, 105]
features = [[hour] for hour in range(len(loads))]
model = DummyRegressor(strategy="mean").fit(features[:-1], loads[:-1])
mlflow.set_tracking_uri("http://localhost:5000")
mlflow.set_experiment("gridsense-tracking-example")
with mlflow.start_run(run_name="synthetic-load-baseline") as run:
    mlflow.set_tags({
        "git_commit": sys.argv[1],
        "data_version": hashlib.sha256(json.dumps(loads).encode()).hexdigest(),
        "dataset": "synthetic-example",
    })
    mlflow.log_param("strategy", model.strategy)
    prediction = model.predict(features[-1:])[0]
    mlflow.log_metric("holdout_mae_kw", abs(loads[-1] - prediction))
    saved = mlflow.sklearn.log_model(model, name="load-baseline")
    restored = mlflow.sklearn.load_model(saved.model_uri)
    assert restored.predict(features[-1:])[0] == prediction
    print(f"Verified run {run.info.run_id}, holdout MAE {abs(loads[-1] - prediction)} kW")
