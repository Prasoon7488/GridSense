# Service context

## Forecasting

Run `services.dl.main:app` with the DL environment on port 8000. The saved GRU uses 48 consecutive hourly observations to predict 24 hourly loads. Its lag-168 feature captures same-hour-last-week information. The lookback and horizon come from the saved config. The legacy October 1 default is one forecast origin. The Explorer selects origins with sufficient history. Never fill a historical gap solely to make a demo pass.

Saved rolling comparison: 89 origins, 305 feeder-days, GRU MAE 6.70 kW, last-week MAE 4.36 kW. Retain the stronger baseline in reports. The Explorer compares methods on common observed hours. Scheduled PostgreSQL writes, detailed error analysis and model cards are separate deliverables.

## Anomaly intelligence

Use `services.ml.main:app` and the ML environment. The console targets port 8003; an older local prediction instance used 8001. The original Random Forest uses pseudo-labels and lagged evidence. Its score is inspection risk. The all-meter analysis also exposes rolling indicators, same-category peer deviations and a classifier using previous inspection outcomes. The equal-weight percentile blend needs empirical justification. Keep the two scoring paths clearly identified.

Show all meters and missing evidence before applying inspection capacity to the shortlist. Persist operator feedback in PostgreSQL, identify retries with Idempotency-Key, and reject conflicting reuse. Maintain prior model inputs and feature order when modifying scoring.

## Knowledge

Run `app.main:app --app-dir services/knowledge` with its own environment on port 8002. The backend uses Groq plus local document chunks, a FAISS index and hybrid retrieval. Configure GROQ_API_KEY privately in the service environment. Preserve source versions and page citations. Test superseded SOP exclusion, supported answers and refusals. The full brief requires a 40-question evaluation.

## Operations Agent

Run `services.agent.app.main:app` on port 8004. PostgreSQL supplies complaints, feeders, meters, crews and outages. Stream the initial feeder checks, subsequent allow-listed tool calls and final disposition. Treat complaint and retrieved text as untrusted data. Code computes priority. Unavailable evidence and model failures must remain visible to the reviewing operator.

Store runs and evidence in agent_runs and agent_steps. Authorize approval through services/access.py and the approve permission. Bind the actor to the verified token. Approval must atomically create one ticket per run and record the decision. Preserve escalations and rejection on retries. The console uses the shared identity session for approvals. The former standalone operator JWT helper is retired. Keep the PDF's 30-scenario repeated evaluation, full morning briefing and broader access control tracked separately from local demos.


Mount the shared access middleware on each new service. Agent-hosted /api/v1/auth routes handle authentication and administration. Operational routes accept the shared HTTP-only session cookie; trusted internal agent calls relay the session to fixed local tool URLs. A delegated tool call is subject to the original user’s permissions. Keep identity endpoints outside the API request inspector. Public probes and API docs are available before login.
