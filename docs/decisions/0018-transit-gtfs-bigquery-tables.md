# ADR 0018 — GTFS transit feeds in BigQuery: raw tables and layout

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #27
- **Related:** amends [ADR 0002](0002-gtfs-transit-ingestion.md) (feeds were read from
  local zips); [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion
  layer); ADR 0015 (feature work in SQL); issue #33

## Context

The transit features read 32 GTFS zips under `data/raw/transit/{city}/` with `gtfs-kit`
(ADR 0002). The SDAP handoff moves every source into BigQuery (ADR 0014), and later all
feature work becomes SQL (ADR 0015, #33). BigQuery can't read zips. Until #33 lands,
the existing Python feature code reads the BigQuery tables, and its output must not
change.

## Decision

**`python -m ingestion.transit` loads every GCS zip into a `transit` dataset as raw
tables, one per GTFS file, combined across feeds.**

- **Source:** the zips under `gs://geospatial-projects/location_inc/crime/2025/data/raw/transit/<city>/<feed_id>-<snapshot>.zip`.
  The city is the folder name; only the latest snapshot of each feed is loaded. The
  loader doesn't read `TRANSIT_FEEDS`, because `ingestion` can't import
  `regression_modelling`; the folder layout is enough.
- **Tables:** `transit.gtfs_stops`, `gtfs_routes`, `gtfs_trips`, `gtfs_stop_times`,
  `gtfs_calendar`, `gtfs_calendar_dates` and `gtfs_frequencies`. `frequencies` is
  loaded because gtfs-kit counts headway-based trips from it.
- **Values as published:** every GTFS column is `STRING`; empty fields become NULL.
  Nothing is trimmed or typed. Cleaning, such as the padded ids handled by
  `_clean_feed_ids`, is SQL under #33; until then the Python reader still cleans.
- **Added columns:** `city`, `feed_id` (the Mobility Database id), `feed_snapshot` (the
  zip's date stamp, kept as text because stamps vary: `20260917`, `202511251947`) and
  `file_row` (0-based row in the file). Tables are clustered by `city, feed_id`.
- **One copy per city:** a feed listed by two cities (BART: San Francisco and Oakland)
  is loaded once for each, so every row has one city.
- **Manifest:** `transit.gtfs_files` has one row per file loaded, with its own columns
  in file order and its row count. The combined tables hold the union of all feeds'
  columns, so this is how a feed is rebuilt exactly.
- **Reader:** `regression_modelling.data_wrangling.transit.feeds.read_feed_bq` pulls one
  feed's files in file order, writes them back as GTFS text files and reads them with
  `gk.read_feed`. gtfs-kit's own NA handling and types then apply as they did to the zip.
  The per-stop Parquet stays as the cache (`refresh=False`).
- **Registry:** `INGEST_SOURCES["transit"]` lists the tables; its `snapshot` is the date
  of the GCS copy (2026-10-02).

## Consequences

- The zips stay in GCS as the raw copy. The local `data/raw/transit/` copy is no longer
  read; `transit_raw_dir` and `transit_feed_zip` are removed.
- Rebuilding the per-stop tables needs BigQuery credentials and pulls about 34M
  `stop_times` rows.
- BART's rows are stored twice (about 81k `stop_times` rows).
- `scripts/check_transit_bq.py` compares a BigQuery rebuild with the cached per-stop and
  block-group Parquet files.

**Amendment (2026-12-30, #47):** the reason given above for loading `frequencies` was wrong.
The transit features count rows of `trips`, so headway-based trips were never expanded, in
Python or in SQL. It changes nothing today: `gtfs_frequencies` is empty for all 32 feeds.
A future feed that uses it would have its service undercounted.
