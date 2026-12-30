# ADR 0024 — Roadway features built in SQL (`crime_features.bg_roadway`)

- **Status:** Accepted
- **Date:** 2026-12-30
- **Issue:** #48 (part of #33)
- **Related:** [ADR 0016](0016-roadway-bigquery-raw-and-analysis-tables.md) (raw tables; asked
  for a boundary rule); [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md)
  (feature SQL, data diff); [ADR 0022](0022-in-city-block-group-label-in-sql.md) (city block
  groups); `docs/features/roadway_plan.md`; #67, #51

## Context

The seven roadway predictors were built in Python (`data_wrangling/roadway/`, geopandas).
ADR 0021 asks each port to copy today's values first, quirks included. Many street
intersections lie exactly on a block-group line, so the SQL needs a stated rule for them.

## Decision

**Feature family `roadway` builds the predictors, and `FEATURE_SOURCES["roadway"]` reads
`crime_features.bg_roadway`.** The Python stays frozen until #51.

- **Steps** (`src/features/roadway/`): TIGER roads and edges filtered and de-duplicated;
  counties per city; street nodes; junctions; block groups. `bg_roadway` has one row per
  block group whose centroid is in the city.
- **Points on a block-group line** keep today's rule, with plain BigQuery predicates:
  - `ST_INTERSECTS` for `roadway_ramp_count` and `roadway_intersection_density`: a ramp or
    intersection on the line counts in every block group it touches;
  - `ST_WITHIN` for `roadway_x_ratio` and `roadway_deadend_share`: a street node on the line
    counts in none.
- **TIGER coordinates are rounded to 6 decimals** before those tests, as ADR 0016 does on read.
- **Quirks at county and state lines are kept** and are fixed in #67.
- **Tolerances:** counts exact; ratios 1e-9; densities 1%; distances 1% plus 2 m. Block
  groups outside them are listed with their cause by `scripts/diff_roadway.py`, which fails
  if any is unexplained.

## Evidence

**Boundary rule.** Block groups whose value differs from the Python, out of 20,439, when a
point counts as "on the line" within a given distance:

| "On the line" means | Intersection count | `roadway_x_ratio` | `roadway_deadend_share` |
|---|---:|---:|---:|
| **Touching (chosen)** | 71 | 57 | 29 |
| Within 1 mm | 358 | 285 | 168 |
| Within 1 cm | 2,148 | 1,815 | 989 |
| Within 10 cm | 9,248 | 7,859 | 4,736 |

One of the 71 is a rounding artefact of how the count was recovered from the density.

**Data diff** (`scripts/diff_roadway.py`, 20 cities, 20,439 block groups): no missing keys, no
missing-value mismatches.

| Column | Outside tolerance |
|---|---:|
| `roadway_nearest_ramp_m`, `roadway_nearest_interstate_m` | 0 |
| `roadway_ramp_count` | 2 |
| `roadway_arterial_density` | 63 |
| `roadway_intersection_density` | 70 |
| `roadway_x_ratio` | 57 |
| `roadway_deadend_share` | 29 |
| **Any column** | **149 (0.7%)** |

Repeating the Python calculation with BigQuery's geometry gives the SQL value for all 221
values in those 149 block groups. For two of them (San Francisco `060750206022` and
`060750260013`) it does so only within 2 cm of road length, an allowance added to
`scripts/diff_roadway.py` after seeing them. It affects the script's "explained" label, not the
tolerances. There are three causes:

- **Edges.** BigQuery draws a block-group edge as a great circle; the Python drew a straight
  line in EPSG:5070. A point or a road running along a long
  edge can change side; the points that did were at most 1.8 cm from the line.
- **Rounding.** The Python missed some points that lie exactly on a line by about 1e-10 m, so
  it broke its own rule. The SQL doesn't.
- **Scale.** EPSG:5070 changes lengths by up to about 1%, depending on place and direction.
  This accounts for 45 of the 63 arterial densities, 33 of them in Seattle, where the road
  lengths differ by at most 1.04%, just past the 1% tolerance. The other 18 are roads running
  along an edge; the largest is 91 m of road (Sacramento `060670052051`).

Neither length is exact. For a north–south road in Seattle the density is 0.7% low in
EPSG:5070 and 0.3% high in BigQuery, against the GRS80 ellipsoid; in Houston EPSG:5070 is the
closer of the two. The user accepted these 45 differences on 2026-12-30 rather than reproduce
EPSG:5070 lengths in SQL.

**Model effect.** Paired LOCO, `selected_v1+agency`, SQL minus Python roadway, seeds 0, 1, 2:

| Target | Change in `r2_city` | Change in `r2_pooled` | `recall@10` not worse in |
|---|---|---|---|
| `wprop` (20 cities) | +0.0018, +0.0000, +0.0006 | +0.0011, −0.0005, +0.0022 | 70–80% of cities |
| `wtotal` (10 cities) | −0.0002, +0.0030, +0.0020 | −0.0019, +0.0018, +0.0001 | 70–80% of cities |

All are under ADR 0010's 0.005, so there is no measurable difference. The within-city Spearman
between the old and new columns averages at least 0.9998; the lowest in any city is 0.9985
(`roadway_x_ratio`, DC).

**Not measured:** block groups outside the 20 model cities.

## Consequences

- The family runs in a few minutes in BigQuery.
- A spatial join that also has an equality on city or county loses BigQuery's spatial index
  (step 06: stopped unfinished after 5 minutes, against 2 minutes). Join on the geometry
  alone and filter by county afterwards.
- `ingestion.roadway` loads raw tables only. The old `roadway.tiger_*_2024_analysis` tables
  are no longer rebuilt, so after a raw reload the frozen Python would read old data. #51
  drops them with the Python.
- `bg_roadway` covers the 20 model cities only.
