# Platform and MLOps

Compose definitions cover PostgreSQL, MLflow, lifecycle jobs and monitoring. Use the repository .env with the specific Compose files needed by a job. Use migration bookkeeping and scoped database roles. Reuse the existing schema, monitoring and registry code. Check for migrations from both the anomaly-mlops and console branches before allocating a new migration number.

The next MLOps milestone is a repeatable daily forecast job. Use a valid historical feeder-day such as F01 on 2024-07-06. Write 24 versioned predictions to forecasts, keyed by feeder_id, target_ts and model_version. A retry must preserve one row per key. Log matched-hour counts, MAE, WAPE and the last-week baseline, then persist the daily result in forecast_errors. Schedule the same callable used by the manual run. Surface skipped feeders and gap reasons. Connect the Explorer to saved runs when the producer is ready.

The complete platform still needs evidence of shared startup, ingestion quality reporting, service authorization, CI contract checks and the five integrated demos in the brief. Keep registry promotion tied to measured improvement against the champion and documented rollback behavior.
