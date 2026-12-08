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
