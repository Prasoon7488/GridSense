# Data and provenance

The supplied synthetic source files in `raw/` are read-only Bronze inputs. Use the data card for label bias and synthetic-data limitations. Normalize units and store hourly start timestamps in UTC. Display dates and times in Asia/Kolkata. Preserve gaps, estimates, rejected-row reasons and source provenance.

The demonstrated inspection flow validates all 84 source outcomes, upserts the Silver table `public.inspection_labels` in PostgreSQL, and exports `gold/inspection_labels.csv`. The verified historical evaluation had 29 inspections in the test-reading window, 21 scored and 8 missing required historical rows. Recompute counts for new datasets. Keep demo records out of the historical evaluation.

Gold model inputs include `dl_test.csv` and `ml_test_labelled.csv`. Training needs separate training files. Existing CSV inputs do not establish that the full raw meter, weather and feeder-load pipeline has populated PostgreSQL. Check with the forecasting squad for its original cleaning job before duplicating it.
