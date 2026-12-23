# ADR 0022 — The in-city block-group label is built in SQL as `crime_features.stg_city_bgs`

- **Status:** Accepted · **Date:** 2026-12-23 · **Issue:** #54 (part of #33)
- **Related:** [ADR 0020](0020-cartographic-boundaries-bigquery.md) (polygons; left the rule's
  home to #33); [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md) (naming,
  data diff, frozen Python); `src/features/city/01_bgs.sql`, `scripts/diff_city_bgs.py`; #56

**Decision:** feature family `city` writes `crime_features.stg_city_bgs`, one row per
city × `geoid` for every block group in the city's state, with
`within_city = ST_WITHIN(ST_CENTROID(bg), place)` against the union of the city's place
polygons from `crime_incidents.city_config`. This `stg_` table is the family's output: there
is deliberately no `bg_city`, and other families read it by declaring `depends_on=("city",)`.
`crime_blockgroup_mapping/boundaries.py` is frozen.

**Why:** transit (#47), roadway (#48) and crime (#49) need the same city block groups, and
`geoid` repeats across cities that share a state, so the grain can't be one row per `geoid`.
BigQuery's spherical centroid gives the same label as the Python planar one for all
224,480 rows of the 20 cities (data diff on `city`, `geoid`: 0 flips). Which footprint Las
Vegas uses is a `CITIES` setting (#56), not a SQL change.
