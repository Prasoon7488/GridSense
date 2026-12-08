# GridSense project context

GridSense is an electricity distribution control-room capstone built by five squads. Use `docs/GridSense_Capstone_Project_Brief.pdf` as the requirements source. Sections 7–8 describe the console and squad deliverables. Pages 31–33 cover integration, service completion criteria and assessment gates. The workflow document in `docs/` covers team responsibilities.

## Repository map

- `services/ml` and `services/dl` contain the running anomaly and forecast APIs. The `services/anomaly` and `services/forecast` directories contain the squad specifications.
- `services/knowledge` provides retrieval and cited answers. `services/agent` provides complaint triage, human review and tickets.
- `console` is the shared React application. `contracts/api` and `contracts/tables.sql` define the shared interfaces. Coordinate breaking changes with consumers.
- `infra` contains PostgreSQL migrations, Compose definitions, MLflow lifecycle and monitoring work. See its local instructions for the next MLOps milestone.

## Working conventions

Work in feature branches and use reviewed pull requests for main. Preserve unrelated local edits. The team uses PowerShell. Keep credentials in ignored local environment files. Treat model artifacts and generated datasets as local inputs when checking what a new checkout needs to run. Keep model versions, feature definitions, evaluation metrics and manifests reviewable.

The user generally requests manual verification commands. When asked to leave validation to them, document what to run and distinguish implemented behavior from verified results. Keep reports concise. The console integration was pushed as commit d4b6243 on feature/knowledge-console. The inspection ingestion and evaluation work was developed separately on feature/anomaly-mlops. Check branch ancestry before assuming both sets of changes are available.

## Capstone completion evidence

Track the five required integrated demonstrations: raw load to forecast panel, inspection feedback to label, cited Knowledge answer and refusal, complaint approval to one ticket, and degraded operation with a dependency stopped. Verify shared Compose startup, green CI on main, secret hygiene, route authorization, contract tests and end-to-end coverage before claiming the pass gates. Local API demonstrations alone establish only the tested path.

## Application access control

Run all four FastAPI processes from the repository root. They share the local identity store in `.local/identity.sqlite3` (ignored by Git). Override with the same absolute `GRIDSENSE_AUTH_DB` path for every process if needed. PostgreSQL service accounts remain separate from operator accounts. Restrict filesystem access to the identity directory to the service owner. Use HTTPS with `GRIDSENSE_HTTPS=1` for shared hosting.

Bootstrap once from a trusted server terminal: `.\.venv-ml\Scripts\python.exe -m services.access admin`. Enter a new password when prompted. Then restart all services, including any legacy ML instance, and Vite. Sign in on the console and use **Access management** to create roles, create users, assign roles or disable accounts. The last enabled administrator is protected.

Admin manages identity and all operational features. Operator has full operational access including triage, approval and feedback. Viewer reads all panels and can query Knowledge. Inspector reads anomalies and records feedback. Analyst can read forecast, anomaly and Knowledge results. Custom roles select explicit capabilities. Include the panel read capability with its action capabilities for UI access. Session lifetime is one hour. Role reassignment and disablement revoke existing sessions. Manual smoke checks: anonymous protected request returns 401; viewer approval and directory access return 403; admin creates a custom role and user; disabling that account invalidates its session. Keep passwords and cookies out of logs and Git.
