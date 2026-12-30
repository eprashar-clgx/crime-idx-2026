# ADR 0016 — Roadway data in BigQuery: raw and analysis tables

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #28
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion package);
  [ADR 0015](0015-feature-work-in-sql.md) (feature work in SQL, PR #35);
  `docs/features/roadway_plan.md` §5–6

## Context

The roadway features were built from TIGER/Line zips downloaded from the Census Bureau and
HPMS sections pulled from FHWA's live ArcGIS service, cached under `data/`. The raw files
are now in GCS (`…/data/raw/roadway/`, copied 2026-10-02), and the SDAP handoff moves
every source into BigQuery. Future roadway feature logic will be written in SQL against
these tables.

## Decision

**Load the files into dataset `roadway` in `clgx-gis-app-dev-06e3` (US) with
`python -m ingestion.roadway`. Each source gets a raw table, and the build reads analysis
tables derived from them in SQL.**

- **Raw tables keep everything the files hold:**
  - `tiger_roads_2024` (37 county zips, 796,638 rows);
  - `tiger_edges_2024` (65 county zips, 4,029,596 rows);
  - `hpms_2024` (37 county pulls, 286,735 rows).

  Each adds `state_fips` and `county_fips` from the file name (HPMS also `state_usps`) and a
  `geometry` GEOGRAPHY column. Attribute names are lower-cased.
- **Rows are not deduplicated across files.** An edge on a county line is in both
  counties' EDGES files, and an HPMS ramp pulled by a padded bbox can be in several county
  pulls. The readers dedupe as before (`(tlid, end)` and `objectid`).
- **Analysis tables are built in SQL from the raw tables** (`ingestion/roadway/sql/`; that
  location is provisional, and #33 under ADR 0015 settles where feature SQL lives, so it
  is not a precedent):
  - `tiger_roads_2024_analysis`: MTFCC S1100/S1200/S1630; `linearid`, `mtfcc`, `fullname`.
  - `tiger_edges_2024_analysis`: road and path edges (MTFCC S1xxx); `tlid`, `mtfcc`,
    `tnidf`, `tnidt`.

  HPMS was filtered when it was pulled, so it has no analysis table. Any processing
  after the raw load is written in SQL.
- **TIGER coordinates are stored unchanged.** TIGER is NAD83 (EPSG:4269) and GEOGRAPHY is
  WGS84. The loader re-tags the coordinates rather than transforming them (the datums
  differ by about 1–2 m), and the readers re-tag them as NAD83. The feature build therefore
  sees exactly the Census coordinates.
- **Geometry is written at full precision.** `ingestion.bigquery.to_bq_frame` now writes
  WKT with `rounding_precision=-1`. Shapely's default of 6 decimals moves points by up to
  ~0.1 m.
- **TIGER coordinates are rounded back to 6 decimals on read.** GEOGRAPHY returns about
  15% of coordinates up to ~1e-14° off. TIGER lon/lat are exact 6-decimal values, and BG
  lines follow TIGER edges, so many junctions and ramps lie exactly on a BG boundary.
  Without rounding, that jitter flips `intersects`/`within` tests: intersection density
  changed in 6,251 of 20,439 BGs. HPMS coordinates are full precision and are not rounded.
- **Topology ids are kept exactly.** `tlid`, `tnidf` and `tnidt` are INT64. Node
  classification uses the ids, never rebuilt geometry.
- **Readers and caches.** `roadway.tiger` and `roadway.hpms` read one county at a time
  through `sql/pull/roadway_*.sql`, with table ids from `INGEST_SOURCES["roadway"]`. They
  keep their Parquet caches under `data/interim/roadway/` (`refresh=False`). The HPMS
  cache moves there from `data/raw/`. The caches are an offline backup and a comparison
  baseline.
- **Download code moved, not deleted.** The Census and HPMS download functions are now in
  `ingestion/roadway/download.py`. Nothing in the pipeline calls them.

## Consequences

- `roadway.parquet` rebuilt from BigQuery matches the file-built table
  (`scripts/check_roadway_bq.py`, #28). The TIGER caches and every TIGER-derived feature are
  bit-identical. `roadway_arterial_density` differs in 9 of 20,439 BGs, by at most 3 mm of
  arterial length, where an HPMS line runs along a BG boundary.
- SQL features in BigQuery will hit the same issue: TIGER-derived points sit exactly on BG
  boundaries, and the boundary rules (`intersects` counts a point in every BG it touches,
  `within` drops it) depend on exact coincidence. The SQL port (ADR 0015) needs an explicit
  rule for points on a boundary.
- **Datum convention.** Raw TIGER GEOGRAPHY holds NAD83 coordinates tagged as WGS84. That
  matches today's Python: pyproj's EPSG:4269→4326 is a null shift (checked), so the BG
  polygons (`boundaries.load_state_block_groups`) and crime points reprojected from
  NAD83 state planes also carry NAD83 values. A true datum transform anywhere (a grid-based
  pyproj pipeline, or a source natively in WGS84 G-realisations) would add a 1–2 m offset
  against points that lie within cm of BG edges. #33 must keep one convention for every
  source and for the BG polygons.
- SQL feature work can start from the analysis tables. A raw table can feed a new
  analysis table without reloading the files.
- A new vintage means new files in GCS and new `_{year}` tables, registered in
  `ingestion.roadway.constants`.
- Raw tables duplicate county-line rows, so queries over them must dedupe on `tlid`
  (edges) or `objectid` within a state (HPMS).

## Amendment 1 — analysis SQL moved to `src/features/roadway/` (2026-12-30, #48)

The analysis steps are now `01_tiger_roads.sql` and `02_tiger_edges.sql` in feature family
`roadway` and write `crime_features.stg_roadway_tiger_{roads,edges}`. `python -m
ingestion.roadway` loads the raw tables only. The `roadway.tiger_*_2024_analysis` tables stay
for the frozen Python build but are no longer rebuilt; #51 drops them. The rule for points on
a block-group boundary is in [ADR 0024](0024-roadway-features-in-sql.md).
