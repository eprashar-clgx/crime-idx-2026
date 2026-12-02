# Missing GTFS feed vs no transit

- **Status:** Open (interim answer in ADR 0011) · **Last updated:** 2026-12-02 ·
  **Issues:** #13, #18

## Question

Under national GTFS, how should the model tell a block group with **no transit** apart
from one in a city whose **feed we don't have**?

## Why it matters

ADR 0011 gives cities without a feed `transit_has_transit = 0` and zero/null transit
predictors. That is the same encoding as a block group in a feed city that has no stop,
so the model reads "we have no data" as "there is no transit". Transit predictors are in
`selected_v1`, so the error would shift scores in exactly the cities we know least about.

A related fact: every city in the training data has a feed (`TRANSIT_FEEDS` covers all
of `CITIES`). The model has only ever seen `transit_has_transit = 0` for individual
stopless block groups inside served cities, never for a whole city.

## Options considered

### A — Zero-fill (current, ADR 0011)

No-feed cities look like cities with no stops. Simple, and needs no new data. Biased
wherever a city has transit but no ingested feed; the size of the bias is unknown.

### B — Maximise feed coverage

Audit which places lack a feed and ingest more feeds (e.g. from the Mobility Database
that `TRANSIT_FEEDS` already uses). Shrinks the problem rather than solving it; a
feed-coverage audit is already a line item in the production plan (#13).

### C — Feed-availability indicator

Add a column saying whether the block group's area has an ingested feed. Honest, but the
model cannot learn from it: every training city has a feed, so the indicator is constant
during training.

### D — Missing instead of zero

Leave transit predictors null for no-feed cities and let LightGBM handle missing values.
Same problem as C: training has no such nulls, so the trees send them down an arbitrary
default branch.

### E — Simulated feed dropout in training

Blank the transit predictors for some training cities (or folds) so the model learns how
to score without them, combined with C or D. Makes C/D learnable; costs some accuracy in
feed cities and needs a LOCO check.

### F — ACS transit fallback

For no-feed cities, use ACS commute-by-transit share and zero-vehicle households
(`ACS_TRANSIT_PREDICTOR_COLS`, ADR 0009) — either as a second model or to impute the GTFS
predictors. ADR 0011 dropped the ACS-vs-GTFS experiment, so this would reopen it.

## Current answer

Zero-fill (A), with a feed-coverage audit (B) planned in #13. No option for telling the
two cases apart has been chosen.

## Decision link

[ADR 0011](../decisions/0011-national-gtfs-transit-coverage.md).

## Open points

- How many block groups nationally sit in places with transit but no ingested feed?
  The audit in #13 answers this and decides whether C–F are worth the effort.
- If E is tried, report LOCO for feed cities and for simulated no-feed cities separately.
