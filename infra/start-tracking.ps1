param([switch]$RegistryDemo)
$ErrorActionPreference = 'Stop'
$compose = Join-Path $PSScriptRoot 'compose.mlflow.yaml'
$revision = git -C $PSScriptRoot rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'Cannot identify the Git revision.' }
docker compose -f $compose up -d --wait
if ($LASTEXITCODE -ne 0) { throw 'MLflow did not become ready.' }
$scriptName = if ($RegistryDemo) { 'registry_demo.py' } else { 'example_run.py' }
Get-Content -Raw (Join-Path $PSScriptRoot $scriptName) | docker compose -f $compose exec -T mlflow python - $revision
if ($LASTEXITCODE -ne 0) { throw 'The example run failed.' }

