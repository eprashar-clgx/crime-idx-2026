# ADR 0020 — Cartographic block groups and places in BigQuery

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #45 (part of #33)
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion layer);
  [ADR 0015](0015-feature-work-in-sql.md) (feature work in SQL);
  [ADR 0016](0016-roadway-bigquery-raw-and-analysis-tables.md) (datum and precision);
  [ADR 0019](0019-city-crime-bigquery-layout.md); issues #49, #52, #56;
  `src/ingestion/boundaries/`, `scripts/check_boundaries_bq.py`

## Context

The SQL feature families (#33) need the block-group and place polygons in BigQuery.
Today's Python reads them from local files: the Census 1:500k cartographic boundary files
`cb_2025_{state}_bg_500k.zip` (`CityConfig.bg_zip`) and `cb_2024_us_place_500k`
(`PLACES_PATH`), plus the national `cb_2025_us_bg_500k.zip` for neighbour features. All of
them were copied to GCS (`…/data/raw/boundaries/`) on 2026-10-02.

The facts that shaped the load:

- The per-state BG zips are cut from the national file: for the 16 states with a model city,
  the block groups and geometries are identical (`geom_equals_exact`, tolerance 0).
- The files are NAD83 (EPSG:4269). Their coordinates are not on a 6-decimal grid, unlike
  TIGER/Line's.
- Shapefiles store exterior rings clockwise. A BigQuery load job rejected the national file
  ("Multipolygon contains polygons with overlap area larger than hemisphere"), although
  `ST_GEOGFROMTEXT` parses every row with its defaults.
- Another team's `boundary.census_blockgroup` (full TIGER/Line) feeds the parcel build SQL.
  It is not this data.

## Decision

**Load both national files into dataset `crime_boundaries` with
`python -m ingestion.boundaries`:**

- `cb_bg_2025`: 242,298 block groups;
- `cb_place_2024`: 32,612 places.

Names carry the `cb_` prefix and the vintage, so TIGER/Line polygons (#52) or a new vintage
get their own tables. The table description records the Census build date (BGs 2026-04-10,
places 2025-03-13). The registry snapshot is the GCS copy date, as for the other sources.

- **Every attribute is kept, lower-cased** (ADR 0016's raw-table pattern). `geoid` is the
  12-char BG key in `cb_bg_*` and the state + place key in `cb_place_*`.
- **Only the national BG file is loaded.** The state zips add nothing.
- **Only the Census places file is loaded.** The GCS folder also holds
  `cb_2024_us_place_w_clark.*`, the Census file plus a Clark County polygon made in QGIS.
  No code reads it, and Las Vegas uses Census place 32-40000. Whether Las Vegas should cover
  the LVMPD footprint instead is #56.
- **Datum: ADR 0016's convention.** NAD83 coordinates are re-tagged as WGS84, not
  transformed. Today's Python does the same (pyproj's 4269→4326 is a null shift).
- **Rings are re-ordered to BigQuery's orientation** (exterior counter-clockwise) with
  `shapely.orient_polygons` before the load. Only the vertex order changes, never a
  coordinate, and the polygons then mean the same thing whether or not a reader treats
  orientation as significant. No `make_valid` repair is needed. The re-ordering lives in
  `ingestion.boundaries`, not in the shared `to_bq_frame`. Any other loader that writes
  polygons read from a shapefile must do the same.
- **Full precision, no rounding on read.** `to_bq_frame` writes full-precision WKT. Reads
  return vertices up to 1.4e-14° off; unlike TIGER, the coordinates aren't on a 6-decimal
  grid, so ADR 0016's rounding on read does not apply.
- **The Python readers stay on the local files** (`crime_blockgroup_mapping.boundaries`).
  They are frozen until the SQL port's final check. The foundation can't import
  `ingestion` anyway.

## Consequences

`scripts/check_boundaries_bq.py` passes:

- the 16 state zips equal the national file;
- for all 20 cities, `label_bgs_within_city` on the BigQuery polygons gives the same BG set
  and `within_city` labels as on the files;
- the SQL rule `ST_WITHIN(ST_CENTROID(bg), place)` flips no block group in any city;
- `ST_AREA` agrees with the spherical geodesic area of the file polygons to 3.8e-7.

Other consequences:

- **`ST_AREA` is spherical.** It differs from an ellipsoidal area (e.g. EPSG:5070) by
  latitude (median BG): +0.3% below 20°N (Hawaii, Puerto Rico), +0.15% at 20–30°N, ~0 at
  30–40°N, −0.15% at 40–50°N, −0.6% in Alaska. SQL densities should keep dividing by the
  Census `aland`, as the Python does.
- The SQL in-city label rule matches the Python on these polygons. Where that rule lives is
  for the SQL port to settle (#33), not this loader.
- A new vintage means new files in GCS and new `cb_*_{year}` tables, registered in
  `ingestion.boundaries.constants`.
