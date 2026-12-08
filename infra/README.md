# infra

Owned by the Platform squad. Put here: the Docker Compose file that starts every service and the database, the gateway configuration, helper scripts for CI, and the deployment steps.

Nothing is provided. Required: one command starts the whole system; health checks decide readiness; secrets come from `.env`; images are tagged with the commit.
Reference: Sections 9.2, 9.3 and Appendix A of the brief.

## Run the local MLflow example

With Docker Desktop running, execute this from the repository root in PowerShell:

```powershell
.\infra\start-tracking.ps1
```

Open http://localhost:5000 and select the `gridsense-tracking-example` experiment. Each invocation trains a mean-load baseline on four synthetic observations, evaluates a fifth, logs the model and reloads it. The expected holdout MAE is 10 kW. The Git tag identifies the current checkout commit. Commit local training code changes before using the tag for reproducibility.

For a training script on the same computer, use `http://localhost:5000` as the MLflow tracking URI. Each teammate running this setup has their own local tracking database. To stop the server while preserving runs and artifacts, use `docker compose -f infra/compose.mlflow.yaml down`. The named Docker volume persists across restarts.

### Demonstrate promotion and rollback

Run `.\infra\start-tracking.ps1 -RegistryDemo` from PowerShell. Each run creates a new synthetic registered model, checks that the challenger improves the single holdout prediction, promotes it, then restores the original champion. The script loads the champion by alias and verifies its version and prediction after each switch. The example threshold is for the demo only.

See [automated model lifecycle](lifecycle/README.md) for Prefect training, evaluation, promotion and rollback.

## Shared PostgreSQL database

The database is available at localhost:5432 (Compose hostname `db`), database `gridsense`. Supply distinct passwords in the repository-root ignored `.env` using the names in `.env.example`. The admin password initializes a new volume. Each service connects with its own login: `gs_ingest`, `gs_forecast`, `gs_anomaly`, or `gs_agent`. The agent reaches model outputs via service APIs. The migration runner provisions the application passwords from the environment.

From the repository root in PowerShell:

```powershell
$c = @('--env-file', '.env', '-f', 'infra/compose.mlflow.yaml', '-f', 'infra/compose.lifecycle.yaml', '-f', 'infra/compose.postgres.yaml')
docker compose @c up -d --wait db
docker compose @c run --rm migrate
docker compose @c run --rm migrate psql -X -f /sql/verify.sql
```

Migration 001 snapshots the starter contract. Migration 002 grants service permissions and adds time-range indexes. Add future contract changes as new numbered migrations. The migration ledger and a transaction-level advisory lock protect repeated and concurrent runs. Verification logs in as each service and rolls back test writes.

## Local forecast monitoring demonstration

Grafana plots the latest published synthetic window at http://localhost:3000/d/gridsense-monitor. Prometheus evaluates the rules every five seconds; inspect firing alerts at http://localhost:9090/alerts. The exporter holds the last observation until a new window is submitted. Its observation timestamp is available as `gridsense_observation_timestamp_seconds`. This demonstration uses local alerts visible in the browser.

Run from the repository root in PowerShell with Docker Desktop running:

```powershell
$env:GIT_COMMIT = (git rev-parse HEAD).Trim()
$c = @('-f','infra/compose.mlflow.yaml','-f','infra/compose.lifecycle.yaml','-f','infra/compose.monitoring.yaml')
docker compose @c build lifecycle
docker compose @c up -d --wait mlflow prefect metrics prometheus grafana
docker compose @c run --rm -T lifecycle python -m pytest -q -p no:cacheprovider infra/monitoring
docker compose @c run --rm -T lifecycle python -m infra.monitoring.observe infra/monitoring/stable.json
Start-Sleep -Seconds 12
docker compose @c run --rm -T lifecycle python -m infra.monitoring.observe infra/monitoring/shifted.json
```

The fixed reference and bin boundaries live in `infra/monitoring/reference.json`. Each observation row pairs its recent load, prediction and eventual actual in kW. Missing actuals are excluded from WAPE; an all-missing or zero-total batch has no WAPE value. PSI compares the input distribution against the reference. The fixture replays a constant 95 kW synthetic baseline. The demo thresholds are PSI >= 0.25 or WAPE >= 0.15. Either breach starts the existing gated Prefect lifecycle in the isolated `monitor-demo` namespace. Repeated breaches reuse the incident result until a healthy batch clears it. An interrupted process between training completion and incident-state persistence may retry training.

Publish the stable window again to clear the alerts. Integrating production observations requires time- and feeder-aligned predictions/actuals, model-version-specific references, calibrated thresholds, and a recurring ingestion job.
