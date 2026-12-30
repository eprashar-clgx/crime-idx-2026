# End-to-end pipeline: sources to outputs

The pipeline the SDAP team takes over, from each external source to the downstream tables,
with what is built, in progress and not started. Effort and cost are in #13
(`docs/production/estimate.md`, in progress); this doc doesn't repeat them. Where the code
lives is in [`architecture.md`](architecture.md); every BigQuery table is in
[`bigquery_table_log.md`](bigquery_table_log.md).

**Updating it** (part of every PR, [ADR 0030](decisions/0030-pipeline-status-and-slim-architecture.md)):

1. Recolour the boxes your issue changes, and update the tables below if a source, a
   language or a gap changed.
2. Run `python3 scripts/pipeline_status.py --closing <your issue>`. It compares every box with
   GitHub.
3. Fix whatever it reports, including boxes for other issues. An issue can't turn its own box
   yellow on `main` while it is still on a branch, so the next PR to merge does it.

The boxes and arrows change only by decision (`docs/decisions/`).

- **Scope.** The diagram shows the inputs to the `selected_v1` predictor set and to the
  prediction target. Sources we ingest but don't use in `selected_v1` are listed under
  [Other sources](#other-sources).
- **`selected_v1` is not final.** `in_household_pct` is under compliance review (#23), and
  whether the lagged agency anchor is a predictor or a post-model levelling step is open
  (#24).

## Stages

| # | Stage | What happens | Code |
|---|---|---|---|
| 1 | **Source** | A publisher releases the data, on its own cadence. | — |
| 2 | **Ingestion** | Download → GCS (raw files as published) → BigQuery raw tables. No feature logic. | `src/ingestion/<source>/` (ADR 0014) |
| 3 | **Feature engineering** | Raw tables → the BG crime target and the national BG predictor table → the model-ready table. | `src/features/<family>/` (ADR 0021). Until each port lands: `crime_blockgroup_mapping`, `regression_modelling/data_wrangling`, `feature_engineering` |
| 4 | **Model training** | LOCO evaluation on the target pool, then the **final fit** on every eligible BG. | `regression_modelling/models` |
| 5 | **Prediction** | Score every BG nationally (~242k) with the final fit. | — (gap) |
| 6 | **Outputs** | Stored predictions and the **model artifact**, then the downstream tables. | — (gap) |

## Pipeline and status

| Colour | Status in the box | Meaning |
|---|---|---|
| Green | done | Built in its final form and merged |
| Yellow | in progress | An issue is being worked on |
| Yellow | partly built | Something exists, but not in its final form |
| Red | not started | Nothing exists in its final form. In stage 3, today's Python still does the job |
| Grey | — | Outside source; nothing for us to build |

"Final form" is BigQuery SQL for features and Python for downloads, training and scoring
(ADR 0015). The number in a box is its issue.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 340}}}%%
flowchart LR
    classDef done fill:#c8e6c9,stroke:#2e7d32,color:#000
    classDef doing fill:#fff59d,stroke:#f9a825,color:#000
    classDef todo fill:#ffcdd2,stroke:#c62828,color:#000
    classDef source fill:#eceff1,stroke:#78909c,color:#000
    classDef stage fill:none,stroke:#90a4ae

    subgraph SRC["1. Sources"]
        S1["City police portals"]:::source
        S2["Census cartographic polygons"]:::source
        S3["Agency GTFS feeds<br/>via Mobility Database"]:::source
        S4["TIGER/Line and<br/>FHWA HPMS roads"]:::source
        S5["ACS, Census geography,<br/>population rings, city centers"]:::source
        S6["NeighborhoodScout population,<br/>LODES jobs"]:::source
        S7["FBI UCR"]:::source
        S8["IDAP property and stores"]:::source
        S9["Vexcel aerial imagery"]:::source
    end

    subgraph ING["2. Ingestion: GCS to BigQuery raw tables"]
        DL["Python: download scripts,<br/>publisher to GCS (#32)<br/>partly built"]:::doing
        I1["crime_incidents:<br/>raw and city config tables (#26)<br/>done"]:::done
        I2["crime_boundaries (#45)<br/>done"]:::done
        I3["transit.gtfs_* (#27)<br/>done"]:::done
        I4["roadway raw tables (#28)<br/>done"]:::done
        I5["us_census_acs, us_census_decennial,<br/>us_census_pop_estimates:<br/>loaded; code to move here (#61)<br/>partly built"]:::doing
        I6["neighborhood_scout, us_census_lodes:<br/>loaded; code to move here (#61)<br/>partly built"]:::doing
        I7["fbi_crime 2024 tables:<br/>loaded, not checked (#22, #55)<br/>partly built"]:::doing
        I8["National crime rates<br/>config table (#50)<br/>not started"]:::todo
    end

    subgraph FEAT["3. Feature engineering: SQL to crime_features"]
        F1["In-city block groups:<br/>stg_city_bgs (#54)<br/>done"]:::done
        F2["Crime cleaning and BG counts:<br/>stg_crime_incidents,<br/>bg_crime_counts (#49)<br/>done"]:::done
        F3["Crime rates, weighted scores,<br/>BG crime target (#50)<br/>not started"]:::todo
        F4["Transit (#47)<br/>done"]:::done
        F5["Roadway (#48)<br/>done"]:::done
        F6["Demographics (#60)<br/>in progress"]:::doing
        F7["Store points: in work_eprashar,<br/>to be moved (#68)<br/>partly built"]:::doing
        F8["Property, store counts, imagery:<br/>SQL in work_eprashar,<br/>to be moved (#33)<br/>partly built"]:::doing
        F9["Neighbour averages and<br/>store densities (#33)<br/>not started"]:::todo
        F10["Lagged agency anchor (#33):<br/>predictor or levelling, see #24<br/>not started"]:::todo
        F11["National BG predictor table<br/>with model-form transforms (#33)<br/>not started"]:::todo
        F12["Model-ready table:<br/>target pool BGs (#33)<br/>not started"]:::todo
    end

    subgraph FIT["4. Training"]
        T1["Python: LOCO evaluation<br/>done"]:::done
        T2["Python: final fit<br/>no issue yet<br/>not started"]:::todo
    end

    subgraph OUT["5-6. Prediction and outputs"]
        O1["Model artifact: model<br/>and fitted values<br/>no issue yet<br/>not started"]:::todo
        O2["Python: national scoring<br/>no issue yet<br/>not started"]:::todo
        O3["Stored BG predictions<br/>no issue yet<br/>not started"]:::todo
        O4["Downstream tables:<br/>national index<br/>no issue yet<br/>not started"]:::todo
    end

    S1 & S2 & S3 & S4 --> DL
    DL --> I1 & I2 & I3 & I4
    S5 --> I5
    S6 --> I6
    S7 --> I7
    I1 --> F1 & F2
    I2 --> F1 & F2 & F4 & F5
    I2 --> F9
    F1 --> F2 & F4 & F5
    F2 --> F3
    I6 --> F3
    I8 --> F3
    I3 --> F4
    F7 --> F4
    I4 --> F5
    I5 --> F6
    S8 --> F7 & F8
    S9 --> F8
    F6 & F8 --> F9
    F4 & F5 & F6 & F8 & F9 --> F11
    I7 --> F10
    F3 & F10 & F11 --> F12
    F12 --> T1 --> T2 --> O1 --> O2 --> O3 --> O4
    F11 --> O2

    class SRC,ING,FEAT,FIT,OUT stage
```

- **LODES jobs** are a denominator and filter for the target only, never a predictor (domain
  rule).
- **The lagged agency anchor** feeds only a `+agency` model; `selected_v1` alone doesn't read
  it (#24).
- **Stages 4–6** are drawn as they must exist. How they run is still open (see
  [Open choices](#open-choices-for-stages-46)).

### How it runs today

- **Downloads** are by hand, except the roadway script (`ingestion.roadway.download`).
- **Features** not yet ported are built in Python on the VM. The property, store and imagery
  SQL is run by hand into `work_eprashar`, then pulled. Results are Parquet files under
  `data/interim` and `data/processed`, not in shared storage.
- **Training** runs in notebooks `02` and `05`. The experiment log keeps held-out predictions
  only; no fitted model is saved, and nothing is scored nationally.

## Source table

**Owner:** *external* = a public publisher; *Location Inc* = a derived product delivered
as `.sav` files on GCS; *in-ecosystem* = already in a CoreLogic BigQuery project.
**Refresh effort** is qualitative only (L/M/H); the numbers are in #13.

GCS paths are under `gs://geospatial-projects/location_inc/` (written `…/` below); raw
copies of local files are under `…/crime/2025/data/raw/<source>/`. BigQuery datasets are
in `clgx-gis-app-dev-06e3` unless a project is named. Refresh code marked *NS repo* is
Jonathan's, in `corelogic-private/spatial_us-gis-neighborhood_scout`. The table shows what
the model uses today; newer years are listed [below it](#newer-tables-not-used-yet).

| Source | Owner | Update frequency (publisher) | Our snapshot | GCS path | BigQuery table(s) | Loader issue | Refresh effort |
|---|---|---|---|---|---|---|---|
| City crime incidents | external (city police departments) | per portal, mostly daily; see [City portals](#city-portals) | download dates not recorded; GCS copy loaded 2026-12-08 (`SNAPSHOT`); model year 2025 (`TARGET_YEAR`) | `…/crime/2025/data/raw/city_crime/` | `crime_incidents.<city>_<year>_<snapshot>`; `city_config`, `city_code_map`, `city_refine_patterns`, `city_drop_points` | #26 (done, ADR 0019) | M: one download per portal; schemas drift |
| FBI UCR agency crime (lagged agency anchor) | Location Inc, from FBI UCR | FBI: annual "Reported Crimes in the Nation", August of Y+1 (2025 data on 2026-08-14) [^fbi]; Location Inc cycle to confirm | `UCR_YEAR = 2024` files | `…/crime/{year}/ucr_crosswalk.sav`, `ucr_us.sav`, `ucr_history.sav` | `fbi_crime.ucr_crosswalk_2024`, `ucr_us_2024`, `ucr_history_2024` (loaded by Jonathan, not yet compared with the `.sav` files) | #22, #55 (open, P2) | M: agency crosswalk; agencies that don't report. NS repo `crime_update/ucr_sql_refactor` |
| ACS 5-year demographics | Location Inc, from Census ACS | annual, December; the 2020–2024 release slipped to 2026-01-29 [^acs] | `acs/5/2023` vintage | `…/demographic/acs/5/{year}/bg_acs.sav` | `us_census_acs.bg_acs_5yr_2019_2023` | loaded by Jonathan; code moves in #61 | M: NS repo `acs_update/acs_sql_refactor` |
| Census geography (division, 2010→2020 BG crosswalk) | Location Inc, from Census | static until the 2030 Census | 2020 geography | `…/demographic/census/2020/county_ct_msa.sav`, `bg_bg_crosswalk.sav` | `us_census_decennial.county_ct_msa_2020`. The BG crosswalk is already applied in `bg_city_centers_dist`, so only today's Python needs it (until #60) | loaded by Jonathan; code moves in #61 | none until after 2030 |
| Population rings (`pop_est_5mile`, `pop_ch_1mile`) | Location Inc, from the Census Population Estimates Program (PEP) | PEP: annual; city and town estimates in May of Y+1 [^pep]; Location Inc cycle to confirm | `population_estimates/2024` | `…/demographic/population_estimates/{year}/pop_rings.sav` | `us_census_pop_estimates.pop_rings_2024`. **Its `pop_ch_1mile` has the wrong sign**; #74 moves to the corrected 2025 table | loaded by Jonathan; code moves in #61 | M: NS repo `population_update/pop_est_sql_refactor` |
| POI proximity (`city_centers_dist` only) | Location Inc; upstream undocumented | static until after the 2030 Census, or until a better source replaces it | vintage unknown; 2010 BGs, moved to 2020 BGs with the BG crosswalk | `…/demographic/census/2020/bg_city_centers_dist.sav` (2020 BGs); today's Python reads `…/demographic/proximity/bg_poi_walk_drive_counts.sav` (2010 BGs) | `us_census_decennial.bg_city_centers_dist` (2020 BGs) | loaded by Jonathan; code moves in #61 | M: upstream and units undocumented. Not needed until after 2030 |
| Population (target denominator) | Location Inc (NeighborhoodScout model file); its population is the PEP-based `bg_popest_2024`, rounded | as population rings; the NeighborhoodScout file's own cycle to confirm [^ns] | 2025 Q4 (`location_inc_ns4_2025q4_block_group_data.sav`) | none; local `data/raw/neighborhood_scout/` | `neighborhood_scout.block_group_data_2024`, or `us_census_pop_estimates.bg_popest_2024` (within 1 person in every model BG). US Virgin Islands: `us_census_decennial.vi_sf_2010`, since PEP doesn't cover them | loaded by Jonathan; #50 picks the table; code moves in #61 | M: NS repo `population_update/pop_est_sql_refactor` |
| LODES workplace jobs | external (Census LEHD), via Location Inc | to confirm: files appear yearly in Oct–Dec, ~22 months after the data year [^lodes]; some states later | WAC 2022 | none; local `data/raw/lodes/` | `us_census_lodes.block_jobs_2022` (block grain) | loaded by Jonathan; code moves in #61 | M: NS repo `lodes_update/lodes_sql_refactor`. Denominator and filter only, never a predictor |
| National `*_pt_u` rates | Location Inc, from FBI UCR | as FBI UCR above | 2024; hardcoded in `NATIONAL_PT_U_RATES` | `…/crime/{year}/ucr_us.sav` | `fbi_crime.ucr_us_2024` (`*_rate_u`; all 9 rates match the hardcoded ones) | #50 (open, P1) | L: part of the UCR refresh |
| BG and place boundaries | external (Census cartographic boundary files) | annual; to confirm: files appear in April of Y+1 [^cb] | BG `cb_2025`, place `cb_2024` | `…/crime/2025/data/raw/boundaries/` | `crime_boundaries.cb_bg_2025`, `cb_place_2024`. The IDAP SQL reads `boundary.census_blockgroup` (TIGER/Line, see [gap 10](#gaps)) | #45 (done, ADR 0020) | L |
| Property distress (vacancy, liens, foreclosures, transactions) | in-ecosystem (IDAP, `clgx-idap-bigquery-prd-a990`) | internal; to confirm | live views at build time; liens, foreclosures and transactions 2020–2024 | none | sources: `edr_pmd_property_pipeline.vw_address_connect`, `vw_parcel_to_address`; `edr_ent_property_fulfillment.vw_transaction_v1`; `edr_ent_property_transactions.vw_involuntary_liens_lien`. Built: `work_eprashar.bg_vacancy`, `bg_clip_liens`, `bg_clip_foreclosures`, `bg_clip_transactions` | none needed | L to rerun; needs prd access ([gap 6](#gaps)) |
| Store counts (convenience, gas, liquor) | in-ecosystem (IDAP firmographics) | internal; to confirm | live view at build time | none | source: `edr_ent_property_firmographics.vw_edr_firmographics_enterprise`. Built: `work_eprashar.bg_<store>`; points in `<store>_points`, moving to `crime_points_of_interest` (#68) | none needed | L |
| Imagery (`roof_condition_avg`, `hardscapes_pct_avg`) | in-ecosystem (Vexcel, `clgx-idap-iefd-app-prd-ec54`) | internal; to confirm | live view at build time | none | source: `edr_ent_property_aerial_features.vw_vexcel_all_join_classes_structures`. Built: `work_eprashar.bg_imagery` | none needed | L |
| Parcel → BG crosswalk (property, stores, imagery) | in-ecosystem | to confirm | to confirm | none | `boundary.NS_pcl_universe_xref` | none needed | L |
| GTFS transit feeds | external (transit agencies, via Mobility Database) | Mobility Database checks each feed daily; agencies publish when schedules change, with no fixed cadence [^mdb] | GCS copy 2026-10-02; each feed's date in `feed_snapshot` | `…/crime/2025/data/raw/transit/` | `transit.gtfs_*`, `transit.gtfs_files` | #27 (done, ADR 0018) | M: one feed per agency; national GTFS needs many more |
| TIGER/Line roads and edges | external (Census) | annual; vintage Y released Sep–Nov of Y (2026 on 2026-10-14) [^tiger] | 2024 vintage; GCS copy 2026-10-02 | `…/crime/2025/data/raw/roadway/tiger/` | `roadway.tiger_roads_2024`, `tiger_edges_2024` (the old `_analysis` tables go in #51) | #28 (done, ADR 0016) | L |
| HPMS road sections | external (FHWA) | annual: calendar year Y submitted and published in Y+1; month to confirm [^hpms] | 2024 | `…/crime/2025/data/raw/roadway/hpms/` | `roadway.hpms_2024` | #28 (done, ADR 0016) | L–M: a live service; a new pull can differ |

Download-from-source scripts for every external source: #32.

### Newer tables, not used yet

Jonathan has loaded a newer year of these sources. Moving to one changes a predictor or the
target, so each move is measured first. "Effect" compares the newer table with today's, for
the 20,439 model BGs.

| Source | Newer table | Changes | Effect | Issue |
|---|---|---|---|---|
| Population rings | `us_census_pop_estimates.pop_rings_2025` | predictors | `pop_est_5mile` keeps its ranking. `pop_ch_1mile` changes completely (Spearman −0.11), because 2025 fixes the wrong sign | #74 |
| ACS 2020–2024 | `us_census_acs.bg_acs_5yr_2020_2024` | predictors | Spearman 0.90 (`moved1yr_pct`) to 0.99 (`in_household_pct`) | #75 |
| National rates 2025 | `fbi_crime.ucr_us_2025` | target | median `wprop` rate +5.7%, `wtotal` +4.6%; the ranking within a city barely moves | #75 |
| Population 2025 | `us_census_pop_estimates.bg_popest_2025` | target | median change 0.5% | #75 |
| LODES 2023 | `us_census_lodes.block_jobs_2023` | target (denominator only) | median change 9.9% | #75 |

`fbi_crime.bg_agency_2025` (BG to police agency) may replace our own BG-to-agency link; #55
decides.

### City portals

Each portal's own metadata. "To confirm" means the publisher states no cadence.

| City | Update frequency | Citation |
|---|---|---|
| Houston | monthly (page says data current as of 2026-07-30) | [HPD monthly crime data](https://www.houstontx.gov/police/cs/monthly-crime-data-by-street-and-police-beat) |
| Chicago | daily (excludes the latest 7 days) | [Socrata metadata](https://data.cityofchicago.org/api/views/ijzp-q8t2.json) |
| Atlanta | to confirm | [ArcGIS item](https://www.arcgis.com/sharing/rest/content/items/d5dd2be2977d40acb340ef42f80671b8?f=json) |
| Sacramento | daily (2025 layer; one layer per year) | [ArcGIS item](https://www.arcgis.com/sharing/rest/content/items/1d8088a5cabc4e89862bb2565482980c?f=json) |
| San Francisco | daily | [Socrata metadata](https://data.sfgov.org/api/views/wg3w-h783.json) |
| Pittsburgh | monthly | [WPRDC metadata](https://data.wprdc.org/api/3/action/package_show?id=monthly-criminal-activity-dashboard) |
| Kansas City | weekly (one dataset per year) | [Socrata metadata](https://data.kcmo.org/api/views/dmnp-9ajg.json) |
| Columbus | nightly, 3-day delay | [Hub metadata](https://opendata.columbus.gov/api/v3/datasets?filter%5Bslug%5D=columbus%3A%3Apolice-incident-reports) |
| Jacksonville | daily (portal level) | [JSO Transparency Portal](https://transparency.jaxsheriff.org) |
| Detroit | daily | [Hub metadata](https://data.detroitmi.gov/api/v3/datasets?filter%5Bslug%5D=detroitmi%3A%3Arms-crime-incidents) |
| Philadelphia | daily | [OpenDataPhilly](https://opendataphilly.org/datasets/crime-incidents/) |
| Milwaukee | daily | [CKAN metadata](https://data.milwaukee.gov/api/3/action/package_show?id=wibr) |
| Baltimore | weekly | [Hub metadata](https://data.baltimorecity.gov/api/v3/datasets?filter%5Bslug%5D=baltimore%3A%3Anibrs-group-a-crime-data) |
| Washington DC | to confirm (one layer per year; the 2026 layer was modified 2026-12-08, so likely daily) | [Hub metadata](https://opendata.dc.gov/api/v3/datasets?filter%5Bslug%5D=DCGIS%3A%3Acrime-incidents-in-2025) |
| Oakland | to confirm (allow 90 days after month end) | [Socrata metadata](https://data.oaklandca.gov/api/views/ppgh-7dqv.json) |
| New York | annual (the Historic dataset) | [Socrata metadata](https://data.cityofnewyork.us/api/views/qgea-i56i.json) |
| Dallas | daily | [Socrata metadata](https://www.dallasopendata.com/api/views/qv6i-rri7.json) |
| Denver | Monday–Friday; the schema changes in Q4 2026 | [Hub metadata](https://opendata-geospatialdenver.hub.arcgis.com/api/v3/datasets?filter%5Bslug%5D=geospatialDenver%3A%3Acrime) |
| Las Vegas | to confirm | [ArcGIS item](https://www.arcgis.com/sharing/rest/content/items/c1ec788896ae46e0b896b72cb98e7ae8?f=json) |
| Seattle | daily | [Socrata metadata](https://data.seattle.gov/api/views/tazs-3rd5.json) |

[^fbi]: FBI, [2025 Reported Crimes in the Nation](https://web.archive.org/web/2026/https://www.fbi.gov/news/press-releases/fbi-releases-2025-reported-crimes-in-the-nation-statistics) (archived copy; fbi.gov blocks automated reads). The [UCR page](https://web.archive.org/web/2026/https://www.fbi.gov/how-we-can-help-you/more-fbi-services-and-information/ucr) adds that UCR data is released monthly on the Crime Data Explorer.
[^acs]: Census, [ACS release schedule](https://www.census.gov/programs-surveys/acs/news/data-releases/2024/release-schedule.html).
[^pep]: Census, [Population Estimates schedule](https://www.census.gov/programs-surveys/popest/about/schedule.html).
[^ns]: [NeighborhoodScout, About the data](https://www.neighborhoodscout.com/about-the-data/crime-rates) states no update cadence.
[^lodes]: Inferred from file dates in [LODES8](https://lehd.ces.census.gov/data/lodes/LODES8/); the [LEHD data page](https://lehd.ces.census.gov/data/) states no cadence.
[^cb]: Inferred from file dates under [www2.census.gov/geo/tiger](https://www2.census.gov/geo/tiger/); the [cartographic boundary page](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2026.html) states no date.
[^mdb]: [Mobility Database FAQ](https://mobilitydatabase.org/faq); [GTFS best practices](https://gtfs.org/schedule/best-practices/).
[^tiger]: Census, [TIGER/Line Shapefiles](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html) (per-year pages).
[^hpms]: FHWA, [`HPMS_FULL_CA_2025` item description](https://geo.dot.gov/server/rest/services/Hosted/HPMS_FULL_CA_2025/FeatureServer/info/iteminfo?f=json).

## Other sources

Ingested or registered, but not inputs to `selected_v1`:

- `liens` and `pawn_shops` (`FEATURE_SOURCES`): built from IDAP the same way as the
  other property and store tables.
- ACS-transit columns `transit_pct` and `veh0_pct` (the older deployable-transit option,
  ADR 0009), and the Census-division dummies; both arrive with the Location Inc ACS pull.
- `muni_acs.sav` and `block_place.sav`: used only by the agency-level comparison
  (`models/agency_comparison.py`, notebook `03`).
- Carrier evals (`carrier_eval`): a side-quest, not part of the pipeline.

## Language per step

ADR 0015: once a source is in BigQuery, all feature work on it is SQL. Python stays only
where BigQuery can't do the job.

| Step | Today | Target | Why Python stays (if it does) |
|---|---|---|---|
| Download from publisher | manual; `ingestion.roadway.download` for roadway | Python scripts (#32) | Publisher APIs, paging, file formats. |
| Parse raw files → BigQuery | Python loaders (`python -m ingestion.<source>`) | same | BigQuery can't read XLSX, `.sav`, zipped shapefiles or GTFS zips. |
| Reproject coordinates | Python at load (`ingestion.bigquery.to_bq_frame`) | same | `GEOGRAPHY` is WGS84 only, with no transform function (Sacramento, Columbus, Dallas). |
| Crime cleaning, category mapping, BG spatial join | SQL (`features/crime`, #49) | same | — |
| Rates, weighted score, target | Python (`rates`, `scores`, `make_target`) | SQL in `src/features/` (#50) | — |
| In-city block-group label | SQL (`features/city`, #54) | same | — |
| Property, stores, imagery | SQL build + Python pull | SQL in `src/features/` (under #33) | — |
| Demographics (ACS, rings, distance to centre) | Python (`features.py`) | SQL in `src/features/` (#60) | — |
| Transit features | SQL in `src/features/transit/` (#47) | same | — |
| Roadway features | SQL in `src/features/roadway/` (#48) | same | — |
| Neighbourhood features | Python (geopandas) | SQL in `src/features/` (under #33) | — |
| Model-form transforms | Python (`apply_transforms`) | SQL, applying stored values | Values fitted on training data (e.g. the `_logc` centring mean) are computed in Python at fit time and stored with the model. |
| LOCO evaluation, final fit | Python (LightGBM, scikit-learn) | Python | Model training. |
| National scoring | — | Python | Prediction with the fitted model. |

## Gaps

Steps that don't exist yet, each as a question for the SDAP design. None is decided here.

1. **Final fit.** Which estimator, predictor set (#23, #24) and target pool does the
   production fit use, and who signs it off? Today only per-fold LOCO models exist
   (ADR 0009).
2. **Model artifact.** What is stored with the fitted model so it can score without
   refitting: the model, the resolved predictor list, fitted transform values, the
   snapshot of every source, the code version? Where, and how are versions named?
   (ADR 0009, status Revisit, links here.)
3. **Stored predictions.** Which table holds the BG scores, keyed how (`geoid`, model
   version, run date), and is every past run kept?
4. **Downstream tables.** Which tables does the national index (RiskMeter / Spatial API)
   read, who owns the display transform, and what is the hand-off contract?
5. **National predictor coverage.** Can every `selected_v1` input be built for every
   BG? Transit and roadway are built for the model cities only today; national GTFS
   (ADR 0011) and national TIGER/HPMS mean many more feeds and counties.
6. **Shared staging.** The IDAP and imagery builds write to a personal dataset
   (`work_eprashar`) and need prd access. Which service account and dataset own them in
   production?
7. **Refresh scheduling.** What triggers a refresh: each publisher's release, a fixed
   calendar, or a model release? Which sources refresh alone, and which force a refit?
8. **Drift monitoring.** Which checks run between refreshes: feature drift, null and
   coverage checks, source health, rank stability between releases, a backtest on new
   city crime? (Options are listed in #13.)
9. **Within-city ranking nationally.** Which ranking unit replaces the city for
   `recall@10`-style products nationally (`docs/concepts/national-within-city-ranking-unit.md`)?
10. **Block-group polygons.** Which BG polygons are the reference in production? Today's
    Python reads the Census cartographic files (`cb_2025_{state}_bg_500k`, clipped to the
    shoreline), while the IDAP SQL reads `boundary.census_blockgroup`: full TIGER/Line
    polygons, loaded 2025-03-08, 242,748 rows. Point-in-BG results can differ near coasts
    and edges. The SQL port uses the cartographic polygons in `crime_boundaries` (#45);
    #52 measures the effect of switching to TIGER/Line.

## Open choices for stages 4–6

Options only; SDAP decides. #13's brief records the user's view that one LightGBM fit on
~242k rows probably doesn't need Vertex AI, and lists it as a decision, not an assumption.

| Choice | Options |
|---|---|
| **Scheduler** | Cloud Composer (Airflow); Cloud Scheduler + Cloud Workflows; BigQuery scheduled queries for the SQL with Cloud Run jobs for the Python; Vertex AI Pipelines. |
| **Model registry / artifact store** | Versioned GCS paths plus a BigQuery metadata table; Vertex AI Model Registry; MLflow. |
| **Where predictions are written** | A BigQuery table partitioned by run date and keyed by `geoid` + model version; a GCS export for systems outside BigQuery; both. |
