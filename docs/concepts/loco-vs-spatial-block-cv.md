# LOCO vs spatial block CV

- **Status:** Answered (LOCO) · **Last updated:** 2026-12-02 · **Issues:** #18

## Question

Should the model be evaluated by leaving out whole cities (leave-one-city-out, LOCO), or
by leaving out spatial blocks of block groups inside cities (spatial block CV)?

## Why it matters

The evaluation protocol decides what the headline numbers (`r2_pooled`, `r2_city`,
`recall@10`) mean. Each protocol answers a different question, so switching would change
the product claim, not just the numbers.

## Options considered

### Random k-fold — rejected

Neighbouring block groups are alike (spatial autocorrelation, the thing Moran's I
measures). A random fold puts a block group in test while its neighbours sit in train,
so the score is inflated. The `*_lag6` and `*_nbr` predictors make this worse: they are
built *from* neighbours, so a test block group's predictors already summarise its
training neighbours (ADR 0003).

### LOCO — current

Train on every city but one, predict the held-out city, repeat. It answers "how well do
we score a city we have never seen?", which is the deployment case: the product scores
cities with no incident data. It avoids spatial leakage because no neighbour of a test
block group is in training. Costs: with few cities, each fold estimates between-city
level from few points, and a single unusual city (New York is ~30% of rows) can move
pooled scores (ADR 0010 Amendment 1).

*In code:* `training.run_cv(split="loco")`; `tuning.run_loco_parallel`.

### Stratified 80/20 — secondary

A random 20% of block groups from every city. It answers "how well do we fill gaps in a
city we know?". Spatially leaky by design, so it is optimistic; its gap to LOCO is
reported as the value of having seen a city (ADR 0003 Update).

### Spatial block CV — not adopted

Split each city into contiguous blocks and hold out one block at a time, training on the
rest of that city and all other cities. It answers "how well do we score an unseen
*neighbourhood* in a city we have seen?" — weaker than LOCO's unseen-city claim, but more
honest than the stratified 80/20 for that question.

How it could be structured:

- **Blocks.** Grid tiles over each city, or clusters of block-group centres (e.g.
  k-means), or existing units such as census tracts. Blocks should be larger than the
  range of residual spatial autocorrelation (check with Moran's I by distance).
- **Buffer.** Drop training block groups within a buffer of the test block, at least as
  wide as the neighbour radius the spatial predictors use (6 nearest neighbours for
  `*_lag6`, adjacent block groups for `*_nbr`), so test predictors don't summarise
  training rows.
- **City level.** The held-out block's city is in training, so its level is known —
  like the 80/20 split. City-constant predictors (the agency anchor) carry no new
  information here.
- **Plumbing.** `training.run_cv` accepts a `folds=` generator (ADR 0008 §5), so this is
  one new fold generator; every metric reads the resulting `FoldRun` unchanged.

## Current answer

LOCO stays the headline protocol (ADR 0003), with stratified 80/20 as the reported
optimistic comparison. ADR 0008 §5 made spatially blocked folds *possible* but explicitly
did not approve them: adopting one as a headline would amend ADR 0003 and needs its own
decision.

## Decision link

[ADR 0003](../decisions/0003-regression-reframe-pooled-grouped-cv.md);
[ADR 0008 §5](../decisions/0008-modelling-module-boundaries.md).

## Open points

- Spatial block CV could replace the stratified 80/20 as the "seen city" number, since it
  removes the spatial leakage that makes 80/20 optimistic. Not yet tried.
- Block size and buffer width need a residual-autocorrelation check first.
- Leave-k-cities-out (ADR 0003) is a cheaper variance check on LOCO itself as the pool
  grows.
