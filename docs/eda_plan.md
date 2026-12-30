# EDA & Feature Feasibility Plan

Living plan for exploring candidate predictors, testing SQL against BQ, checking
distributions, assessing data-gathering feasibility, and iterating engineered
features in city crime regressions. Update this file as work progresses.

> Fits the existing pipeline (`docs/end_to_end_pipeline.md`): registry -> cache ->
> model table -> regression, with EDA->features and diagnostics->spec loops.

## Phases

Phases run in dependency order; phases 1-3 loop per variable.

| # | Phase | Depends on | Summary |
|---|-------|-----------|---------|
| 0 | Variable inventory & triage | — | List every candidate variable in the table below; tag `bq_ready` vs `feasibility_unknown` + a one-line crime hypothesis. |
| 1 | SQL prototyping + distribution EDA (`bq_ready`) | 0 | `regression_modelling/data_wrangling/sql/explore/{var}.sql` run via `sources.load_sql(name, kind="explore")` + `run_bq_explore()`; BG-level counts, null rate, cardinality, ranges; plot distributions in a `notebooks/regression_modelling/distributions/` notebook via `regression_modelling.distributions.plots`. Decide keep/transform/drop. |
| 2 | Feasibility assessment (`feasibility_unknown`) | 0 | Locate source (BQ/GCS/external), check BG coverage, `geoid` joinability, refresh cadence; write go/no-go. No source code until it passes. |
| 3 | Feature engineering + regression iteration (validated vars) | 1, 2 | Add `FeatureSource` to `FEATURE_SOURCES` (`regression_modelling/constants.py`) + `data_wrangling/sql/build` + `data_wrangling/sql/pull`; engineer features in `feature_engineering`; add to `PREDICTOR_COLS` (+ `ZERO_FILL`/`MEDIAN_FILL`); rebuild model table; fit in `models/model.py` (coef sig, VIF, residuals, Moran's I); iterate. |

## Variable tracker

`bucket`: `bq_ready` | `feasibility_unknown`.
`stage`: inventory -> sql_eda -> feasibility -> engineered -> in_regression -> kept | dropped.

| Variable | Bucket | Hypothesis (relationship to crime) | Stage | Decision | Notes |
|----------|--------|------------------------------------|-------|----------|-------|
| convenience_stores | bq_ready | Presence invites/attracts criminal activity | sql_eda | — | Broad dual-vintage NAICS (`445131`/`445120` convenience + `457110`/`447110` gas-w-mart) via generic `stores.sql`; replaces the old 7-Eleven-only `seven_eleven` proxy. |
| liquor_stores | bq_ready | Presence invites/attracts criminal activity | sql_eda | — | Existing `liquor_stores` source (`business_name/brand LIKE %liquor%`). |
| gas_stations | bq_ready | Presence invites/attracts criminal activity | sql_eda | — | Existing `gas_stations` source (`business_name LIKE %gas station%`). |
| transit_stations | feasibility_unknown | Presence invites/attracts criminal activity (co-location, overnight exposure, convergence-node effects) | engineered | — | **Resolved to external GTFS** (Mobility Database), not BQ firmographics. Built + cached for 8 cities via `regression_modelling/data_wrangling/transit/`; 10 BG features in the `transit` `FeatureSource` (`backend="file"`). See `docs/features/transit_eda_plan.md`. Co-location H1/H3 columns BQ-gated (need POI points). Next: distribution EDA, then promote to `PREDICTOR_COLS`. |
| structure_density | feasibility_unknown | Denser -> less crime; low density may = dilapidated blocks -> more crime | feasibility | — | Explore interaction of vacant parcels x structure density x roof/age/condition (IDAP property data). |
| acs_predictors | bq_ready | Socioeconomic context (e.g. income, tenure, vacancy) predicts crime | in_regression | — | **Wired**: `own_pct` (owner-occupied %), `lap_pct` (5+ unit structures %) added to `ACS_COLS` (features.py) + `DEMOGRAPHIC_PREDICTORS`. Predictors only. |
| acs_protected | n/a | Bias-testing only — must NOT predict | engineered | — | **Wired**: `md_hhinc`, `wht_pct`, `in_household_pct` → `bias_testing.PROTECTED_ATTRIBUTES` + `bias_testing/data.py` (`build_protected_table`), cached to `data/interim/bias/`. Never in `PREDICTOR_COLS` (ADR 0004). |
| imagery_structure | bq_ready | Structure roof/parcel condition relates to crime | sql_eda | — | **Built national** + screened in `01_eda` (Step 2). ~99% inside-city coverage; `roof_missing_material_pct` ~5% missing + ~0 signal. Directional (Spearman vs cl_total rate): `roof_condition_avg` consistent negative (Chi −0.42, Hou −0.12, KC −0.20), others weak/Chicago-only. Promotion decision deferred to Step 3 (VIF). |

## Open feature-engineering questions

- **Store spatial form:** express each store variable as in-BG count vs count within a radius
  (e.g. 5 miles) of block centroid vs distance to nearest store. Compare in EDA before promoting.
- **Structure density:** whether a single density measure or an interaction term
  (vacant parcels x density x roof/age/condition) carries the crime signal.

## Working notes / decisions

- 2026-08-04: Triaged 5 variables. Stores are `bq_ready` (user has EDA SQL); transit &
  structure density need feasibility work. Next: templatize the store EDA SQL + build a
  BQ runner + folium visualization.
- 2026-08-04: Built reusable store EDA repo — `regression_modelling/data_wrangling/sql/explore/*.sql`
  (NAICS mix, SIC mix, national counts, per-state counts, parcel points),
  `regression_modelling/distributions/eda.py` (`StoreQuery` registry + runners via `run_bq_explore`),
  `regression_modelling.distributions.plots.store_points_map` (folium), and
  `notebooks/regression_modelling/distributions/store_eda.ipynb`.
  Fixed an AND/OR precedence bug in the original filter. Next: run in BQ, confirm
  NAICS codes per store, then decide the BG spatial feature form (radius vs nearest).
- 2026-08-25: Transit feasibility **resolved** — chose external GTFS (Mobility Database) over
  BQ firmographics/OSM. Built the `transit/` ingestion module (gtfs-kit) and cached 10 BG
  features for 8 cities to `data/interim/sources/transit.parquet`; wired the file-backed
  `transit` `FeatureSource`. Risky-facility co-location (H1/H3) is implemented but emits zeros
  offline (POI points are BQ-gated). Next: distribution EDA, then promote validated features to
  `PREDICTOR_COLS`. Full plan + status: `docs/features/transit_eda_plan.md`.
- 2026-08-27: Reclassified `in_household_pct` **predictor → protected**. It is the household
  share of population; its complement is the group-quarters share (dorms, prisons, nursing
  homes, barracks, shelters), i.e. an institutionalized/sensitive-population proxy, not
  homelessness per se. Dropped from `DEMOGRAPHIC_PREDICTORS`/`ACS_COLS` (also a weak feature:
  ~98%+ and near-constant, and its low tail corrupts crime counts + per-capita rate
  denominators) and added to `bias_testing.PROTECTED_ATTRIBUTES`. `PREDICTOR_COLS` now 22.
- 2026-09-26: Reworked the property-distress builds (`liens`, `foreclosures`, new
  `transactions`, `stores`): denominator is now **properties (exploded clips)**, not parcel
  shapes (fixes multi-clip parcels never matching); window widened to **2020–2024**;
  foreclosures redefined as a **share of transacted properties**; all four `*_lag6` switched
  to a **pooled** KNN(6) lag (Σ neighbour numerators / Σ denominators). Details + rationale:
  `docs/features/property_distress.md`. Needs BQ rebuild + `assemble_features(refresh=True)`.

## Refined 6-step plan (ACS/imagery → regression → bias) — grilled 2026-08-27

Decisions locked in ADR 0003 (regression reframe), ADR 0004 (bias-testing), ADR 0005
(weighted-score promotion). Steps run in order:

1. **Import ACS + imagery features.** ACS = a **mix**: predictor columns via the registry
   (`FEATURE_SOURCES`/`PREDICTOR_COLS`), protected-attribute flags via a **separate
   bias-only table** (`bias_testing.PROTECTED_ATTRIBUTES`, ADR 0004). Imagery =
   **structure-level** BQ source, re-aggregated to BG `geoid` (build/pull, new imagery
   predictor family) — user provides SQL.
2. **Distribution EDA** for the new features (re-run `01_eda`; extend as needed).
3. **Correlation + VIF as diagnostics only** — no auto-pruning; human decides drops with
   written rationale. Whitelist logic (orthogonal transit pair, exposure terms) is not
   "fixed" (ADR 0003).
4. **Regression reframe (ADR 0003):** pooled fit + **grouped CV by city**
   (leave-one/-k-cities-out); **archive** the per-city fit as a heterogeneity baseline.
   Primary target **`crime_rate`** (drop zero/NaN-pop BGs); comparators `log(count+1)` and
   the **weighted rate** (math promoted to the foundation, ADR 0005).
5. **Examine results** — adjusted R², residuals, Moran's I on the filtered geoid set;
   commentary.
6. **Bias testing (ADR 0004)** — for significant predictors, report raw `corr(X, protected)`
   **and** conditional association; soft-flag for human review (keep-with-caveat / drop /
   investigate), never auto-drop.

## Locked harness spec — Step 4 regression CV (grilled 2026-08-31)

Refines ADR 0003 with the concrete evaluation protocol. No code yet at time of writing.

- **Cities (5, full-coverage incl. violent+rape):** Houston, Chicago, Atlanta, Kansas City,
  Detroit. The other 5 (SF, Pittsburgh, Columbus, Jacksonville, Sacramento) are
  `property_only` and excluded here. All 5 model tables are built.
- **Protocol — rotating leave-one-city-out (LOCO):** 4 train + 1 held-out, every city holds
  out once (5 folds). No random k-fold (spatial + cross-city leakage). Standardization and
  imputation are **fit on train cities only** and applied to the holdout (leakage-safe).
  Drop zero/NaN-pop BGs before fitting (rate needs a denominator); spatial weights/Moran's I
  run on the filtered geoid set.
- **Targets (same design matrix X, swap y):**
  - **(c) HEADLINE — within-city z-scored weighted rate** (`lograte_within_city`, each city
    by its own mean/sd): the "risk index" form; learns *relative* within-city BG risk (city
    level+scale removed). **Paired with per-city DEMEANED predictors** (the within /
    fixed-effects estimator — see ADR 0003 §Update 2026-09-10), which survives test time
    because a held-out city is demeaned by its own observed X, not a learned dummy.
    Evaluated with rank/concentration metrics (affine-invariant → holdout city moments never
    needed); within-city R²/MAE additionally reported under the 80/20 split only.
  - **(a) REPORTED — pooled `log(weighted rate)`** (`lograte`, one intercept): absolute
    level, **paired with pooled/raw predictors**. Evaluated with absolute-error metrics
    (R²/MAE/Spearman). Its LOCO absolute error is expected to be poor — a held-out city's
    level does not transfer, which is a finding, not a bug.
  - **weighted target is now PRIMARY** (ADR 0005 promoted; resident-pop denominator). Run for
    `wprop` over 10 POC cities and `wtotal` over the 5 full-coverage cities.
  - **two protocols:** stratified 80/20 (interpolation, optimistic) **and** LOCO
    (extrapolation, honest); the gap between them is itself a reported result.
- **Held-out metrics:**
  - **HEADLINE — Lorenz/concentration curve.** Sort holdout BGs by predicted risk desc;
    Y = cumulative share of **actual crime count** captured; X = cumulative share, param
    **`x_unit="population"` (default)** or **`"bg"`**. Population is the coherent default: the
    model targets a *rate*, so the metric optimum (rank by rate) coincides with the target,
    and the null (diagonal) = constant per-capita rate. BG-axis optimum is rank-by-count and
    rewards finding populous BGs — report it only when the action is literally per-BG.
    Summary stats: **capture@top-20%-pop**, concentration/Gini coefficient, oracle-normalized
    skill (model-vs-sort-by-actual). **Reuses `carrier_eval.plots.plot_carrier_lorenz`**
    (its `x_axis='exposure_weighted'|'equal_weight'` is exactly this param).
  - **SECONDARY —** out-of-sample **R² / RMSE / MAE** (on (a)); **Spearman** rank corr.
  - **Per-fold diagnostics —** coef table, HC3 SEs, residuals, Moran's I on the filtered set.
- **Build gap (what "the harness" is):** primitives exist (`model.fit_ols` + diagnostics,
  carrier Lorenz). Missing = pooled loader (concat 5 tables + `city` col + pop-drop),
  train-only scaler, target-transform layer, held-out prediction, the **LOCO driver loop**,
  out-of-sample metric helpers (R²/RMSE/MAE, Spearman, capture@k, oracle skill), per-fold
  aggregation. Likely a new `models/cv.py`. Per-city `fit_and_report` stays as the baseline.
