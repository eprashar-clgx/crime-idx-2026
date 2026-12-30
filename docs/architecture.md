# Architecture — crime-idx-2026

Where the code lives, which module may import which, and the design principles. Kept short on
purpose; everything else has its own home:

| For | See |
|---|---|
| Data flow, sources, and what is built | [`end_to_end_pipeline.md`](end_to_end_pipeline.md) |
| How a module works | its docstring |
| Terms and metrics | [`glossary.md`](glossary.md) |
| Why it is this way | [`decisions/`](decisions/README.md) |
| BigQuery tables | [`bigquery_table_log.md`](bigquery_table_log.md) |
| Local data folders | [`data/README.md`](../data/README.md) |

`tests/test_architecture_map.py` fails if a package or a `models/` file is missing below.

## Module map

```
src/
  crime_blockgroup_mapping/   # SHARED FOUNDATION: cities, crime taxonomy, BG crime counts and rates
    boundaries.py             #   city polygon, block groups, in-city label (frozen)
    crime.py                  #   clean incidents, join to BGs, map categories, count (frozen)
    rates.py                  #   population, LODES denominator, rates per 1,000 (frozen)
    scores.py                 #   weighted scores and relative risk, ADR 0005 (frozen)
    plots.py                  #   shared map and plot helpers
  ingestion/                  # LAYER: source -> GCS -> BigQuery (ADR 0014)
    constants.py              #   INGEST_SOURCES: publisher, cadence, tables, snapshot
    bigquery.py               #   shared client and rerunnable loads
    <source>/                 #   one per source: load.py, optional download.py and sql/
  features/                   # LAYER: feature SQL -> crime_features (ADR 0015, 0021)
    constants.py              #   FEATURE_FAMILIES and the SQL placeholders
    runner.py                 #   python -m features <family>
    data_diff.py · tables.py  #   legacy_<family> vs bg_<family>; table names and reader
    <family>/NN_<step>.sql    #   one folder per feature family, run in NN order
  regression_modelling/       # TASK: the POC crime-risk model
    constants.py              #   FEATURE_SOURCES, *_MODEL_TRANSFORMS, named predictor sets
    data_wrangling/           #   source pulls, feature assembly, model table; sql/{build,pull,explore}/
                              #   (transit/ and roadway/ are frozen)
    feature_engineering/      #   model-form transforms ({col}_log, transit hurdle)
    distributions/            #   counts, correlations, VIF, store EDA, predictor screening
    models/                   #   see below
    bias_testing/             #   predictors vs protected attributes (ADR 0004)
    logging/                  #   experiment log (ADR 0010)
  carrier_eval/               # SIDE-QUEST: the incumbent model vs carrier claims data
notebooks/                    # drivers, mirroring the module tree
scripts/                      # checks and one-off comparisons
data/                         # raw -> interim -> processed
```

**Frozen** Python is being ported to SQL. Don't edit it; change the SQL in `src/features/`
(ADR 0021).

### `regression_modelling/models/`

One question per file (ADR 0008):

| File | Question it answers |
|---|---|
| `dataset.py` | What are we modelling? City pools (`target_pool`), the target, predictor sets |
| `training.py` | How well does it score an unseen city? Fold protocols, estimators, `run_cv` |
| `results.py` | What does a run return? `FoldRun`, shared by `training` and everything that reads a run |
| `metrics.py` | How good is a run? |
| `selection.py` | Which predictors earn their place? (ADR 0010) |
| `tuning.py` | Which hyperparameters? Also the fast LOCO, `run_loco_parallel` |
| `diagnostics.py` | Why does it fit, or not? Per-city fit, permutation importance, SHAP |
| `attribution.py` | Which feature families work, and in which cities? |
| `levelling.py` | How do we move each city to its agency's crime level? |
| `inference.py` | What does the fitted relationship say? OLS coefficients, Moran's I |
| `incumbent.py` | How does the deployed model score, as a `FoldRun`? |
| `agency_comparison.py` | How do our predictors compare at agency level? |
| `figures.py` | Report figures |

## Import rules

```
crime_blockgroup_mapping  <-  ingestion  <-  features  <-  tasks (regression_modelling, carrier_eval)
```

- Each module may import the ones to its left, never the ones to its right.
- Tasks never import each other.
- `models/metrics.py` never imports `training`; both read `results`.

## Design principles

- **One folder per task, named for what it does.** No `core`, `utils` or `prediction`.
- **`config.py` holds paths only.** Constants, dataclasses and registries live in each
  module's own `constants.py`.
- **Registries, not scattered code.** Sources, families and predictors are declared as data
  (`INGEST_SOURCES`, `FEATURE_FAMILIES`, `FEATURE_SOURCES`) and handled by one generic
  function each.
- **Feature work is SQL** once a source is in BigQuery (ADR 0015).
- **Notebooks are drivers.** Reusable logic goes in `src/`.
- **Slow pulls are cached** as Parquet under `data/interim`; `refresh=False` by default.
- **One join key.** Normalise to a 12-character `geoid` before any merge.
- **Deletion test.** If removing a module loses no capability, delete it.
