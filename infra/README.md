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
