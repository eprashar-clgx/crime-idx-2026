# ADR 0014 — One `ingestion` package for source → GCS → BigQuery loaders

- **Status:** Accepted
- **Date:** 2026-12-07
- **Issue:** #30
- **Related:** amends [ADR 0001](0001-task-oriented-module-restructure.md);
  [ADR 0009](0009-deployment-artifacts-deferred.md) (SDAP handoff);
  concept [Organising `src/` by pipeline stage](../concepts/pipeline-stage-package-layout.md);
  issues #21, #22, #26, #27, #28, #29

## Context

The SDAP handoff moves every external source into BigQuery (#21, #22, #26–#28), and the
model then reads from there. Under ADR 0001 there was no obvious home for these loaders:

- Raw-file parsing is split across modules. City crime (`load_crime_data`, the
  `CityConfig` parsing fields) lives in the foundation. GTFS, TIGER/HPMS, Location Inc
  `.sav` and UCR reading live in `regression_modelling/data_wrangling`.
- "Each loader lives with its source's code" would put ingestion in two packages, and
  each of the parallel loader issues would write its own BigQuery helper.
- Engineering will likely re-implement ingestion on their own scheduler. They need one
  self-contained place to read, separate from the features that use the tables.
- A colleague's FBI loader (now in another repo) will move here too.

## Decision

**Add a top-level `src/ingestion/` package as a layer between the foundation and the
tasks.** It is not a statistical task. It moves data from a source into BigQuery.

- **One sub-package per source:** `ingestion/<source>/` holds raw-file parsing, the loader
  (`load.py`, run as `python -m ingestion.<source>`) and later the download-from-source
  script (`download.py`). Notebooks go in `notebooks/ingestion/<source>/`.
- **Shared pieces:**
  - `ingestion/bigquery.py`: one client; loads replace the whole table
    (`WRITE_TRUNCATE`), so every loader is safe to rerun; geometry is written as WGS84
    `GEOGRAPHY`.
  - `ingestion/constants.py`: the `INGEST_SOURCES` registry (publisher, update frequency,
    GCS prefix, tables, snapshot, issue).
  - `ingestion/config.py`: GCS paths.
- **Import rules:**
  - `ingestion` imports only the foundation (`crime_blockgroup_mapping`), e.g.
    `CITIES` and `load_crime_data`.
  - Task packages may import `ingestion`: table ids from the registry, and the
    helpers.
  - The foundation never imports `ingestion`.
- **What stays where it is:** feature building (and the readers that switch to
  BigQuery) stays in the task packages. Each source issue moves only the raw-file code
  its loader needs, e.g. #21 moves `read_sav_from_gcs` into `ingestion`.
- **BigQuery layout:** one dataset per source, in the `US` location of project
  `clgx-gis-app-dev-06e3`. The table layout is recorded by each source's issue.

## Consequences

- ADR 0001's "one folder per task plus one foundation" becomes "plus one ingestion
  layer". No existing code moves in this change.
- `regression_modelling/data_wrangling/sources.py` keeps its own BigQuery client for
  feature queries for now. It can switch to `ingestion.bigquery.client()` later.
- The registry is the source list for the pipeline diagram (#29). Its update
  frequencies are "to confirm" until #29 checks them against the publishers.
- Whether to reorganise all of `src/` by pipeline stage is left open in the concept
  doc, to be decided after #29's target diagram.
