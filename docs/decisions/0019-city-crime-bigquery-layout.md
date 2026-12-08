# ADR 0019 — City crime in BigQuery: raw tables, config tables and naming

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #26
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion layer);
  [ADR 0015](0015-feature-work-in-sql.md) (feature work in SQL);
  [ADR 0016](0016-roadway-bigquery-raw-and-analysis-tables.md) (same raw-table pattern for roadway); issue #33 (SQL cleaning);
  `src/ingestion/city_crime/`, `data/README.md`

## Context

The 20 cities' incident files move into BigQuery (`clgx-gis-app-dev-06e3.crime_incidents`).
Under ADR 0015, cleaning (year filter, splitting multi-offence cells, placeholder points,
de-duplication, category mapping) becomes SQL under #33, so #26 loads raw data only.
The facts that shaped the layout:

- `crime_incidents` already holds two tables owned by someone else, named
  `<city>_<since-year>_<load date>` (`seattle_2008_20260408`).
- Several feeds hold years of history (Detroit, Denver, Jacksonville, ...) and a few stray
  dates as old as 1905, so the earliest date in a file is not a useful "since" year.
- Many incident points sit 2–8 cm from a block-group edge, because geocoders snap them to
  street centrelines. Rounding coordinates to 6 decimals (shapely's WKT default) changed
  the block group of 3,928 Chicago rows and 9,966 New York rows.
- `load_crime_data` reads CSVs with the python engine and skips malformed lines, so a
  plain `bq load` can return a different row count.
- `load_crime_data`'s de-duplication keeps the first row of each group, so row order
  matters. BigQuery doesn't keep it.

## Decision

**Raw tables, one per city:** `crime_incidents.<city>_<year>_<snapshot>`.
- `<city>` is the `CITIES` key; `<year>` is the year of `date_col` with the most rows. The
  loader warns when it isn't 2025, which flags multi-year feeds.
- `<snapshot>` is `ingestion.city_crime.constants.SNAPSHOT` (YYYYMMDD), one date for the
  whole load. A rerun with the same snapshot replaces the same tables (`WRITE_TRUNCATE`);
  new files mean a new snapshot and new tables. `constants.py` registers each city's year
  (`RAW_YEARS`) and table name (`RAW_TABLES`), which feed `INGEST_SOURCES["city_crime"]`
  the way the roadway and transit entries are built. The loader recomputes the busiest
  year and refuses to load if the name no longer matches. Readers take ids from
  `RAW_TABLES`.
- Columns: every published column as STRING under its original header, parsed as
  `load_crime_data` parses it (`NA`/`NULL`/empty → NULL), plus:
  - `source_row` — 1-based row order in the parsed file;
  - `geom` — WGS84 `GEOGRAPHY` point built by `crime_points` and reprojected in Python
    (BigQuery can't reproject), written at full precision; NULL without usable
    coordinates.
- The table description reconciles the row count with the file: physical lines, CSV
  records, rows loaded, malformed lines skipped and blank records.

**City config tables**, rewritten from `CITIES` on every run (`CITIES` stays the source of
truth): `city_config`, `city_code_map`, `city_refine_patterns` (RE2-checked on load) and
`city_drop_points`. Column-name fields hold the raw tables' published headers, so SQL can
use them directly.

**Full-precision geometry** comes from `ingestion.bigquery.to_bq_frame`, which writes WKT with
`rounding_precision=-1` (landed with ADR 0016).

**Datum: the convention of ADR 0016.** `geom` is what `load_crime_data` builds today. For
Sacramento (EPSG:2226) and Dallas (EPSG:2276) that is a NAD83 state plane converted to
EPSG:4326 by pyproj, which is a null datum shift (checked: `to_crs(4326)` and
`to_crs(4269)` agree exactly). So `geom` carries NAD83 values tagged as WGS84, like raw TIGER
and the BG polygons. Columbus (EPSG:3857) and the lon/lat feeds are stored as published.
No real datum transform is applied anywhere, and #33 must keep it that way.

**Interim reader:** `regression_modelling.data_wrangling.dataset.pull_raw_incidents` reads
the raw table (minus `geom`) with `ingestion.bigquery.client()`, sorts by `source_row`, and
caches it to `data/interim/crime_incidents/{city}.parquet`. `build_bg_crime` passes it to
`load_crime_data(cfg, raw=...)`, which stays plain pandas. #33 removes `raw=` once the
cleaning is SQL.

## Consequences

- `build_bg_crime` from BigQuery gives identical block-group tables for all 20 cities
  (`scripts/check_city_crime_bq.py`).
- Table names don't say "since": `denver_2022_…` holds 2021–2026. The table description
  gives the busiest year and the row reconciliation.
- First pulls of large tables use the REST API (no BigQuery Storage client installed);
  the Parquet cache makes this a one-time cost.
- A SQL block-group join (#33) won't match today's counts exactly even with exact points:
  BigQuery's spherical edges differ from GEOS's planar ones for points on an edge.
- Revisit the naming if a city's files are refreshed on different schedules, since one
  snapshot then no longer describes every table.
