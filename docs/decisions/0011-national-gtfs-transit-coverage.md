# ADR 0011 — National GTFS: cities without a feed get `has_transit = 0`

- **Status:** Accepted
- **Date:** 2026-11-17
- **Issue:** #13
- **Related:** ADR 0002 (GTFS ingestion), ADR 0009 (deployable predictor set),
  [concept: missing GTFS](../concepts/missing-gtfs-feed-vs-no-transit.md)

## Context

The transit predictors come from GTFS feeds that are ingested city by city
(`TRANSIT_FEEDS` in `regression_modelling/constants.py`). ADR 0009 noted that a model
built on them cannot score a city whose feed was never ingested, and planned to measure an
ACS-based alternative (`ACS_TRANSIT_PREDICTOR_COLS`) against the GTFS set. Scoping the
national production run (#13) needed a plan that works for every block group.

## Decision

Plan for **national GTFS**, with no ACS-vs-GTFS experiment:

- Block groups in a city with a GTFS feed get the GTFS transit predictors
  (`TRANSIT_MODEL_PREDICTORS`).
- Block groups in a city without a feed get `transit_has_transit = 0` and zero/null for
  the other transit predictors.

Roadway predictors are built nationally from TIGER.

## Consequences

- ADR 0009's step "measure the deployable variant" (ACS transit through the LOCO ladder)
  is not pursued. `predictor_set(..., transit="acs")` stays in code but is not on the
  production path.
- **"No feed" and "no transit" look the same to the model.** A block group in a city with
  buses but no ingested feed reads as having no transit. A feed-coverage audit is a line
  item in the production plan (#13); the options for telling the two apart are in the
  concept doc above.
