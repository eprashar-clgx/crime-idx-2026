# ADR 0023 — Transit features built in SQL (`crime_features.bg_transit`)

- **Status:** Accepted
- **Date:** 2026-12-30
- **Issue:** #47 (part of #33)
- **Related:** [ADR 0002](0002-gtfs-transit-ingestion.md) (transit predictors);
  [ADR 0018](0018-transit-gtfs-bigquery-tables.md) (raw GTFS tables);
  [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md) (feature SQL, data diff);
  [ADR 0022](0022-in-city-block-group-label-in-sql.md) (city block groups); #68, #69

## Context

The transit predictors were built in Python (`data_wrangling/transit/`, gtfs-kit and
geopandas). ADR 0021 asks each port to copy today's values first, quirks included, and to
show it with a data diff before the model reads the SQL output.

## Decision

**Feature family `transit` builds the transit predictors, and `FEATURE_SOURCES["transit"]`
reads `crime_features.bg_transit`.** The Python stays frozen until #51.

- **Steps** (`src/features/transit/`): service date per feed; service per scheduled stop;
  stops merged into their parent station; stops merged across feeds; stops near a risky
  facility; block groups. Each writes `stg_transit_<step>`; the last writes `bg_transit`,
  one row per block group whose centroid is in the city.
- **Tolerances:** counts match exactly; shares and mode diversity within 1e-9; stop density
  within 0.5%; nearest stop within 2 m plus 0.5%. Density and distance need room because
  BigQuery measures area and centroids on a sphere and Python used EPSG:5070. A city with
  more than 0.5% of its block groups outside tolerance is reviewed before the port is accepted.
- **Ties:** when stops merged across feeds have equal trips, the merged stop sits at the one
  with the lowest `feed_id`, then `stop_id`. Python's choice was arbitrary.
- **Store points** are read through the `{poi_dataset}` placeholder. It points to
  `work_eprashar` until #68 moves them to `crime_points_of_interest`.
- **Caches:** `pull_source` caches SQL-built sources in `data/interim/sources/features/`.
  The Python and SQL outputs share a name, so with one path the switch would have kept
  serving the Python file.

Kept as they were in Python, so that a difference means a porting error:

- **Service date:** the full-service weekday nearest 2025-06-04. Only two of the
  32 feeds (both Baltimore) use that exact date. The others range from 2023-07-04
  (Jacksonville) to 2026-06-08 (Dallas, Houston). Public holidays aren't excluded:
  Jacksonville's date is Independence Day and San Francisco's Muni date is Labor Day.
- **ATMs** are not counted as risky facilities. The Python lists them, but no ATM points were
  ever cached (#69).
- **`n_routes`** of a stop merged into its parent station counts route types, not routes. No
  predictor uses it.

## Evidence

Measured on all 20 cities, 20,439 block groups, with `scripts/diff_transit.py`:

| Check | Result |
|---|---|
| Stops identical in every column | 125,230 of 125,232; the other 2 are ties |
| Block groups outside tolerance | 4 of 20,439, in 2 cities |
| Largest share of one city's block groups | 0.15% (Philadelphia); New York 0.03% |
| Nearest stop, absolute difference | median 0.0002 m, 99th percentile 0.008 m, largest 13.3 m |

- **Philadelphia, 2 block groups** (421010361002, 421019803002): one stop lies exactly on
  their shared border, and the two engines put it on different sides.
- **New York, 2 block groups** (360610291005, 360610285001): one merged stop is a tie at 114
  trips, so it moves across the border between them.

**Model effect:** `wprop` falls slightly in all 3 seeds, by about as much as random edits of
the same kind; `wtotal` goes both ways. Paired LOCO with `selected_v1+agency` and
`TUNED_GBM_PARAMS`, 3 seeds, new minus old. Three of the 4 block groups are in the `wprop`
pool and one is in the `wtotal` pool: 421019803002 has no residents, and New York isn't a
`wtotal` city.

| Target | `r2_city` change, per seed | `r2_pooled` change, per seed | Cities where `recall@10` is not worse |
|---|---|---|---|
| `wprop` (20 cities) | −0.0014, −0.0005, −0.0003 | −0.0052, −0.0020, −0.0019 | 65%, 75%, 65% |
| `wtotal` (10 cities) | +0.0000, −0.0009, +0.0014 | −0.0002, −0.0004, +0.0005 | 60%, 70%, 70% |

Every `r2_city` change is under ADR 0010's 0.005. The −0.0052 in `r2_pooled` looked large for
three rows, so it was checked on `wprop`:

- refitting on the old values gives exactly the same scores;
- making the same kind of change to other, randomly chosen block groups (8 draws, 3 seeds)
  moves `r2_pooled` by −0.0047 to +0.0009 and `r2_city` by −0.0020 to +0.0004;
- changing only the 3 rows, without the tiny shift they cause in Philadelphia's centring
  mean, moves `r2_pooled` by −0.0010 to +0.0027.

The −0.0052 is just outside that random range, and most random edits also lower `wprop`. Our
reading is that the model is sensitive to any small edit of its inputs, not that the SQL
values are worse. A difference of about 0.005 in `r2_pooled` shouldn't be read as an
improvement or a loss. The runs used the crime counts from before #49.

**Not measured:** the effect of the service-date rule, of holidays, and of leaving out ATMs.

## Consequences

- Transit no longer needs gtfs-kit or a 44-minute pull; the family runs in about a minute.
- An `ST_WITHIN` or `ST_DWITHIN` join that also has an equality on `city` loses BigQuery's
  spatial index (step 06: over 4 minutes against 19 seconds). Join on the geography alone
  and filter on city afterwards. The filter is still needed: San Francisco and Oakland both
  list BART's stops.
- `bg_transit` covers the 20 model cities only. National coverage is ADR 0011.
