# Decision log

Every decision this repo makes is recorded here: one numbered file per decision, plus
one row in the log below. A decision made during an issue gets its own record on that
issue's branch. Records are dated and keep the names that were current when they were
written, so the glossary linter skips this folder.

Longer explorations that lead up to a decision live in [`docs/concepts/`](../concepts/).

## Status values

- **Proposed** — written down, not yet agreed.
- **Accepted** — in force. If later records replace part of it, the replaced parts are
  named in its header and in **Superseded by** below.
- **Superseded** — fully replaced; follow **Superseded by**.
- **Revisit** — its own trigger has fired or its premise has changed; it still stands
  until a new record replaces it.

## Log

| # | Decision | Status | Date | Superseded by | Issue |
|---|---|---|---|---|---|
| [0001](0001-task-oriented-module-restructure.md) | Task-oriented module restructure | Accepted | 2026-08-12 | 0003 (parts: no train/test split, `log(count+1)` target) | — |
| [0002](0002-gtfs-transit-ingestion.md) | GTFS transit predictors: ingestion architecture | Accepted | 2026-08-20 | 0018 (part: feeds read from local zips) | — |
| [0003](0003-regression-reframe-pooled-grouped-cv.md) | Regression reframe: pooled grouped CV, archived per-city baseline | Accepted | 2026-08-27 | 0007, 0010 (parts: `crime_rate` target, OLS framing) | — |
| [0004](0004-bias-testing-architecture.md) | Bias testing: separate protected-attribute table, conditional association | Accepted | 2026-08-27 | — | — |
| [0005](0005-promote-weighted-score-to-foundation.md) | Promote weighted-score math into the shared foundation | Accepted | 2026-08-27 | — | — |
| [0006](0006-log-scale-population-ring-predictor.md) | Log-scale the `pop_est_5mile` predictor | Accepted | 2026-09-10 | — | — |
| [0007](0007-bg-target-and-cross-city-level-strategy.md) | Block-group target and the cross-city level strategy | Accepted | 2026-09-24 | — | — |
| [0008](0008-modelling-module-boundaries.md) | Module boundaries for the modelling work | Accepted | 2026-09-23 | — | — |
| [0009](0009-deployment-artifacts-deferred.md) | Deployment artifacts deferred, with an explicit trigger | Revisit | 2026-09-23 | — | #29 |
| [0010](0010-predictor-selection-protocol.md) | Predictor selection protocol; `selected_v1` promoted (Amendment 1) | Accepted | 2026-09-30 | — | — |
| [0011](0011-national-gtfs-transit-coverage.md) | National GTFS: cities without a feed get `has_transit = 0` | Accepted | 2026-11-17 | — | #13 |
| [0012](0012-issue-worktree-pr-workflow.md) | Issue → worktree → PR → squash-merge workflow | Accepted | 2026-11-17 | — | #10 |
| [0013](0013-decision-log-glossary-concepts.md) | Decision log, glossary and concept docs; descriptive doc names | Accepted | 2026-12-02 | — | #18 |
| [0014](0014-ingestion-package-for-source-loaders.md) | One `ingestion` package for source → GCS → BigQuery loaders (amends 0001) | Accepted | 2026-12-07 | — | #30 |
| [0015](0015-feature-work-in-sql.md) | All feature work in BigQuery SQL; Python only for parsing, reprojection, fitted values and the model | Accepted | 2026-12-08 | — | #34 |
| [0016](0016-roadway-bigquery-raw-and-analysis-tables.md) | Roadway data in BigQuery: raw tables plus SQL-built analysis tables | Accepted | 2026-12-08 | — | #28 |
| [0017](0017-orchestrator-review-before-asking-user.md) | Orchestrator review before an issue session asks the user (amends 0012) | Accepted | 2026-12-08 | — | #37 |
| [0018](0018-transit-gtfs-bigquery-tables.md) | GTFS feeds in BigQuery: raw `transit.gtfs_*` tables, one copy per city (amends 0002) | Accepted | 2026-12-08 | — | #27 |
| [0019](0019-city-crime-bigquery-layout.md) | City crime in BigQuery: raw tables, config tables and naming | Accepted | 2026-12-08 | — | #26 |
| [0020](0020-cartographic-boundaries-bigquery.md) | Cartographic block groups and places in BigQuery (`crime_boundaries`) | Accepted | 2026-12-08 | — | #45 |
| [0021](0021-feature-sql-package-and-crime-features-dataset.md) | Feature SQL in `src/features/`, run per feature family into `crime_features`; Python feature code frozen | Accepted | 2026-12-08 | — | #46 |
| [0022](0022-in-city-block-group-label-in-sql.md) | In-city block-group label built in SQL (`crime_features.stg_city_bgs`, family `city`) | Accepted | 2026-12-23 | — | #54 |
| [0023](0023-transit-features-in-sql.md) | Transit features built in SQL (`crime_features.bg_transit`); tolerances and quirks kept | Accepted | 2026-12-30 | — | #47 |
| [0024](0024-roadway-features-in-sql.md) | Roadway features built in SQL (`crime_features.bg_roadway`); a point on a block-group line keeps today's rule | Accepted | 2026-12-30 | — | #48 |
| [0025](0025-crime-counts-in-sql.md) | Crime cleaning and block-group counts in SQL (family `crime`), the model's default; edge differences accepted | Accepted | 2026-12-30 | — | #49 |
| [0026](0026-bigquery-table-log.md) | Every BigQuery table is logged in `docs/bigquery_table_log.md`; updating it is part of every PR | Accepted | 2026-12-30 | — | #62 |
| [0027](0027-measure-before-deciding.md) | Measure before deciding: options carry their measured size and model effect (amends 0017) | Accepted | 2026-12-30 | — | #64 |
| [0030](0030-pipeline-status-and-slim-architecture.md) | Pipeline diagram shows build status and is updated in every PR; `architecture.md` keeps only the code map | Accepted | 2026-12-30 | — | #70 |

The current predictor set, `selected_v1`, is recorded in ADR 0010 Amendment 1 and has no
separate record.

## Templates

Use the **full** form for decisions that change a module, a metric, a target, the
evaluation protocol, a data source or a compliance rule. Use the **lightweight** form for
small decisions: a naming choice, a workflow rule, a default.

File name: `NNNN-short-descriptive-title.md`, numbered after the last row above. Add the
row to the log in the same commit.

### Full

```markdown
# ADR NNNN — Title

- **Status:** Proposed | Accepted | Superseded | Revisit
- **Date:** YYYY-MM-DD
- **Issue:** #N
- **Related:** other records, concept docs, files

## Context

What forced the decision, and the facts that shaped it.

## Evidence

What was measured (block groups changed, size of the change, model effect), on which cities,
and what wasn't measured. Or "judgement call", with the reason.

## Decision

What we will do. Name columns, functions and files exactly.

## Consequences

What changes, what it costs, and what would make us revisit it.
```

### Lightweight

```markdown
# ADR NNNN — Title

- **Status:** Accepted · **Date:** YYYY-MM-DD · **Issue:** #N

**Decision:** one or two sentences.

**Why:** one or two sentences.

**Evidence:** what was measured, or "judgement call".
```

When a record is replaced, don't delete it: set its status, name what replaced it in the
header, and update **Superseded by** in the log.
