# GridSense automated model lifecycle

The existing MLflow server stores experiments, artifacts, registry versions and aliases. Prefect runs training with bounded retries and retains flow/task status in its local database. Anomaly and forecast jobs use separate experiments and registered models. The bundled adapters and release budgets are synthetic examples.

## PowerShell from the repository root

Docker Desktop must be running. Build the runner and start both local services:

```powershell
$env:GIT_COMMIT = (git rev-parse HEAD).Trim()
$compose = @('-f', 'infra/compose.mlflow.yaml', '-f', 'infra/compose.lifecycle.yaml')
docker compose @compose build lifecycle
docker compose @compose up -d --wait mlflow prefect
docker compose @compose run --rm lifecycle python -m infra.lifecycle infra/lifecycle/forecast.json
docker compose @compose run --rm lifecycle python -m infra.lifecycle infra/lifecycle/anomaly.json
docker compose @compose run --rm lifecycle python -m pytest -q -p no:cacheprovider infra/lifecycle
```

Open http://localhost:5000 and select `gridsense-synthetic-forecast` or `gridsense-synthetic-anomaly`. The first accepted candidate becomes champion. Repeating identical training normally produces an improvement rejection (exit 2). Execution errors return exit 1. Pytest uses fresh registry names and also exercises the two original demo scripts.

To submit a better synthetic forecast candidate, create a second job configuration:

```powershell
$j = Get-Content -Raw infra/lifecycle/forecast.json | ConvertFrom-Json
$j.parameters = @{strategy='quantile'; quantile=0.75}
$j | ConvertTo-Json -Depth 10 | Set-Content -Encoding ascii infra/lifecycle/forecast-local.json
docker compose @compose run --rm lifecycle python -m infra.lifecycle infra/lifecycle/forecast-local.json
```

To roll back, supply the **current champion version** printed by the successful promotion (2 in a fresh registry). A stale expectation fails safely.

```powershell
docker compose @compose run --rm lifecycle python -m infra.lifecycle infra/lifecycle/forecast.json --rollback 2
```

## Release decision

The candidate and current champion are loaded by immutable version and scored on the same pinned holdout bytes, feature order, targets and edge cases. SHA-256 uses LF-normalized JSON. Runtime checks enforce the declared input names, accepted feature types, one finite numeric prediction per row, configured range, repeatable edge predictions, batch latency and total downloaded model directory size. The latency budget covers warm batch prediction and validation on the local runner, in milliseconds. Each required metric has an inclusive minimum or maximum. For an existing champion the primary metric must also improve strictly and by at least the configured fraction of its previous absolute value. Bootstrap uses every absolute gate.

Each training run records the Git SHA, training dataset version, holdout digest, parameters, config, Prefect flow ID and attempt count. Failed training retries use separate artifact paths and never move aliases. A registered candidate becomes challenger even if subsequently rejected. MLflow records the decision, reasons, comparative metrics and prior champion. Promotion and rollback use a shared per-model file lock; rollback loads and exercises the previous accepted artifact before switching. Each transition writes an intent artifact before moving the alias. If interrupted between the alias write and final audit logging, inspect the intent and current alias before retrying.

## Suman's adapter handoff

1. Supply a trusted importable Python module matching `contracts.Adapter`. Its `train(dataset_version, configuration, parameters, destination)` resolves the immutable training data version, trains, then saves a complete MLflow pyfunc directory at the provided path. Keep training independent of the holdout. Use MLflow's sklearn flavor or implement a custom PythonModel with `predict` and package the needed artifacts and dependencies.
2. Export an ordered named input signature. Supply the feature names and pandas dtype strings in the job JSON. The forecast adapter returns one kW value per target row. The anomaly adapter returns one numeric inspection score per row. Package preprocessing and model-specific prediction logic inside the artifact so both versions execute their own prediction code.
3. Implement `evaluate(targets, predictions)` returning finite metrics by name. Use the same evaluator for both versions. Supply a fixed private evaluation file following the synthetic JSON structure with rows, labeled values, target name and representative edge inputs. Mount private files read-only and pin the holdout digest. Freeze splits and align thresholds with the service owner before real releases.
4. Copy a task configuration. Set a separate namespace for real models, adapter path, dataset version, training parameters, features, holdout path/hash, metric direction, thresholds and budgets. Install adapter-specific dependencies in the runner image. Run with the Git SHA of committed adapter code. Configurations and parameters are logged to MLflow; supply credential references through the environment.
5. The registry name is `gridsense-{namespace}-{task}`. This phase manages the registry champion. Loading it in the serving API and returning model provenance are separate service integration work.

The lock coordinates lifecycle runners sharing this Docker volume. Manual alias edits or clients on other hosts bypass it. The repository mount is read-only inside workers. Local Docker volumes retain orchestration and registry history. A registry change and its audit entry span separate MLflow operations.
