# Architecture — crime-idx-2026

This repo supports the statistical tasks needed to build (and evaluate) a
block-group crime-risk model. It is organized as **one module per task**, sharing a
single foundation module. Cities with 2025 incident data are registered in `CITIES`;
each modelling target runs on its own **target pool** of those cities
(`target_pool(target)`), which grows as the POC scales.

This file is the developer view: module layout, data flow and design vocabulary. Domain
terms and metric definitions are in `docs/glossary.md`; decisions are in
`docs/decisions/` (see `docs/decisions/0001-task-oriented-module-restructure.md` for the
rationale behind this structure). The end-to-end pipeline from sources to outputs, today
and the target state, is in [`docs/end_to_end_pipeline.md`](end_to_end_pipeline.md).

> **Status:** Some paths are built, others planned. Planned paths are marked
> _(planned)_ so a reader can tell the target design from what currently exists.

## Module map

```
src/
  crime_blockgroup_mapping/        # SHARED foundation (imported by ingestion, features and both tasks)
    config.py        # paths only
    constants.py     # CityConfig + CITIES, crime-code maps, CRIME_CATEGORIES, BQ/GCS ids
    boundaries.py    # city boundary + state block groups + within-city labelling (frozen)
    crime.py         # load crime, sjoin to BGs, map categories, aggregate to BG counts
    rates.py         # population source, LODES jobs, per-1,000 rate normalization
    scores.py        # weighted-score / relative-risk math (ADR 0005)
    plots.py         # general reusable map/plot helpers
  ingestion/                       # LAYER: source -> GCS -> BigQuery loaders (ADR 0014)
    config.py · constants.py       # GCS paths; INGEST_SOURCES registry (publisher, cadence, tables)
    bigquery.py                    # shared client + rerunnable loads (WGS84 GEOGRAPHY)
    <source>/                      # one per source: load.py (python -m ingestion.<source>), download.py,
                                   #   sql/ (tables derived from the raw tables, e.g. roadway analysis tables)
                                   #   sources: city_crime, transit, roadway, boundaries (BG + place polygons)
  features/                        # LAYER: feature SQL -> BigQuery crime_features (ADR 0015, 0021)
    constants.py                   # FEATURE_FAMILIES registry (depends_on), SQL_DEFAULTS placeholders
    runner.py · __main__.py        # python -m features <family>: run NN_<step>.sql in order
    data_diff.py · tables.py       # data diff legacy_<family> vs bg_<family>; table names/readers
    <family>/NN_<step>.sql         # one folder per feature family (#33); city/ = in-city BG label
  regression_modelling/            # TASK: POC crime-risk model rebuild
    config.py · constants.py       # PREDICTOR_COLS, TARGET_CATEGORIES, FEATURE_SOURCES
    data_wrangling/                # BQ/GCS reads, feature assembly, feature-⋈-target join
      sources.py · features.py · dataset.py · sql/{build,pull,explore}/
    feature_engineering/           # transforms.py: predictor functional forms ({col}_log, transit hurdle)
    distributions/                 # counts, distributions, corr, VIF; POI store-EDA; predictor screening (screening.py)
    models/                        # dataset/target, LOCO + holdout harness, metrics, stepwise selection, baseline
    bias_testing/                  # predictor-vs-protected-attribute (e.g. race) checks
    logging/                       # experiment log (experiments.py)
  carrier_eval/                    # SIDE-QUEST: evaluate the existing model vs carrier data
    config.py · constants.py
    evals.py         # load/aggregate carrier evals + merge to BG crime
    scores.py        # re-exports the foundation's weighted-score math (carrier defaults)
notebooks/           # mirrors the module tree, outside src/
data/                # raw -> interim -> processed; catalogued in data/README.md
```

## Design principles

- **One folder per statistical task.** Each module has a single goal; no ambiguous
  names (`core`, `prediction`, `utils`) — name a module for what it does.
- **One shared foundation.** `crime_blockgroup_mapping` is the only module both tasks
  import from — a single clean seam, no task-to-task dependency.
- **One ingestion layer** (ADR 0014). `ingestion` loads each source into BigQuery. It
  imports only the foundation; tasks may import it (table ids, load helpers); the
  foundation never imports it.
- **Feature work in SQL** (ADR 0015). Once a source is in BigQuery, cleaning, joins,
  aggregation, the target and model-form transforms are BigQuery SQL. Python only parses
  raw files and reprojects at ingestion, fits values stored with the model, and trains
  and predicts. Python feature code is being ported under #33.
- **One feature-SQL layer** (ADR 0021). Feature SQL lives in `src/features/<family>/`
  and writes to `crime_features` (`stg_*`, `bg_*`, `legacy_*`). Import order:
  foundation ← `ingestion` ← `features` ← tasks. Python with an open port issue is
  **frozen** (marked in each module docstring): don't edit it, change the SQL.
- **`config.py` = paths only; `constants.py` per module.** Constants, dataclasses,
  and registries never live in a global dumping ground (a single global constants file
  becomes the next `core`).
- **Notebooks live outside `src/`**, in `notebooks/` mirroring the module tree.
  Notebooks are drivers; importable logic lives in `src/`.
- **Data lives outside `src/`**, catalogued in `data/README.md`.
- **Split ingestion from modeling.** Slow BigQuery/GCS pulls cache to Parquet under
  `data/interim`; modeling reloads locally (`refresh=False` unless a cache is stale).
- **Registry-driven sources.** Predictors declared as data in `FEATURE_SOURCES`
  (`regression_modelling/constants.py`), fetched by one generic `pull_source`.
- **One join key.** Everything normalizes to a 12-char `geoid` before merging.
- **Lifecycle-tiered data.** `data/raw` -> `data/interim` -> `data/processed`.

## Data flow

```mermaid
flowchart TD
    subgraph SRC["External sources"]
        BQ["BigQuery property tables<br/>regression_modelling/data_wrangling/sql/build/"]
        GCS["GCS .sav demographics<br/>gs://geospatial-projects/location_inc"]
        CITY["City crime incidents (raw, per city)<br/>BigQuery crime_incidents, loaded by ingestion.city_crime"]
        NS["NeighborhoodScout .sav<br/>population + existing model scores"]
        EV["Carrier evals parquet<br/>data/evals/"]
    end

    subgraph CBM["crime_blockgroup_mapping (shared)"]
        GEO["boundaries + crime: sjoin crimes to block groups, aggregate"]
        RATE["rates: population + LODES jobs -> per-1,000 rates"]
        TGT["BG crime target<br/>data/interim/bg_crime/{city}.parquet"]
    end

    subgraph RM["regression_modelling (POC task)"]
        BUILD["data_wrangling: run_bq_build -> pull_source (cache)"]
        SRCP["source pulls<br/>data/interim/sources/*.parquet"]
        FEAT["assemble_features: national BG matrix<br/>data/interim/features/bg_predictors.parquet"]
        FE["feature_engineering: winsorize / scale / log / spatial"]
        DS["dataset: features join target<br/>data/processed/regression_modelling/{city}_model_table.parquet"]
        EDA["distributions: counts, corr, VIF, POI EDA"]
        FIT["models: LOCO / holdout fit<br/>Ridge · OLS · LightGBM"]
        DIAG["models: metrics + per-city diagnostics<br/>r2_oos · recall@10 · level_r"]
        BIAS["bias_testing: predictor vs race"]
    end

    subgraph CE["carrier_eval (side-quest)"]
        EVAGG["evals: aggregate carrier data to BG"]
        SCORE["scores: weighted scores + national rates"]
        CMP["existing-model vs actuals comparison"]
    end

    CITY --> GEO --> TGT
    NS --> RATE --> TGT
    BQ --> BUILD --> SRCP --> FEAT
    GCS --> FEAT
    FEAT --> FE --> DS
    TGT --> DS
    DS --> EDA --> FIT --> DIAG
    FIT --> BIAS
    TGT --> EVAGG
    EV --> EVAGG --> CMP
    NS --> CMP
    SCORE --> CMP

    EDA -. "revise features" .-> FE
    DIAG -. "add/drop predictors" .-> FEAT
    DIAG -. "respecify model" .-> FIT
```

## Stage detail

### crime_blockgroup_mapping (shared)
Goal: **assemble a city's block-group crime table — counts, rates, population —** the
substrate both `regression_modelling` and `carrier_eval` build on. The one place both
tasks import from; replaces the old `core`. The city registry and crime taxonomy
(`CityConfig`/`CITIES`, `NIBRS_TO_CATEGORY`, `CHICAGO_FBI_TO_CATEGORY`,
`CRIME_CATEGORIES`) live in `constants.py`; paths in `config.py`.
- **boundaries** — load the city polygon (Census places) and state block groups,
  label block groups within the city by centroid. Frozen (ADR 0022): the SQL label is
  `features/city/`.
- **crime** — clean raw incidents (the file, or the raw BigQuery table passed in as
  `raw=` by `build_bg_crime`; ADR 0019), spatial-join to block groups, map city-specific
  crime codes to the 7 primary categories, aggregate to BG-level counts (composites
  exclude vandalism).
- **rates** — obtain `population`, add LODES jobs (`c000`), normalize counts to
  per-1,000 rates (incl. daytime-adjusted); zero-population BGs -> NaN, never inf.
- **scores** — the weighted-score / relative-risk math (`compute_weighted_scores`,
  `extract_national_rates`) shared by both tasks (ADR 0005).
- **plots** — reusable map/plot helpers used by both tasks.
- Output: `data/interim/bg_crime/{city}.parquet`, consumed by both tasks.
- `crime`, `rates` and `scores` are frozen (ADR 0021): their logic is being ported to
  SQL in `src/features/` (#49, #50).

### features (feature-SQL layer)
Goal: **build every block-group feature in BigQuery SQL** (ADR 0015, 0021).
- **Feature families** — one folder each, `features/<family>/NN_<step>.sql`, run in
  `NN_` order. `FEATURE_FAMILIES` lists each family and the families it reads
  (`depends_on`).
- **city** — `crime_features.stg_city_bgs` (`city`, `geoid`, `within_city`), the city
  block-group set the other families read (ADR 0022). It has no `bg_city` table; its data
  diff is `scripts/diff_city_bgs.py`.
- **runner** — `python -m features <family> [--with-deps] [--dry-run]` fills
  `SQL_DEFAULTS` placeholders (`str.format`; literal braces are `{{ }}`) and runs each
  step on the shared `ingestion.bigquery` client into `crime_features`.
- **data_diff** — `write_legacy(family, df)` stores the legacy output (today's Python) as
  `legacy_<family>`; `diff(family, key, tolerances)` checks `bg_<family>` against it
  column by column and lists every differing key.
- Output: `crime_features.bg_<family>`, read by `pull_source` when a `FeatureSource` has
  `backend="features"`. Every table is listed in `docs/bigquery_table_log.md` (ADR 0026).

### regression_modelling (POC task)
Goal: predict block-group crime for cities we have not fit (the POC model rebuild).
- **data_wrangling** — owns all task SQL under `sql/{build,pull,explore}` (one `SQL_DIR`).
  `run_bq_build(name)` materializes a BQ feature table from
  `sql/build/{name}.sql`; `pull_source(src)` reads it via `sql/pull/{name}.sql`,
  dispatches on backend, and caches to `data/interim/sources/{name}.parquet`.
  `assemble_features()` joins the demographic spine to every registry source on
  `geoid`; `dataset.build_model_table(city)` joins features to the target,
  filters to inside-city BGs, imputes, and log-transforms. Spatial terms are built here
  too: `*_lag6` spatial lags in the property build SQL, adjacent-BG `*_nbr` columns in
  `neighbourhood.py`.
- **feature_engineering** — `transforms.apply_transforms` only: applies the
  `*_MODEL_TRANSFORMS` specs to raw predictors (`{col}_log`, and the transit hurdle split
  into `transit_has_transit`). Winsorizing and scaling are not here: the target is
  winsorized in `models/dataset.make_target`, and each estimator in `models/training`
  owns its fold-local scaler.
- **distributions** — counts, distributions, correlations, VIF; POI store-EDA
  (`eda.py`) with folium visualization (`plots.py`). Its explore SQL templates live
  under `data_wrangling/sql/explore` (co-located with the `sources.load_sql` loader).
- **models** — split by question, per `docs/decisions/0008-modelling-module-boundaries.md`.
  The prediction path fits the `log1p` weighted rate under LOCO (target modes in
  `dataset.make_target`); the explanatory OLS fit (HC3 coefficients, Moran's I) lives in
  `inference.py`:
  - `dataset.py` — *what are we modelling?* City eligibility (`target_pool`, the one
    owner), the pooled BG frame, the target (`make_target`) and named predictor sets.
  - `training.py` — *how well does it score a city we have not seen?* Fold protocols
    (**LOCO** extrapolation, **stratified 80/20** interpolation), estimators (RidgeCV /
    OLS / LightGBM / XGBoost; tuned params in `TUNED_GBM_PARAMS`), and one orchestrator (`run_cv`) pairing any protocol with any
    estimator. Each estimator owns its own preprocessing, so the **fold-local scaler**
    is leakage-safe by construction.
  - `results.py` — `FoldRun`, the result contract `training` produces and everything
    downstream consumes. Imported by both sides so neither depends on the other.
  - `metrics.py` — the metric surface (`r2_oos`, `mae`, `within_city_recall`, level
    correlations, unrounded per-city `city_scores`, and the reporting `scorecard` /
    `scorecard_by_city` with pooled and city-mean r²; `variance_split`, `within_city_fit_parts`). Reads a `FoldRun` and nothing else.
  - `selection.py` — *which predictors earn their place?* Backward/forward stepwise over
    `run_cv` (any estimator; LightGBM drives, Ridge cross-checks) under a paired, city-aware
    `StopRule` scored pooled or city-mean, with a cumulative-drift guard; `confirm`
    re-checks on the other target (ADR 0010).
  - `tuning.py` — *which hyperparameters?* Parallel LOCO (`run_loco_parallel`, one process
    per fold) and Optuna `tune` on pooled or city-mean r² with a `recall@10` floor.
  - `diagnostics.py` — *why does it fit, or not?* Per-city fit decomposition (incl.
    `r2_levelled`), permutation importance, ridge coefficients, GBM gain, held-out SHAP
    (`loco_shap`, `shap_importance` by feature family / city).
  - `attribution.py` — *which predictors work, and where?* (`05`). Three lenses per
    feature family: **usage** (grouped SHAP), **worth** (`family_dropout`: LOCO refit
    without the family over several seeds on identical rows → `dropout_deltas`,
    `dropout_by_city`) and **direction** (`family_direction`: within-city Spearman of the
    family's SHAP vs observed). `city_feature_table` repeats them per feature for one
    held-out city (permutation worth, local vs other-city feature–crime Spearman).
  - `levelling.py` — post-model city levelling: moves each held-out city's predictions
    toward its lagged agency (UCR) rate with a mapping learned on the other cities
    (`relevel`: `ratio` / `loglin`, optional blend `weight`; `oracle` = ceiling). Changes
    level-sensitive scores only, never within-city ranking.
  - `figures.py` — deck figures for `02` (within/between variance split, scorecard bars, per-city r², SHAP, city maps on
    Census BG geometries) and `05` (diverging city × family heatmaps, drop-out bars,
    feature-Spearman dots); PNGs go to `docs/images/02/` and `docs/images/05/`.
  - `inference.py` — the explanatory path: standardized OLS, HC3 coefficient tables,
    **Moran's I** on residuals. Fits on the full sample; makes no held-out claim.
  - `incumbent.py` — the deployed agency-scale model expressed as a `FoldRun`, so it
    scores through the same rank metrics as the refresh.
  - `agency_comparison.py` — the national **agency-level** Ridge comparison for `03`: the
    incumbent's governance-stripped predictor sets vs our rolled-up national set, scored
    as mean ± SD over repeated random splits, with forward/backward stepwise re-run
    inside each split; PNGs go to `docs/images/03/`.
- **bias_testing** — verify predictors correlate with crime and not with protected
  attributes such as race. Owns a **separate protected-attribute table**
  (`PROTECTED_ATTRIBUTES`, keyed by `geoid`, never a predictor) and reports **conditional
  association** as a human-review diagnostic (ADR 0004). Distinct from Moran's I.
- **logging** — the experiment log (`experiments.py`): one summary row plus out-of-sample
  predictions per selection/tuning run, under `data/interim/experiments/` (ADR 0010).

### carrier_eval (side-quest)
Goal: evaluate how well the **existing** model performs against carrier insurance data.
A dedicated, clearly separated space: side-quests recur and must not leak into the main
POC.
- **evals** — load carrier evals parquet, aggregate claims/losses/exposure to BG,
  merge with the shared BG crime target.
- **scores** — re-exports `compute_weighted_scores` and `extract_national_rates` from
  `crime_blockgroup_mapping.scores` (ADR 0005), with the carrier `EVALS_PATH` default;
  compare the existing model against actuals.

## Feedback loops

The pipeline is iterative, not linear:
- **distributions -> feature_engineering:** distribution/correlation/VIF findings
  drive adding, dropping, or transforming predictors.
- **models -> features / spec:** residual and coefficient patterns drive respecifying
  the model or the predictor set.
- **models -> bias_testing:** fitted predictors are checked against protected
  attributes before a spec is finalized.

## Configuration (cross-cutting)

Configuration feeds nearly every stage, so it is not a pipeline node:
- Each module has a `config.py` (paths only) and a `constants.py` (constants,
  dataclasses, registries).
- `crime_blockgroup_mapping/constants.py` — `CityConfig`/`CITIES`, crime-code maps,
  `CRIME_CATEGORIES`, BQ/GCS project ids (shared vocabulary).
- `regression_modelling/constants.py` — `PREDICTOR_COLS`, `TARGET_CATEGORIES`, the
  `FeatureSource` dataclass, and the `FEATURE_SOURCES` registry.
- `ingestion/constants.py` — the `IngestSource` dataclass and the `INGEST_SOURCES`
  registry (publisher, update frequency, GCS prefix, BigQuery tables, snapshot).
- `features/constants.py` — the `FeatureFamily` dataclass, the `FEATURE_FAMILIES`
  registry, and the `SQL_DEFAULTS` placeholders every feature SQL step can use.

## Design vocabulary

Words used when discussing module structure (from the improve-codebase-architecture
review behind ADR 0001 and ADR 0008):

- **module** — a folder/file with one goal.
- **interface** — the small surface a module exposes; the test surface.
- **depth** — a deep module hides a lot behind a small interface; shallow modules
  leak internals.
- **seam** — a clean import boundary between modules.
- **leverage** — one interface serving many cases (e.g. one `pull_source` serving every `FEATURE_SOURCES` entry).
- **locality** — related logic lives in one place, so a change touches one module.
- **deletion test** — if removing a module/function loses no capability, delete it.
