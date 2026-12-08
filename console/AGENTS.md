# Operator console

Use strict React TypeScript with Vite. Run `npm run dev` from this directory (local port 5173). The root route is Operator Overview. Other panels are under /knowledge, /forecast, /anomalies and /operations. Keep the shared navigation and request inspector available across panels. Use the shared apiFetch wrapper. Never expose authorization headers, tokens or provider keys in the inspector.

Overview combines feeder peaks, a dated Random Forest alert count and current approvals and health. Label the scoring method and time. Keep unavailable values distinguishable from zero. Show kW for feeder load, kWh for meter energy and India time for operator-facing timestamps.

Forecast Explorer needs actual versus forecast, peak, baselines and model version. The Anomaly Inbox needs all-meter evidence, peer comparison, ranked shortlist and confirmed feedback. Knowledge needs citations and refusal states. Operations needs a complaint inbox, progressive trace, priority breakdown, confirmed decisions and persisted ticket details. Preserve loading, empty, error and degraded states. Platform Health, comprehensive authentication and full-stack contract coverage remain integration work.
