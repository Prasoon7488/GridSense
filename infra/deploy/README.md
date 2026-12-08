## Deploy an approved model locally

Run from the repository root with MLflow running and a gated champion already registered:

```powershell
$env:GIT_COMMIT = (git rev-parse HEAD).Trim()
$image = "gridsense-serving:$env:GIT_COMMIT"
docker build --label "org.opencontainers.image.revision=$env:GIT_COMMIT" -t $image infra/deploy
python infra/deploy/deploy.py --model gridsense-synthetic-forecast --image $image --smoke infra/deploy/forecast-smoke.json
Invoke-RestMethod http://localhost:8180/model-info
```

The deployer resolves the champion, checks its gate and packages its exact MLflow version in a fresh volume before cutover. It starts the pinned image on loopback, checks readiness, compares model and code identities, and verifies a prediction. A failed smoke restores the prior container, image and read-only model volume. This local single-slot deployment has brief downtime at cutover. Registry promotion and serving deployment are independent; a failed release can leave the running service behind the registry champion. The first deployment has no previous release to restore.

The smoke payload must use the real adapter's input schema. Model-specific dependencies belong in the serving image. The demo adapter exposes internal inference endpoints; Suman's service supplies the public domain API. Stop competing writes to the same port outside the deployer. If a deploy process is forcibly interrupted, inspect the slot and its previous container before releasing its Docker name lock.

`python infra/deploy/check_release.py` exercises two real synthetic model versions using a fresh registry name and port 18180. Set `RELEASE_TEST_PORT` to select an unused test port. It leaves the successfully tested second release available for inspection on that port.

The Serving release workflow exercises the same deployment sequence on a disposable GitHub runner for relevant pull requests. On qualifying main pushes or a manual main run it uploads the tested image to GitHub Container Registry under its commit SHA. Local Docker Desktop deployment is invoked from PowerShell; GitHub-hosted runners cannot deploy into that desktop.
