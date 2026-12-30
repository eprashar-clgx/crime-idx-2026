# BigQuery table log

Every BigQuery table this project creates, plus the ones it reads or is about to read from
Jonathan's NeighborhoodScout work. All are in project `clgx-gis-app-dev-06e3`. Decision:
[ADR 0026](decisions/0026-bigquery-table-log.md).

**Updating it** (part of every PR that creates, renames, moves or drops a table):

1. Run the script for your tables:
   `poetry run python scripts/bigquery_table_log.py --only <dataset.table prefix> ...`.
   It adds a `TODO` row for each new table and fills in rows, columns and last updated.
2. Replace each `TODO` with the source script, stage, author and description.
3. Run it again until it reports no problems. After a rebase conflict here, keep both sides'
   rows and rerun it.

If you add a dataset, add it to `OWNED_DATASETS` in the script.

| Stage | Meaning |
|---|---|
| onboarding | Raw data loaded as published |
| reference | Config, lookup and crosswalk tables |
| cleaning | Filtered, de-duplicated or standardised (`stg_*`) |
| feature engineering | Features per block group (`bg_*`) or other area |
| model-ready | Final target and joined model table |
| validation | Old Python output kept for comparison (`legacy_*`); don't build on it |

- **Author:** Eshan (this repo) or Jonathan (NeighborhoodScout repo).
- **Stage** describes what a table holds. Most of Jonathan's tables here are finished outputs
  loaded from his `.sav` or `.csv` files, so the source script is a loader, not the logic that
  built them.
- **Last updated** is BigQuery's last-modified date (UTC).

## Tables

| Dataset | Table | Rows | Columns | Source script | Stage | Author | Description | Last updated |
|---|---|---:|---:|---|---|---|---|---|
| `crime_boundaries` | `cb_bg_2025` | 242,298 | 12 | src/ingestion/boundaries/load.py | onboarding | Eshan | Census cartographic block-group polygons, 2025, national | 2026-12-08 |
| `crime_boundaries` | `cb_place_2024` | 32,612 | 13 | src/ingestion/boundaries/load.py | onboarding | Eshan | Census cartographic place polygons, 2024, national | 2026-12-08 |
| `crime_features` | `bg_crime_counts` | 22,772 | 17 | src/features/crime/02_counts.sql | feature engineering | Eshan | Incident counts by category for every block group in each model city, plus outside block groups with at least one incident | 2026-12-30 |
| `crime_features` | `bg_roadway` | 20,439 | 9 | src/features/roadway/06_bg_roadway.sql | feature engineering | Eshan | Roadway predictors per in-city block group (TIGER/Line 2024, HPMS 2024) | 2026-12-30 |
| `crime_features` | `bg_transit` | 20,439 | 12 | src/features/transit/06_bg.sql | feature engineering | Eshan | Transit predictors for each block group in the model cities | 2026-12-30 |
| `crime_features` | `legacy_city` | 224,480 | 3 | scripts/diff_city_bgs.py | validation | Eshan | Python in-city labels, kept to compare with stg_city_bgs | 2026-12-23 |
| `crime_features` | `legacy_crime_counts` | 22,772 | 16 | scripts/diff_crime_counts.py | validation | Eshan | Python crime counts, kept to compare with bg_crime_counts | 2026-12-30 |
| `crime_features` | `legacy_roadway` | 20,439 | 9 | scripts/diff_roadway.py | validation | Eshan | Python roadway predictors, kept to compare with bg_roadway | 2026-12-30 |
| `crime_features` | `legacy_transit` | 20,439 | 12 | scripts/diff_transit.py | validation | Eshan | Python transit predictors, kept to compare with bg_transit | 2026-12-30 |
| `crime_features` | `stg_city_bgs` | 224,480 | 3 | src/features/city/01_bgs.sql | cleaning | Eshan | Every block group in each model city's state, flagged in or out of the city | 2026-12-23 |
| `crime_features` | `stg_crime_incidents` | 2,240,389 | 8 | src/features/crime/01_incidents.sql | cleaning | Eshan | Cleaned incidents for all model cities, with block group and crime category | 2026-12-30 |
| `crime_features` | `stg_crime_step_counts` | 20 | 10 | src/features/crime/01_incidents.sql | validation | Eshan | Rows left after each cleaning step, per city, to compare with the Python | 2026-12-30 |
| `crime_features` | `stg_roadway_city_counties` | 37 | 3 | src/features/roadway/03_city_counties.sql | cleaning | Eshan | Counties holding each model city's block groups; limits which roads and junctions each city reads | 2026-12-30 |
| `crime_features` | `stg_roadway_junctions` | 1,302,650 | 5 | src/features/roadway/05_junctions.sql | cleaning | Eshan | TIGER/Line 2024 street junctions (degree >= 3), degree counted within each county file. One row per node per county | 2026-12-30 |
| `crime_features` | `stg_roadway_street_nodes` | 2,261,464 | 4 | src/features/roadway/04_street_nodes.sql | cleaning | Eshan | TIGER/Line 2024 street nodes with their degree over all loaded counties. One row per node | 2026-12-30 |
| `crime_features` | `stg_roadway_tiger_edges` | 3,186,892 | 7 | src/features/roadway/02_tiger_edges.sql | cleaning | Eshan | TIGER/Line 2024 EDGES, road/path edges (MTFCC S1xxx) only. One row per edge per county file | 2026-12-30 |
| `crime_features` | `stg_roadway_tiger_roads` | 33,030 | 6 | src/features/roadway/01_tiger_roads.sql | cleaning | Eshan | TIGER/Line 2024 ROADS, MTFCC S1100/S1200/S1630 only. One row per road per county file | 2026-12-30 |
| `crime_features` | `stg_transit_feed_stops` | 126,297 | 11 | src/features/transit/03_feed_stops.sql | cleaning | Eshan | Stops merged into their parent station, within each feed | 2026-12-30 |
| `crime_features` | `stg_transit_risky` | 125,232 | 5 | src/features/transit/05_risky.sql | cleaning | Eshan | Whether each stop is within 150 m of a convenience or liquor store | 2026-12-30 |
| `crime_features` | `stg_transit_service_date` | 32 | 4 | src/features/transit/01_service_date.sql | cleaning | Eshan | The weekday used to represent each feed, near 2025-06-04 | 2026-12-30 |
| `crime_features` | `stg_transit_stop_service` | 127,706 | 9 | src/features/transit/02_stop_service.sql | cleaning | Eshan | Trips, routes and first and last departure per scheduled stop on that weekday | 2026-12-30 |
| `crime_features` | `stg_transit_stops` | 125,232 | 12 | src/features/transit/04_stops.sql | cleaning | Eshan | Physical stops, after merging stops listed by more than one feed | 2026-12-30 |
| `crime_incidents` | `atlanta_2025_20261208` | 64,866 | 31 | src/ingestion/city_crime/load.py | onboarding | Eshan | Atlanta crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `baltimore_2023_20261208` | 273,646 | 26 | src/ingestion/city_crime/load.py | onboarding | Eshan | Baltimore crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `chicago_2025_20261208` | 237,207 | 24 | src/ingestion/city_crime/load.py | onboarding | Eshan | Chicago crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `city_code_map` | 336 | 3 | src/ingestion/city_crime/load.py | reference | Eshan | Raw offence code to crime category, per city | 2026-12-30 |
| `crime_incidents` | `city_config` | 20 | 19 | src/ingestion/city_crime/load.py | reference | Eshan | One row per city: the cleaning settings (date column, year window, coordinates, dedup keys) | 2026-12-30 |
| `crime_incidents` | `city_drop_points` | 1 | 3 | src/ingestion/city_crime/load.py | reference | Eshan | Geocoder placeholder points to discard, per city | 2026-12-30 |
| `crime_incidents` | `city_refine_patterns` | 3 | 3 | src/ingestion/city_crime/load.py | reference | Eshan | Text patterns that narrow a raw offence code to a crime category, per city | 2026-12-30 |
| `crime_incidents` | `columbus_2024_20261208` | 281,600 | 26 | src/ingestion/city_crime/load.py | onboarding | Eshan | Columbus crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `dallas_2025_20261208` | 128,495 | 88 | src/ingestion/city_crime/load.py | onboarding | Eshan | Dallas crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `dc_2025_20261208` | 24,153 | 27 | src/ingestion/city_crime/load.py | onboarding | Eshan | Washington DC crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `denver_2022_20261208` | 380,918 | 25 | src/ingestion/city_crime/load.py | onboarding | Eshan | Denver crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `detroit_2023_20261208` | 818,353 | 32 | src/ingestion/city_crime/load.py | onboarding | Eshan | Detroit crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `houston_2025_20261208` | 240,696 | 18 | src/ingestion/city_crime/load.py | onboarding | Eshan | Houston crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `jacksonville_2023_20261208` | 408,516 | 15 | src/ingestion/city_crime/load.py | onboarding | Eshan | Jacksonville crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `kansas_city_2025_20261208` | 105,503 | 26 | src/ingestion/city_crime/load.py | onboarding | Eshan | Kansas City crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `las_vegas_2025_20261208` | 232,517 | 26 | src/ingestion/city_crime/load.py | onboarding | Eshan | Las Vegas crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `milwaukee_2024_20261208` | 108,423 | 12 | src/ingestion/city_crime/load.py | onboarding | Eshan | Milwaukee crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `new_york_2025_20261208` | 567,668 | 37 | src/ingestion/city_crime/load.py | onboarding | Eshan | New York crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `oakland_2025_20261208` | 50,198 | 11 | src/ingestion/city_crime/load.py | onboarding | Eshan | Oakland crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `philadelphia_2025_20261208` | 152,563 | 21 | src/ingestion/city_crime/load.py | onboarding | Eshan | Philadelphia crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `pittsburgh_2025_20261208` | 109,717 | 22 | src/ingestion/city_crime/load.py | onboarding | Eshan | Pittsburgh crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `prince_georges_county_202307_20260408` | 69,984 | 11 | none (no loader in this repo) | onboarding | to confirm | Prince George's County crime incidents; not used by this repo | 2026-04-08 |
| `crime_incidents` | `sacramento_2025_20261208` | 58,484 | 29 | src/ingestion/city_crime/load.py | onboarding | Eshan | Sacramento crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `san_francisco_2025_20261208` | 95,959 | 31 | src/ingestion/city_crime/load.py | onboarding | Eshan | San Francisco crime incidents, as published | 2026-12-08 |
| `crime_incidents` | `seattle_2008_20260408` | 1,526,208 | 19 | none (no loader in this repo) | onboarding | to confirm | Seattle crime incidents, earlier copy; not used by this repo | 2026-04-08 |
| `crime_incidents` | `seattle_2025_20261208` | 77,978 | 22 | src/ingestion/city_crime/load.py | onboarding | Eshan | Seattle crime incidents, as published | 2026-12-08 |
| `fbi_crime` | `bg_agency_2025` | 289,380 | 11 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_bg_agency.sql | reference | Jonathan | Block group to its police agency, 2025 | 2026-12-15 |
| `fbi_crime` | `ucr_crosswalk_2024` | 23,100 | 11 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_onboarding.ipynb | reference | Jonathan | FBI agency to municipality crosswalk, 2024 | 2026-12-07 |
| `fbi_crime` | `ucr_history_2024` | 69,203 | 14 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_onboarding.ipynb | cleaning | Jonathan | FBI agency crime counts by year, through 2024 | 2026-12-01 |
| `fbi_crime` | `ucr_us_2024` | 1 | 21 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_onboarding.ipynb | cleaning | Jonathan | FBI national crime totals, 2024 | 2026-12-10 |
| `fbi_crime` | `ucr_us_2025` | 1 | 21 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_us.sql | cleaning | Jonathan | FBI national crime totals and rates, 2025; not used yet (#75) | 2026-12-15 |
| `neighborhood_scout` | `block_group_data_2024` | 300,363 | 45 | NeighborhoodScout repo: ucr_onboarding.ipynb or acs_onboarding.ipynb | onboarding | Jonathan | NeighborhoodScout 2024 release per block group: population and crime rates | 2026-12-15 |
| `roadway` | `hpms_2024` | 286,735 | 16 | src/ingestion/roadway/load.py | onboarding | Eshan | FHWA HPMS 2024 road sections (functional classes 1-4 and ramps), 37 counties | 2026-12-08 |
| `roadway` | `tiger_edges_2024` | 4,029,596 | 33 | src/ingestion/roadway/load.py | onboarding | Eshan | TIGER/Line 2024 edges, 65 counties, every attribute | 2026-12-08 |
| `roadway` | `tiger_edges_2024_analysis` | 3,186,892 | 7 | src/features/roadway/02_tiger_edges.sql | cleaning | Eshan | TIGER/Line 2024 edges, road and path edges only | 2026-12-08 |
| `roadway` | `tiger_roads_2024` | 796,638 | 7 | src/ingestion/roadway/load.py | onboarding | Eshan | TIGER/Line 2024 roads, 37 counties, every attribute | 2026-12-08 |
| `roadway` | `tiger_roads_2024_analysis` | 33,030 | 6 | src/features/roadway/01_tiger_roads.sql | cleaning | Eshan | TIGER/Line 2024 roads, highways and ramps only | 2026-12-08 |
| `transit` | `gtfs_calendar` | 507 | 14 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS weekly service calendars, as published | 2026-12-08 |
| `transit` | `gtfs_calendar_dates` | 4,416 | 7 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS service exceptions by date, as published | 2026-12-08 |
| `transit` | `gtfs_files` | 193 | 7 | src/ingestion/transit/load.py | reference | Eshan | One row per GTFS file loaded: its feed and source zip | 2026-12-08 |
| `transit` | `gtfs_frequencies` | 0 | 9 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS headway-based trips, as published (empty in the current feeds) | 2026-12-08 |
| `transit` | `gtfs_routes` | 3,372 | 17 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS routes, as published | 2026-12-08 |
| `transit` | `gtfs_stop_times` | 33,620,895 | 17 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS stop times, as published | 2026-12-08 |
| `transit` | `gtfs_stops` | 132,239 | 22 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS stops, as published | 2026-12-08 |
| `transit` | `gtfs_trips` | 779,376 | 24 | src/ingestion/transit/load.py | onboarding | Eshan | GTFS trips, as published | 2026-12-08 |
| `us_census_acs` | `bg_acs_5yr_2019_2023` | 242,335 | 695 | NeighborhoodScout repo: acs_update/acs_sql_refactor/acs_onboarding.ipynb | feature engineering | Jonathan | ACS 2019-2023 measures per block group | 2026-12-09 |
| `us_census_acs` | `bg_acs_5yr_2020_2024` | 242,296 | 695 | NeighborhoodScout repo: acs_update/acs_sql_refactor/acs_neighborhood_bg.sql | feature engineering | Jonathan | ACS 2020-2024 measures per block group; not used yet (#75) | 2026-12-15 |
| `us_census_acs` | `muni_acs_5yr_2019_2023` | 69,948 | 635 | NeighborhoodScout repo: acs_update/acs_sql_refactor/acs_onboarding.ipynb | feature engineering | Jonathan | ACS 2019-2023 measures per municipality | 2026-12-09 |
| `us_census_decennial` | `bg_city_centers_dist` | 239,780 | 2 | NeighborhoodScout repo: acs_update/acs_sql_refactor/acs_onboarding.ipynb | feature engineering | Jonathan | Distance from each block group to city centers | 2026-12-10 |
| `us_census_decennial` | `county_ct_msa_2020` | 3,224 | 16 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_onboarding.ipynb | reference | Jonathan | County to state, Census Division and metro area | 2026-12-07 |
| `us_census_decennial` | `vi_sf_2010` | 597 | 197 | NeighborhoodScout repo: crime_update/ucr_sql_refactor/ucr_onboarding.ipynb | onboarding | Jonathan | US Virgin Islands 2010 Census counts per block group; needed only for national scoring | 2026-12-07 |
| `us_census_lodes` | `block_jobs_2022` | 2,288,249 | 56 | NeighborhoodScout repo: lodes_update/lodes_sql_refactor/lodes_onboarding.ipynb | cleaning | Jonathan | LODES 2022 jobs per Census block; denominator only, never a predictor | 2026-12-11 |
| `us_census_lodes` | `block_jobs_2023` | 2,318,714 | 56 | NeighborhoodScout repo: lodes_update/lodes_sql_refactor/lodes_block_jobs.sql | cleaning | Jonathan | LODES 2023 jobs per Census block; denominator only, never a predictor; not used yet (#75) | 2026-12-11 |
| `us_census_pop_estimates` | `bg_popest_2024` | 242,335 | 5 | NeighborhoodScout repo: population_update/pop_est_sql_refactor/pop_est_onboarding.ipynb | feature engineering | Jonathan | Population per block group, 2019, 2020 and 2024 | 2026-12-10 |
| `us_census_pop_estimates` | `bg_popest_2025` | 242,335 | 4 | NeighborhoodScout repo: population_update/pop_est_sql_refactor/pop_block_bg_ct.sql | feature engineering | Jonathan | Population per block group, 2020 and 2025; not used yet (#75) | 2026-12-11 |
| `us_census_pop_estimates` | `block_place_2024` | 8,174,955 | 12 | NeighborhoodScout repo: population_update/pop_est_sql_refactor/pop_est_onboarding.ipynb | reference | Jonathan | 2020 Census block to its 2024 place, county subdivision and county | 2026-12-10 |
| `us_census_pop_estimates` | `pop_rings_2024` | 239,392 | 33 | NeighborhoodScout repo: population_update/pop_est_sql_refactor/pop_est_onboarding.ipynb | feature engineering | Jonathan | Population and its 5-year change within 1/2 to 50 miles of each block group, 2024; the 1/2 to 3 mile changes have the wrong sign (#74) | 2026-12-10 |
| `us_census_pop_estimates` | `pop_rings_2025` | 239,780 | 32 | NeighborhoodScout repo: population_update/pop_est_sql_refactor/pop_rings.sql | feature engineering | Jonathan | Population and its 5-year change within 1/2 to 50 miles of each block group, 2025; not used yet (#74) | 2026-12-11 |
| `work_eprashar` | `bg_clip_foreclosures` | 241,272 | 8 | src/regression_modelling/data_wrangling/sql/build/foreclosures.sql | feature engineering | Eshan | Foreclosures per block group | 2026-09-26 |
| `work_eprashar` | `bg_clip_liens` | 241,272 | 7 | src/regression_modelling/data_wrangling/sql/build/liens.sql | feature engineering | Eshan | Liens per block group | 2026-09-26 |
| `work_eprashar` | `bg_clip_transactions` | 241,272 | 7 | src/regression_modelling/data_wrangling/sql/build/transactions.sql | feature engineering | Eshan | Property transactions per block group | 2026-09-26 |
| `work_eprashar` | `bg_convenience_stores` | 241,272 | 6 | src/regression_modelling/data_wrangling/sql/build/stores.sql | feature engineering | Eshan | Convenience stores per block group | 2026-09-26 |
| `work_eprashar` | `bg_gas_stations` | 241,272 | 6 | src/regression_modelling/data_wrangling/sql/build/stores.sql | feature engineering | Eshan | Gas stations per block group | 2026-09-26 |
| `work_eprashar` | `bg_imagery` | 241,362 | 7 | src/regression_modelling/data_wrangling/sql/build/imagery.sql | feature engineering | Eshan | Roof and parcel condition from aerial imagery per block group | 2026-08-27 |
| `work_eprashar` | `bg_liquor_stores` | 241,272 | 6 | src/regression_modelling/data_wrangling/sql/build/stores.sql | feature engineering | Eshan | Liquor stores per block group | 2026-09-26 |
| `work_eprashar` | `bg_pawn_shops` | 241,272 | 6 | src/regression_modelling/data_wrangling/sql/build/stores.sql | feature engineering | Eshan | Pawn shops per block group | 2026-10-01 |
| `work_eprashar` | `bg_vacancy` | 241,456 | 7 | src/regression_modelling/data_wrangling/sql/build/vacancy.sql | feature engineering | Eshan | Vacant parcels per block group | 2026-09-26 |
| `work_eprashar` | `convenience_stores_points` | 213,958 | 5 | src/regression_modelling/data_wrangling/sql/build/store_points.sql | cleaning | Eshan | Convenience stores as points, one row per property | 2026-09-26 |
| `work_eprashar` | `gas_stations_points` | 121,970 | 5 | src/regression_modelling/data_wrangling/sql/build/store_points.sql | cleaning | Eshan | Gas stations as points, one row per property | 2026-09-26 |
| `work_eprashar` | `liquor_stores_points` | 40,655 | 5 | src/regression_modelling/data_wrangling/sql/build/store_points.sql | cleaning | Eshan | Liquor stores as points, one row per property | 2026-09-26 |
