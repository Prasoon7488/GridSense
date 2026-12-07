REVOKE ALL ON DATABASE gridsense FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

CREATE ROLE gs_ingest LOGIN;
CREATE ROLE gs_forecast LOGIN;
CREATE ROLE gs_anomaly LOGIN;
CREATE ROLE gs_agent LOGIN;

GRANT CONNECT ON DATABASE gridsense TO gs_ingest, gs_forecast, gs_anomaly, gs_agent;
GRANT USAGE ON SCHEMA public TO gs_ingest, gs_forecast, gs_anomaly, gs_agent;
GRANT SELECT, INSERT, UPDATE ON feeders, meters, meter_readings, clean_load, weather,
  inspection_labels, complaints, outage_events, crews TO gs_ingest;
GRANT INSERT ON quarantine_rows TO gs_ingest;
GRANT USAGE ON SEQUENCE quarantine_rows_id_seq TO gs_ingest;

GRANT SELECT ON feeders, clean_load, weather, outage_events TO gs_forecast;
GRANT SELECT, INSERT, UPDATE ON forecasts, forecast_errors TO gs_forecast;
GRANT SELECT ON feeders, meters, meter_readings, clean_load, weather TO gs_anomaly;
GRANT SELECT, INSERT, UPDATE ON anomaly_scores, inspection_labels TO gs_anomaly;

GRANT SELECT ON complaints, crews, outage_events, feeders, meters TO gs_agent;
GRANT SELECT, INSERT, UPDATE ON agent_runs, agent_steps, tickets TO gs_agent;
GRANT INSERT ON audit_log TO gs_agent;
GRANT USAGE ON SEQUENCE audit_log_id_seq TO gs_agent;

CREATE INDEX outage_events_feeder_start ON outage_events(feeder_id, start_ts);
CREATE INDEX anomaly_scores_meter_time ON anomaly_scores(meter_id, scored_at DESC);
CREATE INDEX complaints_received_time ON complaints(received_ts);
