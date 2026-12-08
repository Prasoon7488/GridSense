# Random Forest V2 lifecycle

The adapter imports the artifact Suman published in commit `6fe71d97`. It verifies the SHA-256 before loading, preserves the ten inputs in the fitted estimator's order, converts to float32, and returns the probability of class 1. The score is full precision; the historical API rounds its displayed score to four decimals. The original historical API and training scripts remain in `services/ml`.

## Stage an imported release

From the repository root in PowerShell:

```powershell
$c = @('-f','infra/compose.mlflow.yaml','-f','infra/compose.lifecycle.yaml','-f','infra/compose.anomaly.yaml')
docker compose @c build anomaly-lifecycle
docker compose @c run --rm -T anomaly-lifecycle python -m infra.anomaly.stage
```

Each explicit import creates a registry version. The Prefect flow checks the native classifier against the packaged model, registers it, loads the immutable registry version, checks score parity again, and then sets the challenger alias. Three constructed probe rows exercise ordinary inputs, an elevated load, and missing inputs. These checks measure packaging correctness. They do not measure anomaly detection quality. The named model is `gridsense-rf-v2-anomaly`. Source artifact digest and source commit are recorded in MLflow. This operation imports pretrained weights; the original training run and dataset version were not included in the submission.

## Evaluate for promotion

Obtain Suman's training dataset version, confirmed training code SHA, a fixed labelled evaluation split with both classes, and team-approved release budgets. The historical API expects `data/gold/ml_test_labelled.csv`. The lifecycle gate consumes the **prepared features** for that split, using the same feature definitions as `services/ml/train_full.py`. Pseudo-labels describe rule-based anomalies; the release evaluation measures performance against those labels.

1. Make a private copy of `release.template.json`. Fill in the actual training dataset version, holdout path and SHA-256, minimum average precision, required relative improvement, and batch latency and model size budgets. The empty fields deliberately require real inputs before validation. Paths must be readable inside the runner.
2. Supply a holdout JSON with `rows` (ten named numeric features per row), `values` (aligned 0/1 labels), `target` (label name) and `edges` (representative feature rows). The default feature dtype is float64. JSON feature values should be doubles; use null for imputed missing observations in a numeric column. The existing gate hashes UTF-8 bytes after CRLF-to-LF normalization.
3. Bind-mount the private files and run the release command with the staged version and confirmed SHA. Example PowerShell:

```powershell
docker compose @c run --rm -T -v "${PWD}/private-evaluation:/evaluation:ro" anomaly-lifecycle python -m infra.anomaly.release /evaluation/job.json --candidate $candidateVersion --training-commit $trainingCommit
```

The release flow validates candidate identity, compares it with any existing champion on the pinned holdout, records the metrics, and uses the shared promotion policy. Running it requires a populated configuration; the repository does not supply production acceptance thresholds.

For serving an approved version, build the existing serving image with the RF runtime and use the normal deployer with the RF registry name and a smoke payload containing all ten features:

```powershell
$sha = (git rev-parse HEAD).Trim()
docker build --build-arg MODEL_RUNTIME=gridsense-anomaly-runner:rf-v2 --label "org.opencontainers.image.revision=$sha" -t "gridsense-anomaly-serving:$sha" infra/deploy
```

Once the release gate has passed, use a separate serving port for anomaly scores:

```powershell
python infra/deploy/deploy.py --model gridsense-rf-v2-anomaly --image "gridsense-anomaly-serving:$sha" --port 8181 --smoke infra/anomaly/smoke.json
```

## Evaluate the submitted models

From the repository root, use the project Python environment containing the ML and DL service requirements.

```powershell
python -m infra.anomaly.refresh_inspections
.\.venv-dl\Scripts\python.exe -m infra.anomaly.inspection_evaluation data/gold/inspection-evaluation.json
.\.venv-dl\Scripts\python.exe -m infra.lifecycle.compare_forecasts data/gold/forecast-comparison.json
$c = @('-f','infra/compose.mlflow.yaml','-f','infra/compose.lifecycle.yaml','-f','infra/compose.anomaly.yaml')
docker compose @c run --rm -T anomaly-lifecycle python -m infra.lifecycle.log_evaluations
```

For inspections, bronze is the read-only `data/raw/inspections.csv` source. The refresh command validates and upserts all outcomes into the PostgreSQL silver table `public.inspection_labels` and atomically exports `data/gold/inspection_labels.csv`. The report uses local midnight within the first and last timestamps of the supplied test readings as its eligibility window. Its summary separates inspections outside the window from eligible inspections missing scoring evidence.

The inspection report pools eligible inspections across dates and ranks scores from local midnight on the inspection date. Scores use the historical API and require the previous hour and the same hour yesterday. The cutoffs of 3, 5 and 10 describe this labelled cohort. Estimating weekly field precision requires a defined inspection budget and outcomes for the selected meters.

The forecasting report evaluates all eligible midnight origins from July 1, 2024 through the end of the supplied test CSV. Each method uses the same feeder-days. The served GRU keeps its saved weights, and ridge is fitted per feeder on earlier available gold observations at each origin. The report includes individual feeder-day errors, aggregate MAE, WAPE (fraction), and the standard deviation of daily mean MAE in kW.

For future GRU training, provide both gold training and test CSVs and install the MLflow tracking client in the training environment. Run the following against the local tracking server. Training writes model files to the normal training output directory.

```powershell
$env:MLFLOW_TRACKING_URI = 'http://127.0.0.1:5000'
.\.venv-dl\Scripts\python.exe -m infra.lifecycle.train_gru_tracked
```
