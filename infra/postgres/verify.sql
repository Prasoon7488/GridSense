\set ON_ERROR_STOP on
DO $$
BEGIN
 IF (SELECT count(*) FROM pg_tables WHERE schemaname='public') <> 17
 OR (SELECT array_agg(version ORDER BY version) FROM platform_meta.migrations) <> ARRAY[1,2]
 THEN RAISE EXCEPTION 'Unexpected schema or migration history'; END IF;
END $$;
\getenv pw DB_INGEST_PASSWORD
\setenv PGPASSWORD :pw
\connect gridsense gs_ingest
BEGIN;
INSERT INTO feeders(feeder_id,zone) VALUES ('__db_check__','test');
ROLLBACK;
\getenv pw DB_FORECAST_PASSWORD
\setenv PGPASSWORD :pw
\connect gridsense gs_forecast
BEGIN;
SELECT feeder_id FROM clean_load LIMIT 1;
INSERT INTO forecasts VALUES ('__db_check__',now(),1,'test');
DO $$ BEGIN
  BEGIN
    DELETE FROM agent_runs WHERE false;
    RAISE EXCEPTION 'Forbidden cross-service write succeeded';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END $$;
ROLLBACK;
\getenv pw DB_ANOMALY_PASSWORD
\setenv PGPASSWORD :pw
\connect gridsense gs_anomaly
BEGIN;
INSERT INTO anomaly_scores(run_id,meter_id,score,rank,model_version) VALUES ('__db_check__','test',0,1,'test');
ROLLBACK;
\getenv pw DB_AGENT_PASSWORD
\setenv PGPASSWORD :pw
\connect gridsense gs_agent
BEGIN;
INSERT INTO audit_log(actor,action) VALUES ('test','permission-check');
DO $$ BEGIN
  BEGIN
    UPDATE audit_log SET actor='test' WHERE false;
    RAISE EXCEPTION 'Audit modification succeeded';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END $$;
ROLLBACK;
