-- Bronze is the immutable programme CSV mounted read-only by Compose.
-- Validate the full batch before publishing silver rows in the shared contract.
BEGIN;
SELECT pg_advisory_xact_lock(4240292);
CREATE TEMP TABLE raw_inspections (
    inspection_id text, meter_id text, inspected_on text, outcome text, inspector text
) ON COMMIT DROP;
\copy raw_inspections FROM '/bronze/inspections.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE validated (LIKE inspection_labels INCLUDING ALL) ON COMMIT DROP;
INSERT INTO validated
SELECT trim(inspection_id), upper(trim(meter_id)), inspected_on::date,
       lower(trim(outcome)), nullif(trim(inspector), '')
FROM raw_inspections;
DO $$
BEGIN
    IF EXISTS (SELECT FROM validated WHERE inspected_on IS NULL OR inspection_id = ''
               OR meter_id !~ '^M[0-9]{6}$') THEN
        RAISE EXCEPTION 'Invalid inspection identifier, meter or inspection date';
    END IF;
END $$;
INSERT INTO public.inspection_labels AS existing
SELECT * FROM validated
ON CONFLICT (inspection_id) DO UPDATE SET
    meter_id = excluded.meter_id, inspected_on = excluded.inspected_on,
    outcome = excluded.outcome, inspector = excluded.inspector
WHERE (existing.meter_id, existing.inspected_on, existing.outcome, existing.inspector)
   IS DISTINCT FROM (excluded.meter_id, excluded.inspected_on, excluded.outcome, excluded.inspector);
COMMIT;
