# Organising `src/` by pipeline stage

- **Status:** Answered (Option C, ADR 0021) · **Last updated:** 2026-12-08 · **Issues:** #29, #30, #46

## Question

Should `src/` be reorganised around pipeline stages (ingestion, target, features, model,
outputs) instead of the statistical tasks that ADR 0001 set up?

## Why it matters

The SDAP team will take over a pipeline, not a set of research tasks. Today the stages
are spread across packages:

- the foundation `crime_blockgroup_mapping` builds the **target** (block-group crime
  rates) and holds the city registry;
- `regression_modelling/data_wrangling` builds the **features** (SQL and Python);
- `regression_modelling/models` does the **training**;
- the **outputs** stage doesn't exist yet.

ADR 0014 already pulled **ingestion** out into its own package. A clearer stage layout
would make the handoff easier to read. A large move costs every notebook and import a
rewrite, while the loader and SQL feature work is in flight.

## Options considered

### Option A — keep the task layout plus the ingestion layer (today)
No moves. Stages are documented in `docs/architecture.md` and the pipeline diagram (#29)
rather than in folder names. Cheapest, but the handoff reader has to map tasks to stages.

### Option B — rename to stages
For example:
- `crime_blockgroup_mapping` becomes `target`, plus the shared registries;
- `regression_modelling/data_wrangling` and `feature_engineering` become `features`;
- `regression_modelling/models` becomes `modelling`;
- a new `outputs` package.

This is clear for the handoff. Every import and notebook changes, and `carrier_eval` and
`bias_testing` need a home.

### Option C — move only what the handoff needs
Once the SQL feature-engineering issue moves feature logic into SQL, give that SQL its own
top-level home (e.g. `sql/features/`), next to `ingestion`. The research code stays where
it is. The handoff surface becomes `ingestion` + feature SQL + training/prediction entry
points.

## Current answer

**Option C, chosen** ([ADR 0021](../decisions/0021-feature-sql-package-and-crime-features-dataset.md)).
The research code stays where it is. #29's target diagram
([`end_to_end_pipeline.md`](../end_to_end_pipeline.md)) puts the handoff surface at
ingestion (ADR 0014), feature SQL (ADR 0015) and training and scoring entry points. Feature
SQL lives in a top-level `src/features/` package (`features/<family>/NN_<step>.sql` plus a
runner) writing to the `crime_features` dataset, set up by #46. No wider rename (Option B).

## Decision link

[ADR 0014](../decisions/0014-ingestion-package-for-source-loaders.md) (ingestion);
[ADR 0021](../decisions/0021-feature-sql-package-and-crime-features-dataset.md) (feature SQL).

## Open points

- Which code exactly does SDAP take over? The language per step is in
  [`end_to_end_pipeline.md`](../end_to_end_pipeline.md#language-per-step); effort is in #13.
- Where do training and prediction entry points live for a scheduled run? (ADR 0009, which
  is set to Revisit; listed as a gap in `end_to_end_pipeline.md`)
