BEGIN;
SELECT pg_advisory_xact_lock(4240291);
CREATE SCHEMA IF NOT EXISTS platform_meta;
CREATE TABLE IF NOT EXISTS platform_meta.migrations (
  version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
);
SELECT NOT EXISTS (SELECT FROM platform_meta.migrations WHERE version=1) AS apply_v1 \gset
\if :apply_v1
\ir 001_contract.sql
INSERT INTO platform_meta.migrations(version) VALUES (1);
\endif
SELECT NOT EXISTS (SELECT FROM platform_meta.migrations WHERE version=2) AS apply_v2 \gset
\if :apply_v2
\ir 002_access.sql
INSERT INTO platform_meta.migrations(version) VALUES (2);
\endif
SELECT NOT EXISTS (SELECT FROM platform_meta.migrations WHERE version=3) AS apply_v3 \gset
\if :apply_v3
GRANT TEMPORARY ON DATABASE gridsense TO gs_ingest;
INSERT INTO platform_meta.migrations(version) VALUES (3);
\endif
\getenv ingest DB_INGEST_PASSWORD
\getenv forecast DB_FORECAST_PASSWORD
\getenv anomaly DB_ANOMALY_PASSWORD
\getenv agent DB_AGENT_PASSWORD
SELECT length(:'ingest') > 0 AND length(:'forecast') > 0 AND
       length(:'anomaly') > 0 AND length(:'agent') > 0 AS credentials_ready \gset
\if :credentials_ready
ALTER ROLE gs_ingest PASSWORD :'ingest';
ALTER ROLE gs_forecast PASSWORD :'forecast';
ALTER ROLE gs_anomaly PASSWORD :'anomaly';
ALTER ROLE gs_agent PASSWORD :'agent';
\else
DO $$ BEGIN RAISE EXCEPTION 'Missing application database credentials'; END $$;
\endif
COMMIT;
