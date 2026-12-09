# End-to-end pipeline: sources to outputs

The pipeline the SDAP team takes over, from each external source to the downstream tables:
the **target state** first, then **where we are today**. Effort and cost are in #13
(`docs/production/estimate.md`, in progress); this doc doesn't repeat them.

- **Keep "Today" current.** When an issue lands, move its lane forward in the "Today"
  diagram and update the source table. The target state changes only by decision
  (`docs/decisions/`).
- **Scope.** The diagrams show the inputs to the `selected_v1` predictor set and to the
  prediction target. Sources we ingest but don't use in `selected_v1` are listed under
  [Other sources](#other-sources).
- **`selected_v1` is not final.** `in_household_pct` is under compliance review (#23), and
  whether the lagged agency anchor is a predictor or a post-model levelling step is open
  (#24).

Last checked against `main` at `f48b0bc` (2026-12-08).

## Stages

| # | Stage | What happens | Code today |
|---|---|---|---|
| 1 | **Source** | A publisher releases the data, on its own cadence. | — |
| 2 | **Ingestion** | Download → GCS (raw files as published) → BigQuery raw tables. No feature logic. | `src/ingestion/<source>/` (ADR 0014) |
| 3 | **Feature engineering** | Raw tables → the BG crime target and the national BG predictor table → the model-ready table. | `crime_blockgroup_mapping`, `regression_modelling/data_wrangling`, `feature_engineering` |
| 4 | **Model training** | LOCO evaluation on the target pool, then the **final fit** on every eligible BG. | `regression_modelling/models` |
| 5 | **Prediction** | Score every BG nationally (~242k) with the final fit. | — (gap) |
| 6 | **Outputs** | Stored predictions and the **model artifact**, then the downstream tables. | — (gap) |

## Target state

After the remaining BigQuery loads (#21, #22, #43, #45) and the SQL port (#33, ADR 0015). Every
lane runs: GCS → BigQuery raw tables → SQL features. Feature SQL lives in a top-level
`src/features/` package writing to the `crime_features` dataset (#46, ADR 0021); the per-family
ports are #47 (transit), #48 (roadway), #49 (crime counts) and #50 (crime target). Python remains only where ADR 0015
allows it (see [Language per step](#language-per-step)). Stages 4–6 are drawn as they must
exist, but how they run is still open (see [Open choices](#open-choices-for-stages-4-6)).

```mermaid
flowchart LR
    classDef ext fill:#eef,stroke:#669
    classDef bq fill:#efe,stroke:#393
    classDef py fill:#ffe,stroke:#aa3
    classDef gap fill:#fee,stroke:#c33,stroke-dasharray:4 3

    subgraph L1["City crime (training only)"]
        S1["City portals<br/>(cities in CITIES)"]:::ext --> I1["GCS → crime_incidents<br/>raw + city config tables"]:::bq
    end
    subgraph L2["FBI UCR"]
        S2["FBI UCR via Location Inc .sav"]:::ext --> I2["GCS → fbi_crime<br/>(#22)"]:::bq
    end
    subgraph L3["Location Inc demographics"]
        S3["ACS 5-year, Census geography,<br/>population rings, POI proximity (.sav)"]:::ext --> I3["GCS → acs, census_geography,<br/>population_estimates, poi_proximity (#21)"]:::bq
    end
    subgraph L4["Target inputs"]
        S4["NeighborhoodScout population, LODES,<br/>national *_pt_u rates"]:::ext --> I4["GCS → BigQuery (#43)"]:::bq
    end
    subgraph L9["Boundaries"]
        S9["Census cartographic polygons<br/>(cb_2025 BGs, cb_2024 places)"]:::ext --> I9["GCS → crime_boundaries (#45)"]:::bq
    end
    subgraph L5["IDAP property + stores"]
        S5["IDAP property records,<br/>firmographics (in-ecosystem)"]:::bq
    end
    subgraph L6["Imagery"]
        S6["Vexcel aerial features<br/>(in-ecosystem)"]:::bq
    end
    subgraph L7["GTFS"]
        S7["Agency GTFS feeds<br/>via Mobility Database"]:::ext --> I7["GCS → transit.gtfs_*"]:::bq
    end
    subgraph L8["Roadway"]
        S8["TIGER/Line + FHWA HPMS"]:::ext --> I8["GCS → roadway raw +<br/>analysis tables"]:::bq
    end

    I1 --> TGT["SQL → crime_features: BG crime target<br/>(counts #49; rates, weighted score #50)"]:::bq
    I4 --> TGT
    I9 --> TGT
    I9 --> FT
    I4 -. "LODES: denominator / filter only,<br/>never a predictor (domain rule)" .-> TGT
    I2 --> ANC["SQL: lagged agency anchor<br/>(#24: predictor or levelling)"]:::bq
    I3 --> FT["SQL → crime_features: national BG<br/>predictor table, every BG"]:::bq
    I4 --> FT
    S5 --> FT
    S6 --> FT
    I7 --> FT
    I8 --> FT
    ANC --> MT
    TGT --> MT["SQL: model-ready table<br/>(target pool BGs)"]:::bq
    FT --> MT
    MT --> LOCO["Python: LOCO evaluation"]:::py
    LOCO --> FIT["Python: final fit"]:::gap
    FIT --> ART["Model artifact<br/>(model + fitted values)"]:::gap
    ART --> SCORE["Python: national scoring"]:::gap
    FT --> SCORE
    SCORE --> PRED["Stored BG predictions"]:::gap
    PRED --> DOWN["Downstream tables<br/>(national index)"]:::gap
```

Legend: blue = external publisher; green = BigQuery (raw tables or SQL); yellow = Python;
red dashed = doesn't exist yet. A `+agency` model reads the anchor; `selected_v1` alone
doesn't (#24).

## Today

As of `f48b0bc`. City crime, GTFS and roadway are in BigQuery as raw tables, but their
features are still built in Python from those tables until #33. Everything after the
model-ready table runs inside notebooks.

```mermaid
flowchart LR
    classDef ext fill:#eef,stroke:#669
    classDef bq fill:#efe,stroke:#393
    classDef py fill:#ffe,stroke:#aa3
    classDef manual fill:#fdf,stroke:#939
    classDef gap fill:#fee,stroke:#c33,stroke-dasharray:4 3

    subgraph L1["City crime (#26 done, ADR 0019)"]
        S1["City portals"]:::ext --> D1["manual download → GCS"]:::manual --> I1["crime_incidents raw +<br/>city config tables"]:::bq --> F1["Python: build_bg_crime<br/>→ bg_crime/{city}.parquet"]:::py
    end
    subgraph L2["FBI UCR (#22 open)"]
        S2["Location Inc ucr_*.sav on GCS"]:::ext --> F2["Python: read_sav_from_gcs<br/>→ lagged_agency_anchor.parquet"]:::py
    end
    subgraph L3["Location Inc demographics (#21 open)"]
        S3["Location Inc .sav on GCS"]:::ext --> F3["Python: build_demographic_features<br/>→ demographic.parquet"]:::py
    end
    subgraph L4["Target inputs (#43, #45 open)"]
        S4["local files: cb_* boundaries, NeighborhoodScout .sav,<br/>LODES csv; *_pt_u hardcoded"]:::manual --> F4["Python: boundaries, rates"]:::py
    end
    subgraph L5["IDAP property + stores"]
        S5["IDAP prd views"]:::bq --> B5["SQL build, run by hand<br/>→ work_eprashar staging"]:::manual --> F5["pull_source → Parquet"]:::py
    end
    subgraph L6["Imagery"]
        S6["Vexcel prd view"]:::bq --> B6["SQL build, run by hand<br/>→ work_eprashar staging"]:::manual --> F6["pull_source → Parquet"]:::py
    end
    subgraph L7["GTFS (#27 done, ADR 0018)"]
        S7["Mobility Database"]:::ext --> D7["manual download → GCS"]:::manual --> I7["transit.gtfs_*"]:::bq --> F7["Python: gtfs-kit build<br/>→ transit.parquet (model cities)"]:::py
    end
    subgraph L8["Roadway (#28 done, ADR 0016)"]
        S8["TIGER + HPMS"]:::ext --> D8["download.py, run by hand → GCS"]:::manual --> I8["roadway raw +<br/>analysis tables"]:::bq --> F8["Python: build_all_roadway<br/>→ roadway.parquet (model cities)"]:::py
    end

    F1 --> TGT["bg_crime target<br/>(local Parquet)"]:::py
    F4 --> TGT
    F4 -. "LODES: denominator / filter only,<br/>never a predictor (domain rule)" .-> TGT
    F3 --> FT["assemble_features<br/>→ bg_predictors.parquet (local)"]:::py
    F4 --> NB["Python: neighbourhood<br/>→ neighbourhood.parquet"]:::py
    F3 --> NB
    F5 --> NB
    NB --> FT
    F5 --> FT
    F6 --> FT
    F7 --> FT
    F8 --> FT
    TGT --> MT["build_model_table<br/>→ {city}_model_table.parquet"]:::py
    FT --> MT
    F2 --> MT
    MT --> LOCO["notebooks 02 / 05:<br/>LOCO (run_cv, run_loco_parallel)"]:::py
    LOCO --> LOG["experiment log<br/>(held-out predictions only)"]:::py
    LOCO --> FIT["final fit"]:::gap --> ART["model artifact"]:::gap --> SCORE["national scoring"]:::gap --> PRED["stored predictions"]:::gap --> DOWN["downstream tables"]:::gap
```

Legend as above; pink = a manual step. Every Parquet file is under the VM's `data/`
(`data/interim`, `data/processed`), not in shared storage.

## Source table

**Owner:** *external* = a public publisher; *Location Inc* = a derived product delivered
as `.sav` files on GCS; *in-ecosystem* = already in a CoreLogic BigQuery project.
**Refresh effort** is qualitative only (L/M/H); the numbers are in #13.

GCS paths are under `gs://geospatial-projects/location_inc/` (written `…/` below); raw
copies of local files are under `…/crime/2025/data/raw/<source>/`. BigQuery datasets are
in `clgx-gis-app-dev-06e3` unless a project is named.

| Source | Owner | Update frequency (publisher) | Our snapshot | GCS path | BigQuery table(s) | Loader issue | Refresh effort |
|---|---|---|---|---|---|---|---|
| City crime incidents | external (city police departments) | per portal, mostly daily; see [City portals](#city-portals) | download dates not recorded; GCS copy loaded 2026-12-08 (`SNAPSHOT`); model year 2025 (`TARGET_YEAR`) | `…/crime/2025/data/raw/city_crime/` | `crime_incidents.<city>_<year>_<snapshot>`; `city_config`, `city_code_map`, `city_refine_patterns`, `city_drop_points` | #26 (done, ADR 0019) | M: one download per portal; schemas drift |
| FBI UCR agency crime (lagged agency anchor) | Location Inc, from FBI UCR | FBI: annual "Reported Crimes in the Nation", August of Y+1 (2025 data on 2026-08-14) [^fbi]; Location Inc cycle to confirm | `UCR_YEAR = 2024` files | `…/crime/{year}/ucr_crosswalk.sav`, `ucr_us.sav`, `ucr_history.sav` | `fbi_crime` (layout to agree, #22) | #22 (open, P2) | M: agency crosswalk; agencies that don't report |
| ACS 5-year demographics | Location Inc, from Census ACS | annual, December; the 2020–2024 release slipped to 2026-01-29 [^acs] | `acs/5/2023` vintage | `…/demographic/acs/5/{year}/bg_acs.sav` | `acs.bg_acs_<yr>` (planned) | #21 (open, P1) | L |
| Census geography (division, 2010→2020 BG crosswalk) | Location Inc, from Census | static until the 2030 Census (to confirm) | 2020 geography | `…/demographic/census/2020/county_ct_msa.sav`, `bg_bg_crosswalk.sav` | `census_geography.*` (planned) | #21 | L |
| Population rings (`pop_est_5mile`, `pop_ch_1mile`) | Location Inc; upstream to confirm (likely Census PEP) | PEP: annual; city and town estimates in May of Y+1 [^pep]; Location Inc cycle to confirm | `population_estimates/2024` | `…/demographic/population_estimates/{year}/pop_rings.sav` | `population_estimates.pop_rings_<yr>` (planned) | #21 | L |
| POI proximity (`city_centers_dist` only) | Location Inc; upstream to confirm | to confirm | vintage unknown; 2010 BG geography | `…/demographic/proximity/bg_poi_walk_drive_counts.sav` | `poi_proximity.bg_poi_walk_drive_counts` (planned) | #21 | M: upstream and units undocumented |
| Population (target denominator) | Location Inc (NeighborhoodScout model file) | to confirm [^ns] | 2025 Q4 (`location_inc_ns4_2025q4_block_group_data.sav`) | none; local `data/raw/neighborhood_scout/` | planned | #43 (open, P1) | L |
| LODES workplace jobs | external (Census LEHD), via Location Inc | to confirm: files appear yearly in Oct–Dec, ~22 months after the data year [^lodes] | WAC 2022 | none; local `data/raw/lodes/` | planned | #43 | L. Denominator and filter only, never a predictor |
| National `*_pt_u` rates | carrier evals dataset (`docs/weightage_methodology.md` §2) | to confirm | hardcoded `NATIONAL_PT_U_RATES` | none | planned | #43 | L |
| BG and place boundaries | external (Census cartographic boundary files) | annual; to confirm: files appear in April of Y+1 [^cb] | BG `cb_2025`, place `cb_2024` | none; local `data/raw/boundaries/` | planned: `crime_boundaries` (#45). The IDAP SQL reads `boundary.census_blockgroup` (TIGER/Line, see [gap 10](#gaps)) | #45 (open) | L |
| Property distress (vacancy, liens, foreclosures, transactions) | in-ecosystem (IDAP, `clgx-idap-bigquery-prd-a990`) | internal; to confirm | live views at build time; liens, foreclosures and transactions 2020–2024 | none | sources: `edr_pmd_property_pipeline.vw_address_connect`, `vw_parcel_to_address`; `edr_ent_property_fulfillment.vw_transaction_v1`; `edr_ent_property_transactions.vw_involuntary_liens_lien`. Built: `work_eprashar.bg_vacancy`, `bg_clip_liens`, `bg_clip_foreclosures`, `bg_clip_transactions` | none needed | L to rerun; needs prd access ([gap 6](#gaps)) |
| Store counts (convenience, gas, liquor) | in-ecosystem (IDAP firmographics) | internal; to confirm | live view at build time | none | source: `edr_ent_property_firmographics.vw_edr_firmographics_enterprise`. Built: `work_eprashar.bg_<store>` | none needed | L |
| Imagery (`roof_condition_avg`, `hardscapes_pct_avg`) | in-ecosystem (Vexcel, `clgx-idap-iefd-app-prd-ec54`) | internal; to confirm | live view at build time | none | source: `edr_ent_property_aerial_features.vw_vexcel_all_join_classes_structures`. Built: `work_eprashar.bg_imagery` | none needed | L |
| Parcel → BG crosswalk (property, stores, imagery) | in-ecosystem | to confirm | to confirm | none | `boundary.NS_pcl_universe_xref` | none needed | L |
| GTFS transit feeds | external (transit agencies, via Mobility Database) | Mobility Database checks each feed daily; agencies publish when schedules change, with no fixed cadence [^mdb] | GCS copy 2026-10-02; each feed's date in `feed_snapshot` | `…/crime/2025/data/raw/transit/` | `transit.gtfs_*`, `transit.gtfs_files` | #27 (done, ADR 0018) | M: one feed per agency; national GTFS needs many more |
| TIGER/Line roads and edges | external (Census) | annual; vintage Y released Sep–Nov of Y (2026 on 2026-10-14) [^tiger] | 2024 vintage; GCS copy 2026-10-02 | `…/crime/2025/data/raw/roadway/tiger/` | `roadway.tiger_roads_2024`, `tiger_edges_2024` (+ `_analysis`) | #28 (done, ADR 0016) | L |
| HPMS road sections | external (FHWA) | annual: calendar year Y submitted and published in Y+1; month to confirm [^hpms] | 2024 | `…/crime/2025/data/raw/roadway/hpms/` | `roadway.hpms_2024` | #28 (done, ADR 0016) | L–M: a live service; a new pull can differ |

Download-from-source scripts for every external source: #32.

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
| Crime cleaning, category mapping, BG spatial join | Python (`load_crime_data`, `sjoin_crimes_to_bgs`) | SQL in `src/features/` (#49) | — |
| Rates, weighted score, target | Python (`rates`, `scores`, `make_target`) | SQL in `src/features/` (#50) | — |
| Property, stores, imagery | SQL build + Python pull | SQL | — |
| Demographics (ACS, rings, distance to centre) | Python (`features.py`) | SQL in `src/features/` (#21 loads; port under #33) | — |
| Transit, roadway, neighbourhood features | Python (gtfs-kit, geopandas) | SQL in `src/features/` (transit #47, roadway #48; neighbourhood under #33) | — |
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
