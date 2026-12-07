"""Exercise champion promotion and rollback in an isolated demo registry entry."""
import hashlib
import json
import sys
from uuid import uuid4

import mlflow
from mlflow import MlflowClient
from sklearn.dummy import DummyRegressor

mlflow.set_tracking_uri("http://localhost:5000")
mlflow.set_experiment("gridsense-tracking-example")
client = MlflowClient()
name = f"gridsense-synthetic-load-{uuid4().hex[:12]}"
loads = [80, 90, 100, 110, 105]
hours = [[hour] for hour in range(len(loads))]


def register(strategy, **params):
    model = DummyRegressor(strategy=strategy, **params).fit(hours[:-1], loads[:-1])
    forecast = float(model.predict(hours[-1:])[0])
    error = abs(loads[-1] - forecast)
    with mlflow.start_run(run_name=f"{name}-{strategy}"):
        mlflow.set_tags({
            "git_commit": sys.argv[1],
            "dataset": "synthetic-example",
            "data_version": hashlib.sha256(json.dumps(loads).encode()).hexdigest(),
        })
        mlflow.log_params({"strategy": strategy, **params})
        mlflow.log_metric("holdout_mae_kw", error)
        saved = mlflow.sklearn.log_model(model, name="load-baseline")
        version = mlflow.register_model(saved.model_uri, name).version
    return version, forecast, error


def verify(alias, expected_version, expected_forecast):
    version = client.get_model_version_by_alias(name, alias).version
    model = mlflow.sklearn.load_model(f"models:/{name}@{alias}")
    forecast = float(model.predict(hours[-1:])[0])
    if (version, forecast) != (expected_version, expected_forecast):
        raise RuntimeError(f"Unexpected {alias} version or forecast: {version}, {forecast}")
    print(f"{alias} loaded version {version}, prediction {forecast} kW", flush=True)


original, baseline, baseline_error = register("mean")
candidate, proposed, candidate_error = register("quantile", quantile=0.75)
client.set_registered_model_alias(name, "champion", original)
client.set_registered_model_alias(name, "challenger", candidate)
verify("champion", original, baseline)
verify("challenger", candidate, proposed)
if candidate_error >= baseline_error:
    raise RuntimeError("Candidate failed the synthetic holdout improvement check")
try:
    client.set_registered_model_alias(name, "champion", candidate)
    verify("champion", candidate, proposed)
finally:
    client.set_registered_model_alias(name, "champion", original)
    verify("champion", original, baseline)
print(f"Verified promotion and rollback for {name}")
