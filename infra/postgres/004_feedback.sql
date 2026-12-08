CREATE TABLE inspection_feedback_notes (
    inspection_id text PRIMARY KEY REFERENCES inspection_labels ON DELETE CASCADE,
    notes text NOT NULL
);
GRANT SELECT, INSERT ON inspection_feedback_notes TO gs_anomaly;
