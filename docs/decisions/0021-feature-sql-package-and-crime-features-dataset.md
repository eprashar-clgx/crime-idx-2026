# ADR 0021 — Feature SQL in `src/features/`, run per feature family into `crime_features`

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #46 (decisions taken with the user under #33)
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion layer);
  [ADR 0015](0015-feature-work-in-sql.md) (feature work in SQL; left "where the SQL lives
  and how it is run" to #33);
  concept [Organising `src/` by pipeline stage](../concepts/pipeline-stage-package-layout.md)
  (Option C); issues #33, #47–#52

## Context

ADR 0015 moves all feature work into BigQuery SQL but left three questions to #33: where
the SQL lives, how it is run and ordered, and what the tables are called. Today's build
SQL lives under `regression_modelling/data_wrangling/sql/build/`, is run by hand and writes
to a personal dataset (`work_eprashar`). The per-family ports (#47–#50) need one home and
one runner before they start, and each must show that its SQL matches today's Python.

## Decision

**A top-level `src/features/` package** (concept doc Option C), next to `ingestion`:

- **Layout:** one folder per **feature family**, `features/<family>/NN_<step>.sql`. Plain
  SQL files; no Dataform or dbt (deferred to the SDAP handoff, #29).
- **Ordering:** steps within a family run in their `NN_` order; the file names are the only
  step list. `features.constants.FEATURE_FAMILIES` registers each family and the families
  it depends on (`depends_on`); `python -m features <family> --with-deps` runs those first.
- **Runner:** `python -m features <family> [--with-deps] [--dry-run] [--set key=value]`.
  It fills `{placeholders}` with `str.format` from `SQL_DEFAULTS` (projects and datasets,
  including the `crime_boundaries` polygon tables); an unknown placeholder is an error, and
  literal braces are written `{{ }}`. It runs on the shared `ingestion.bigquery` client.
- **Dataset and names:** everything lands in `crime_features` (project
  `clgx-gis-app-dev-06e3`, `US`):
  - `stg_<family>_<step>`: cleaned or intermediate tables;
  - `bg_<family>`: the family's block-group features, keyed on `geoid`;
  - `legacy_<family>`: the legacy output (today's Python) for the data diff.
- **Data diff** (often called reconciliation in data migrations):
  `features.data_diff.write_legacy(family, df)` stores the Python output as the family's
  legacy output (the caller runs the Python builder, so `features` never imports a task);
  `diff(family, key, tolerances)` compares `legacy_<family>` with `bg_<family>`
  column by column with a per-column tolerance, on one key column or several, and lists
  every key that differs.
- **Backend switch:** `FeatureSource.backend = "features"` (location = family) makes
  `pull_source` read `crime_features.bg_<family>`. Each port flips its family when it
  passes its data diff.
- **Frozen Python:** a module whose logic has an open port issue is marked frozen in its
  module docstring (`FROZEN (ADR 0021)`, pointing to that issue) and is not edited; changes
  go into the SQL. A module is marked frozen when its port sub-issue is created, or at the
  latest in the PR that adds that port's first SQL step. Frozen code is deleted only
  after the final model-level LOCO check (#51). Frozen now: `data_wrangling/transit/`
  (#47), `data_wrangling/roadway/` (#48), and the foundation's `crime.py` (#49), `rates.py`
  and `scores.py` (#50). Not yet frozen, because their port sub-issues don't exist yet:
  `neighbourhood.py`, the ACS and Census builders in `features.py` (waiting on #21) and
  `feature_engineering/transforms.py`. Never frozen: `assemble_features` and `dataset.py`
  (`build_model_table`), which assemble the model table.
- **Import rules:** foundation ← `ingestion` ← `features` ← tasks. `features` imports only
  `ingestion` and the foundation.

## Consequences

- The existing `sql/build/` files and `work_eprashar` tables stay as they are; only ported
  families move to `crime_features`.
- The crime target (#49, #50) is not a `FEATURE_SOURCES` entry, so its backend switch is
  added by those issues, not here.
- `str.format` also fills placeholders inside SQL comments, so comments must double their
  braces too.
- Each port issue edits `FEATURE_FAMILIES` and `FEATURE_SOURCES`; parallel ports rebase
  before merging.
- The polygons are the cartographic `crime_boundaries.cb_bg_2025` and `cb_place_2024`
  tables (#45); a switch to TIGER/Line is measured in #52.
