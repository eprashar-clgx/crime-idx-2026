# ADR 0025 — Crime cleaning and block-group counts run in SQL and are the model's default

- **Status:** Accepted
- **Date:** 2026-12-30
- **Issue:** #49 (part of #33)
- **Related:** [ADR 0019](0019-city-crime-bigquery-layout.md) (raw and config tables);
  [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md) (feature families, data
  diff, frozen Python); [ADR 0022](0022-in-city-block-group-label-in-sql.md) (in-city label);
  `src/features/crime/`, `scripts/diff_crime_counts.py`; #50 (rates and target)

## Context

The crime counts behind the target came from Python (`load_crime_data` to
`merge_all_bgs_with_crimes`). Each city publishes its own column names, date format and
offence codes. City crime points often sit within centimetres of a block-group edge, and the
two engines draw those edges differently: Python as flat lines in lon/lat, BigQuery
`GEOGRAPHY` as great circles.

## Evidence

**Data diff, all 20 cities.**

- Categories match for all 2,240,389 incidents in both outputs. The city × `geoid` keys and
  `within_city` match for all 22,772 rows.
- 564 incidents (0.025%), at 134 points, get a different block group. All are within 3 cm of
  a block-group edge. By city: San Francisco 164, Sacramento 134 (the highest share, 0.41%),
  Chicago 104, New York 73, Detroit 55, Houston 14, Kansas City 10, Washington DC 5,
  Milwaukee 3, Jacksonville 1, Seattle 1; none in the other nine.
- Testing those points against flat and great-circle edges reproduces both answers for 133
  points (549 incidents). The other is in New York (-73.870562, 40.669797; 15 incidents),
  under a micron from the edge of `360471208012`: Python counts it there, SQL gives it no
  block group.
- `total_count` differs in 238 rows. The largest are in San Francisco: `060750176043`
  (0 → 96) and `060750125033` (976 → 880).
- 339 incidents with unusable coordinates (Philadelphia 338, Pittsburgh 1) leave one step
  earlier in SQL. Python never matched them to a block group, so no count changes.
- New York publishes no arson code. SQL gives it `fire_count = 0`; Python has no such column.
  Nothing in the model reads it.

**Model effect** (`selected_v1+agency`, LOCO, 3 seeds, SQL counts against Python counts):

| Target | Block groups changed | Rate change (median / p95) | Within-city Spearman (mean / worst) | City-mean r² change | `recall@10` mean change; largest city drop in one seed |
|---|---|---|---|---|---|
| `wprop`, 20 cities | 121 of 20,054 (0.6%) | 5.1% / 45% | 0.9996 / 0.994 | +0.0009, +0.0000, +0.0002 | +0.0017; Detroit −0.033 |
| `wtotal`, 10 cities | 88 of 8,680 (1.0%) | 2.1% / 40% | 0.9999 / 0.9995 | +0.0030, +0.0062, +0.0050 | +0.0030; Oakland −0.028 |

No city loses `recall@10` in all three seeds. No gain is claimed: `wtotal` sits around the
0.005 threshold (ADR 0010), and the target itself changes, so each side is scored against its
own counts. The incumbent's scorecard moves by less than 0.001 on every metric.

**Not measured:** SQL with polygons that follow Python's flat edges (rejected below).

## Decision

- Feature family `crime` writes `stg_crime_incidents` (one row per `city`, `source_row`,
  `split_ord`), `stg_crime_step_counts` (rows left after each step, for the data diff) and
  `bg_crime_counts` (one row per `city`, `geoid`: every in-city block group, plus outside
  ones with at least one incident). #50 adds its steps to the same family.
- The SQL reads each city's column names and settings from `crime_incidents.city_config`,
  built from `CITIES`, which gains `date_format`. A date that doesn't match its format stops
  the run.
- `CRIME_BACKEND = "features"`: `build_bg_crime` reads `bg_crime_counts` by default.
  `backend="python"` still runs the frozen code. Each has its own cache folder.
- The incumbent is scored through `build_bg_crime` too, instead of reading the Python cache
  file directly, so it follows the same default as the model.
- The differences above are accepted. Neither edge type is more correct for a point within
  3 cm of a line.

**Rejected:** keeping Python as the default (#50 would build on counts the model doesn't
use); reshaping the polygons to copy flat edges (it changes `crime_boundaries` for transit,
roadway and the in-city label, with no expected benefit).

## Consequences

- **The cached model tables are not rebuilt here.** They hold Python counts and don't record
  it, while the code default says SQL. Rebuilding one city in the meantime mixes the two. They
  are rebuilt once, together, after #47, #48 and #49 merge and before #50 switches the
  target, with a copy of the current tables kept for comparison.
- Until that rebuild, the incumbent is scored on SQL rates while the cached model tables hold
  Python ones. The gap is the incumbent's change above: under 0.001 on every metric.
- No notebook is re-executed here. `02_regression_prediction` scores the incumbent and reads
  the cached model tables, so it is re-run with the rebuild. `04_bg_comparison` stays as the
  record behind ADR 0007: its own code reads the Python cache (`interim/bg_crime/`), which a
  fresh setup creates with `build_bg_crime(city, backend="python")`.
- A new city needs a `date_format` in `CITIES`, a reload of the config tables, and a rerun of
  families `city` and `crime`.
- `build_bg_crime` caches the SQL counts too. After rerunning the family, pass `refresh=True`.
- Revisit if a new city has many points on block-group edges.
