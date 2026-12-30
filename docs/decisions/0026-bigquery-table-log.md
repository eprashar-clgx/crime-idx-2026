# ADR 0026 — Every BigQuery table is logged in `docs/bigquery_table_log.md`

- **Status:** Accepted · **Date:** 2026-12-30 · **Issue:** #62
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md),
  [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md);
  `scripts/bigquery_table_log.py`

**Decision:** one Markdown table lists every BigQuery table this project creates, and the
tables from Jonathan's NeighborhoodScout work that it reads or is about to read. Each row has
the source script, stage, author and description, written by hand. A script fills in rows,
columns and last updated, and reports unlogged or missing tables. Updating the log is part of
every PR that changes a table. Stages: onboarding, reference, cleaning, feature engineering,
model-ready, validation.

**Why:** the engineering team needs one place to see what exists, what built it and what is
safe to build on. BigQuery knows sizes and dates but not the source script or stage, so those
are written by hand and the rest is filled in. Shared datasets such as `work_eprashar` hold
unrelated tables, so there only the logged tables are checked.
