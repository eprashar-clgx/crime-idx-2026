# Agency anchor vs post-model reconciliation

- **Status:** Open · **Last updated:** 2026-12-02 · **Issues:** #13, #18, #24

## Question

How should each city's overall crime level be set: by feeding the lagged agency crime
rate to the model as a predictor (the **agency anchor**), or by rescaling block-group
predictions after the model so they match agency totals (**post-model reconciliation**,
also called levelling)?

## Why it matters

The national index (RiskMeter / Spatial API) assumes predictions already carry each
city's level (ADR 0007). Level drives the level-sensitive scores (`r2_pooled`, `mae`)
and what a customer sees when comparing two cities. The anchor levels some cities
poorly; cities named in the issue notes include Las Vegas, Milwaukee, Atlanta,
Sacramento, Houston, Chicago and DC.

## Options considered

### A — Agency anchor as a predictor (current)

The `+agency` suffix adds the lagged agency rate (`AGENCY_ANCHOR_COL`) as one more
predictor; `02_regression_prediction` reports `selected_v1+agency`. The model learns how
much to trust it.

- For: one model, no extra step; the model can learn that the anchor is
  less reliable in some cities.
- Against: the model's use of the anchor is learned from a small number of cities, and
  in tree models a city-constant column can interact with other predictors, so it is
  not guaranteed to leave within-city ranking alone. ADR 0007 describes the anchor as
  kept *out of* the within-city ranking model and applied only as a level input; using
  it as a predictor departs from that wording.

### B — Post-model reconciliation (built, not adopted)

Fit the model without the anchor, then move each held-out city's predictions up or down
together toward its agency rate, using a mapping learned on the other cities
(`levelling.relevel`, methods `ratio` / `loglin`, optional blend `weight`; `oracle` is
the ceiling).

- For: within-city ranking (Spearman, `recall@10`) is unchanged by construction; level
  is explicit and auditable per city.
- Against: our block-group total is not the agency total 1:1 (the anchor year precedes
  the target year; some incidents are lost in geocoding; agency and city boundaries can
  differ), so the mapping must be learned and can be wrong for a given city.

### C — Both

Anchor in the model, then reconcile the residual level gap. More moving parts; only
worth it if each fixes different cities.

### Shared requirement

Both need every scored place mapped to a UCR agency, with a fallback when the agency
doesn't report for the lag year (#13).

## Current answer

A is what notebook 02 reports. B exists in `models/levelling.py` but has not been adopted
as the production path. No decision record chooses between them.

## Decision link

[ADR 0007](../decisions/0007-bg-target-and-cross-city-level-strategy.md) (chooses the
observed lagged agency anchor as the leveller, Model D). Choosing A vs B needs its own
record.

## Open points

- Why the anchor misses in the cities above: boundary mismatch, agency reporting gaps,
  or geocoding loss. Not yet checked city by city.
- Compare A and B per city on level-sensitive scores, with within-city ranking held
  fixed.
- Whether ADR 0007 should be marked Revisit, given that A uses the anchor as a predictor (#24).
