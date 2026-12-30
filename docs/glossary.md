# Glossary

The shared vocabulary for `crime-idx-2026`. Each term has a plain-English definition
that a product manager can use with Sales or clients, and an *In code:* line naming the
column, function or file behind it. Names here are load-bearing: use them exactly in
code, docs, decks and discussion.

- Retired or wrong aliases go in [Terms to avoid](#terms-to-avoid), which
  `.github/skills/domain-glossary/lint_glossary.py` checks (see the `domain-glossary`
  skill).
- Module layout and design principles are in `docs/architecture.md`. Decisions are in
  `docs/decisions/`; open questions and their options are in `docs/concepts/`.

## Data sources

- **pipeline stage** — one of the six steps every source passes through on its way to a
  customer-facing score: source, ingestion, feature engineering, model training,
  prediction, outputs.
  *In code:* the stage table in `docs/end_to_end_pipeline.md`.

- **ingestion** — copying a source's files as published into our storage (GCS) and then
  into BigQuery tables, so everything downstream reads from one place. Ingestion does not
  build features.
  *In code:* `src/ingestion/<source>/`; sources listed in `INGEST_SOURCES`
  (`ingestion/constants.py`); loads via `ingestion.bigquery`.
- **snapshot** — the dated copy of a source that we loaded. A refresh loads a newer
  snapshot; results are reproducible only against the snapshot they used.
  *In code:* `IngestSource.snapshot`; city crime table names end in the load date
  (`<city>_<since>_<loaddate>`).

### City crime incidents

- **incident data** — individual crime reports published by a city's police department
  (one row per reported crime, with a location and an offence code). This is what the
  model learns from; it is training data only, and national scoring does not need it.
  *In code:* `crime_incidents.<city>_<since>_<loaddate>` as published; cleaned in
  `crime_features.stg_crime_incidents`; each city is a `CityConfig` in `CITIES`.
- **BG crime counts** — cleaned incidents counted per block group and crime category, for
  every block group in a model city plus outside ones with at least one incident. The step
  before rates and the target.
  *In code:* `crime_features.bg_crime_counts` (feature family `crime`, ADR 0025), read by
  `build_bg_crime`; `CRIME_BACKEND` switches back to the frozen Python counts.
- **7 primary crimes** — the crimes the index covers. Violent: murder, rape, robbery,
  assault. Property: burglary, larceny, motor-vehicle theft. **Vandalism is excluded**
  from every composite.
  *In code:* `CRIME_CATEGORIES`; city codes mapped by `NIBRS_TO_CATEGORY` and
  `CHICAGO_FBI_TO_CATEGORY`.
- **property-only city** — a city whose published data hides the location of violent
  crimes, so it can train the property model but not the total model.
  *In code:* `CityConfig.property_only`.

### FBI UCR / agency

- **agency** — a police jurisdiction that reports crime totals to the FBI's Uniform
  Crime Reporting (UCR) program. Usually a city police department; sometimes a county.
  *In code:* `akey`; city → agency via `ucr_crosswalk.sav` in
  `data_wrangling/lagged_agency.py`.
- **agency crime (UCR)** — the yearly crime counts each agency reports to the FBI. One
  number per crime type per agency, with no detail inside the city. Used to set a city's
  overall crime level, never to rank neighbourhoods within it.
  *In code:* `ucr_history.sav` (agency × year panel); `UCR_YEAR`.
- **lagged agency crime** — a city's weighted crime rate from UCR for the year *before*
  the target year. Because it is earlier than the crime we predict, it can be known for
  a new city without peeking at the answer.
  *In code:* `lagged_agency.build_lagged_agency_anchor`; columns `wtotal_rate` /
  `wprop_rate`.

### ACS

- **ACS demographics** — American Community Survey 5-year estimates from the Census
  Bureau: housing tenure, building type, residential mobility and similar shares per
  block group. Public, national, and refreshed yearly.
  *In code:* `ACS_COLS` and `_load_acs` in `data_wrangling/features.py`
  (`bg_acs.sav` on GCS); model columns in `DEMOGRAPHIC_PREDICTORS`.
- **population ring** — the number of people living within a set distance (5 miles) of
  a block group, and its recent change (1 mile). Captures how urban an area is.
  *In code:* `pop_est_5mile` (modelled as `pop_est_5mile_log`, ADR 0006),
  `pop_ch_1mile`.

### Census geography

- **block group (BG)** — the Census Bureau's smallest unit with published demographics,
  typically 600–3,000 residents. The unit the index scores.
  *In code:* one row per `geoid`.
- **city boundary** — the Census "place" polygon for a city; a block group is *inside*
  the city when its centre falls within it.
  *In code:* `PLACES_PATH` (`cb_2024_us_place_500k`); `crime_blockgroup_mapping.boundaries`;
  in BigQuery, `crime_boundaries.cb_place_2024`. The label is `within_city`, built for
  every block group in each city's state as `crime_features.stg_city_bgs` (one row per
  `city`, `geoid`; feature family `city`, ADR 0022).
- **cartographic boundary file** — the Census Bureau's generalised (1:500k) polygons, clipped
  to the shoreline. The model's block-group and place polygons come from these, not from
  the full-detail TIGER/Line files.
  *In code:* `cb_{year}_*_500k`; BigQuery `crime_boundaries.cb_bg_2025`, `cb_place_2024`
  (`ingestion.boundaries`).

### Property records and business listings (IDAP)

In-ecosystem data in BigQuery: CoreLogic property records and business listings.

- **property distress** — the share of a block group's properties that are vacant,
  carry a lien, were foreclosed, or changed hands recently. Signals disinvestment and
  turnover.
  *In code:* `vacant_pct`, `clip_liens_pct`, `clip_foreclosure_pct`,
  `clip_transaction_pct` (`FEATURE_SOURCES`, SQL under `data_wrangling/sql/`).
- **store counts** — the number of convenience stores, gas stations, liquor stores and
  pawn shops in a block group, from business listings.
  *In code:* `unq_{store}_clips`; store definitions in `STORE_DEFS`.

### Imagery (Vexcel)

- **imagery predictor** — a building-level measure read from aerial imagery (for
  example roof condition, or how much of a lot is paved) and averaged up to the block
  group. Built from structures, not broadcast from a larger area.
  *In code:* `FEATURE_SOURCES["imagery"]`: `roof_condition_avg`, `hardscapes_pct_avg`
  and others.

### GTFS

- **GTFS feed** — a transit agency's published timetable (stops, routes, trips) in the
  General Transit Feed Specification format. Gives where transit stops are and how much
  service they get.
  *In code:* `TRANSIT_FEEDS` (one or more feeds per city); raw tables `transit.gtfs_*`.
- **transit predictors** — how much transit serves a block group: whether it has any
  stop, service intensity, overnight service, and stops near risky facilities.
  *In code:* `TRANSIT_MODEL_PREDICTORS`; `transit_has_transit` is 1 when the block group
  has a stop. Built in `src/features/transit/` (ADR 0023).
- **national GTFS** — the plan for national scoring: cities with a feed get transit
  predictors; cities without one get `transit_has_transit = 0` and zero/null transit
  values. "No feed" and "no transit" then look the same to the model (ADR 0011;
  [concept](concepts/missing-gtfs-feed-vs-no-transit.md)).

### Roadway (TIGER/HPMS)

- **roadway predictors** — street-network shape around a block group: distance to the
  nearest ramp and interstate, arterial and intersection density, dead-end share. Built
  nationally from two public-domain federal sources: Census TIGER/Line road layers and
  FHWA's Highway Performance Monitoring System (HPMS).
  *In code:* `FEATURE_SOURCES["roadway"]`; `data_wrangling/roadway/{tiger,hpms}.py`.

## Geography

- **`geoid`** — the 12-character block-group ID that every table is joined on. Anything
  keyed differently (e.g. `bg_key`) is converted to it before merging.
  *In code:* `geoid`.
- **spatial lag** — a predictor pooled over a block group's **6 nearest neighbouring
  block groups** (by centre distance, same state, excluding itself). It describes the
  surrounding area. **Not** a time lag.
  *In code:* `*_lag6` columns; see `docs/features/property_distress.md` §2.
- **neighbour summary** — the average or total of a predictor over the block groups that
  share a border with this one.
  *In code:* `*_nbr` columns; `data_wrangling/neighbourhood.py`.
- **filtered geoid set** — the block groups a fit actually runs on, after dropping those
  with zero or missing population. Spatial checks, CV folds and bias tests all use this
  same set (ADR 0003).
  *In code:* the `geoid`s left after `dataset.build_model_table` / `load_pool`.
- **ranking unit** — the area within which block groups are ranked against each other.
  In the training data this is the city; nationally it is still an open question
  ([concept](concepts/national-within-city-ranking-unit.md)).

## Feature engineering

- **predictor** — an input the model uses to predict crime, measured for every block
  group (e.g. vacancy share, distance to an interstate).
  *In code:* model-form columns listed in a predictor set.
- **predictor functional form** — the version of a raw predictor the model sees. Rule:
  skewed counts and distances are log-compressed; bounded shares stay raw.
  *In code:* `*_MODEL_TRANSFORMS` specs, applied by
  `feature_engineering.transforms.apply_transforms` (`{col}_log`). Raw names persist for
  EDA and imputation (`DEMOGRAPHIC_PREDICTORS`, `MEDIAN_FILL`).
- **engineered feature** — a new predictor derived from raw columns. It may be
  prototyped in an EDA notebook, but enters a model run only once `build_model_table`
  builds it, so every run sees the same column.
  *In code:* a `*_MODEL_TRANSFORMS` spec or a `data_wrangling` builder.
- **screening** — model-free rules that shortlist candidate predictors before any
  model is fit: drop the *weak* (low, unstable correlation with crime), *redundant*
  (duplicates a stronger one), *coverage artifact* (mostly tells cities apart, for a
  known data-collection reason) and *sparse* (almost always zero). The output is a
  reviewed keep/drop table, not an automatic cut (ADR 0010).
  *In code:* `distributions/screening.py`.
- **feature family** — a set of block-group columns built together from one source by one
  set of SQL steps: e.g. the transit or roadway predictors, or the crime counts behind the
  target. Each family is ported, checked and switched over on its own.
  *In code:* the folder `src/features/<family>/` (steps `NN_<step>.sql`), an entry in
  `FEATURE_FAMILIES`, output table `crime_features.bg_<family>`.
- **legacy output** — a feature family's output from today's Python code, stored
  unchanged so the SQL version can be checked against it.
  *In code:* `crime_features.legacy_<family>`, written by `features.data_diff.write_legacy`.
- **data diff** — the column-by-column comparison of a feature family's SQL output with
  its legacy output, within a stated tolerance per column, listing every block group (or
  key) that differs. A family switches to SQL only after it passes (ADR 0015, 0021).
  *In code:* `features.data_diff.diff` / `diff_frames`, `Tolerance`, `DiffReport`.

## Model training

- **weighted score / relative risk** — how crimes are combined into one number. Each
  crime's local rate is divided by its national rate (its *relative risk*), and the
  relative risks are averaged with equal weight, so frequent crimes like larceny don't
  swamp rare ones.
  *In code:* `crime_blockgroup_mapping.scores.compute_weighted_scores`; national rates
  `*_pt_u` from `extract_national_rates`; see `docs/weightage_methodology.md`.
- **`wprop` / `wtotal`** — the two weighted scores the model predicts: property crime
  (burglary, larceny, motor-vehicle theft) and total crime (all 7 primary crimes).
  *In code:* `category="wprop"` / `"wtotal"`; rate columns `wprop_rate` / `wtotal_rate`.
- **prediction target** — what the model is trained to predict: `log1p` of a block
  group's weighted crime rate per 1,000 residents. The reported model fits it pooled
  across cities, with the lagged agency anchor carrying each city's level. A per-city
  z-scored form ranks within city only (ADR 0003 Update, ADR 0007). Block groups with zero
  or missing population are dropped. `crime_rate` and `log(count+1)` were earlier targets
  and remain only as comparators.
  *In code:* `dataset.make_target`, `mode="lograte"` (pooled) or
  `"lograte_within_city"` (z-scored).
- **exposure** — the population at risk: a populous block group has more crimes simply
  because it has more people. Handled by predicting a rate per 1,000 residents.
  *In code:* the rate denominator (`*_rate` columns).
- **target pool** — the cities a target is trained and tested on: those whose data
  *can* support it (property-only cities can't train `wtotal`) and *did* produce usable
  crime counts (all-zero extracts are excluded with a logged reason). Never hardcode it
  or state it as a count; it grows as cities are added.
  *In code:* `dataset.target_pool(target)`.
- **predictor set** — a named, frozen list of predictors. A `+agency` suffix adds the
  lagged agency anchor. Reporting notebooks refer to sets only by name. The current set
  is `selected_v1` (ADR 0010 Amendment 1).
  *In code:* `PREDICTOR_SETS`; `dataset.predictor_set(name, target)`.
- **candidate set** — an unnamed predictor list tried during selection. It becomes a
  predictor set only by **promotion** (being added to `PREDICTOR_SETS`); losing
  candidates are never promoted.
  *In code:* lists passed to `models/selection.py`.
- **deployable predictor set** — predictors that exist for every block group
  nationally, so the model can score a city we hold no crime data for. Under national
  GTFS, cities without a feed get zero transit values (ADR 0011); the older ACS-transit
  alternative swaps GTFS predictors for commute-by-transit share and zero-vehicle
  households (ADR 0009).
  *In code:* `predictor_set(..., transit="acs")`, `ACS_TRANSIT_PREDICTOR_COLS`.
- **agency anchor** — the lagged agency crime rate added as a predictor (one value per
  city), so the model can set each city's overall level. It never reorders block groups
  within a city (ADR 0007, Model D).
  *In code:* `AGENCY_ANCHOR_COL` (`agency_lag_wprop_log`, `agency_lag_wtotal_log`); the
  `+agency` suffix.
- **target-paired predictors** — matching how predictors are treated to the target
  form: raw predictors with the pooled target; per-city demeaned predictors with the
  z-scored target. Demeaning uses each city's own predictors, so it still works for a
  city the model has never seen (ADR 0003 Update).
  *In code:* `training.run_cv(..., demean_by_city=True)`.
- **leave-one-city-out (LOCO)** — the main test: train on all cities but one, predict
  the one left out, repeat for each city. It answers "how well do we score a city we
  have never seen?". Random splits are not used because neighbouring block groups are
  alike, which makes them look better than they are (ADR 0003;
  [concept](concepts/loco-vs-spatial-block-cv.md)).
  *In code:* `training.run_cv(split="loco")`, `training.run_loco`;
  `tuning.run_loco_parallel`.
- **stratified 80/20 split** — a secondary test: hold out a random 20% of block groups
  from every city. It answers "how well do we fill gaps in a city we know?". It is
  optimistic, and its gap to LOCO shows the value of having seen a city before.
  *In code:* `training.run_cv(split="holdout")`, `training.run_holdout`.
- **estimator** — the fitting algorithm. LightGBM (gradient-boosted trees) is the
  reported model; Ridge, OLS and XGBoost are comparators.
  *In code:* `training.make_estimator`; tuned parameters in `TUNED_GBM_PARAMS`.
- **per-city baseline** — an archived per-city OLS fit, kept to check whether a
  predictor's effect differs between cities. Not a headline output (ADR 0003).
  *In code:* `models/inference.py`.
- **stepwise selection** — adding or removing predictors one at a time, keeping a
  change only if accuracy holds up in most held-out cities (ADR 0010).
  *In code:* `models/selection.py` (`StopRule`, `paired_delta`).
- **selection bias** — the optimism from choosing predictors on the same LOCO folds that
  are later reported. Accepted and disclosed, and kept small by making few selection
  decisions (ADR 0010).
- **experiment log** — the append-only record of every selection and tuning run
  (predictors, estimator, split, settings, code version, metrics), so comparisons
  survive across sessions without refitting.
  *In code:* `regression_modelling/logging/experiments.py`;
  `data/interim/experiments/`.
- **final fit** — the single model trained on every eligible block group in the target
  pool, after LOCO has measured how well the approach works. It is the model that scores
  nationally. It doesn't exist yet; LOCO fits one model per held-out city (ADR 0009).
  *In code:* none yet (gap in `docs/end_to_end_pipeline.md`).

## Evaluation (metrics)

Every number that reaches a deck has exactly one name here. The rule that keeps them
apart: a **skill score** is penalised for getting a city's level wrong; a **correlation**
is not, because it only measures ordering. Both used to be called "R²", which hid the
exact failure the scale case exposed (the incumbent ranks acceptably and levels badly,
ADR 0007).

### Scope words (always say which)

- **within-city** — computed after ranking or demeaning inside each city. About 95% of
  observed variation is within-city (ADR 0007).
- **between-city** — computed on city averages. About 5% of the variation, and the part
  the incumbent already handles well.
- **pooled** — computed over all held-out block groups at once. Dominated by
  within-city scatter, so a pooled number is not a between-city claim.

### Skill scores (penalise a wrong level)

- **`r2_oos`** — out-of-sample R²: the share of variation in held-out block groups the
  predictions explain (1 − SSE/SST), pooled over held-out rows. Falls when predictions
  are shifted up or down.
  *In code:* `metrics.error_stats()["r2_oos"]`; per city in `metrics.city_scores`.
- **`r2_pooled`** — the same pooled score as `r2_oos`, as named in the scorecard, on the
  `log1p` scale. Big cities dominate it, and between-city level counts. One of the two
  headline fit numbers. Unifying the two code names is tracked in #11.
  *In code:* `metrics.scorecard()["r2_pooled"]`.
- **`r2_city`** — the average of each held-out city's own R², every city weighted
  equally. Scores within-city fit only and is the tuning objective (ADR 0010). It is a
  within-city R² (a skill score), not a squared correlation.
  *In code:* `metrics.scorecard()["r2_city"]`.
- **`adj_r2_in`** — in-sample adjusted R² for one fold. A training-side check, never a
  headline.
- **`mae`** — mean absolute error. On the `log1p` weighted-rate scale in the
  block-group work (`02`, `04`); in raw rate units in `03_agency_comparison`. The two
  scales must never be compared.
  *In code:* `metrics.error_stats()["mae"]`.

### Correlations (say "corr", never "R²")

- **`within_corr`** — the average, across cities, of the correlation between predicted
  and observed block-group rates. Answers "does the model order block groups correctly
  inside a city?". Not squared.
- **`within_corr2`** — the same quantity squared, read as within-city variation
  explained.
  *In code:* `metrics.within_corr2_pooled`.
- **`level_r`** — the correlation between predicted and observed *city averages*: does
  the model rank cities correctly? Also called **between-city level**.
  *In code:* `metrics.between_city_level_r`.
- **`pooled_corr2`** — squared correlation over all held-out rows, ignoring city. It is
  the `r2_oos` the model would reach if every city's level were corrected perfectly, so
  the gap to `r2_oos` is the calibration debt.

### Rank capture (the product metric)

- **`recall@N`** — within each city, of the block groups that are truly in the worst N%
  (by observed rate), the share the model also puts in its own worst N%. **Chance = N**:
  a `recall@10` of 0.10 is worthless; 0.40 is 4× chance. Report **`recall@10`** as the
  headline; `recall@25` flatters every model.
  *In code:* `metrics.within_city_recall` (the only recall in the codebase).
- **`called_safe`** — of those truly worst block groups, the share the model places in
  the safer half of its city. The costly miss; lower is better.
  *In code:* `called_safe` column from `within_city_recall` / `scorecard`.

### Scale case

- **between-city vs within-city skill** — the finding that motivates the rebuild: the
  incumbent orders *cities* correctly but ranks *block groups within a city* weakly.
  Measured by splitting the incumbent's error into a between-city and a within-city part
  (`04_bg_comparison`, ADR 0007).

## Outputs

- **incumbent model** — the crime model in production today. It is trained on agency
  totals and scored per block group, and is the benchmark the rebuild must beat.
  *In code:* `models/incumbent.py` (`existing_model_run`).
- **`total_pt_ct`** — the incumbent's predicted weighted *current* total crime rate per
  block group (`ct` = "current", not census tract). Every crime category has a
  `*_pt_ct` column.
  *In code:* returned by `build_bg_crime`; national source
  `block_group_data.sav` keyed by `bg_key`.
- **levelling (post-model reconciliation)** — moving a city's predictions up or down
  together so the city total matches its lagged agency crime. Changes level-sensitive
  scores only, never the ranking within a city
  ([concept](concepts/agency-anchor-vs-post-model-reconciliation.md)).
  *In code:* `models/levelling.py` (`relevel`, methods `ratio` / `loglin`).
- **national index** — the 0–100 score customers see (RiskMeter / Spatial API),
  produced by a display transform (interpolation, national indexing, cap) that assumes
  the model's predictions already carry each city's level (ADR 0007).
  *In code:* outside this repo.
- **model artifact** — the saved final fit plus everything needed to score again without
  refitting: the predictor list, values fitted on training data (e.g. the `_logc`
  centring mean) and the source snapshots used. It doesn't exist yet (ADR 0009).
  *In code:* none yet.

## Compliance

- **regulator-rejected predictor** — a variable a state Department of Insurance (DOI)
  has objected to as a rating factor. **Never a predictor**, and must not return under a
  new name or as a re-derived version. Known cases:
  - **jobs within 1 mile** — total jobs in a 1-mile radius (incumbent national model).
    Treat any **employment or jobs-count measure** as covered: LODES `c000`,
    firmographic employee counts, jobs shares and jobs-based ratios.
  - **Still in use, pending confirmation:** LODES `c000` inside `daytime_pop` (the
    `*_rate_daytime` denominators and the loader's `daytime_pop_floor` = 100 filter).
    These aren't rating factors but use the same data; confirm with compliance before
    either reaches a filed model.
  - Commercial-activity alternatives with no jobs component (commercial land-use share,
    total business counts, structures per resident) need the same review before
    promotion.
- **protected attribute** — a variable such as race or income used **only** to test
  predictors for bias, never as a predictor. Kept in a separate table keyed by `geoid`
  (ADR 0004).
  *In code:* `bias_testing.PROTECTED_ATTRIBUTES`; never in `FEATURE_SOURCES` /
  `PREDICTOR_COLS`.
- **conditional association** — the bias test: does a predictor's link to crime survive
  once a protected attribute is accounted for? Flags predictors for human review; never
  drops them automatically (ADR 0004).
  *In code:* `regression_modelling/bias_testing/`.
- **data licensing** — only public-domain or attribution-only sources. No OpenStreetMap,
  Overture or other ODbL (share-alike) data.

## Terms to avoid

Aliases that are **always** wrong for the term. `lint_glossary.py` reads only the
backticked text in **Avoid**. Context-dependent words belong in the definitions above, not
here. When renaming a term, move the old name into **Avoid**; don't delete it.

| Term | Avoid | Code | Source |
|---|---|---|---|
| `within_corr2` | `within_R2`, `corr2` | `metrics.within_corr2_pooled` | Metric vocabulary (retired names) |
| spatial lag | `6-year lag`, `6-year lags`, `6-yr lag`, `6-yr lags`, `six-year lag`, `6 years earlier` | `*_lag6` | `docs/features/property_distress.md` §2 |
