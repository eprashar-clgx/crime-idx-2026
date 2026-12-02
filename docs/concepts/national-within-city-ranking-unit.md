# National within-city ranking unit

- **Status:** Open · **Last updated:** 2026-12-02 · **Issues:** #9, #13, #18

## Question

The model and its headline metrics rank block groups *within a city*. Outside the
training cities, which area plays the role of "city"?

## Why it matters

- **Metrics and product claim.** `recall@10`, `called_safe`, `r2_city` and within-city
  Spearman are all computed within a city. A national product needs the same unit to
  make the same claim.
- **City-relative features.** Within-city percentile features (#9) and per-city
  demeaning (`demean_by_city`) need a grouping at scoring time. #9 is parked until this
  is chosen.
- **Levelling.** The agency anchor and reconciliation set one level per unit, so the
  ranking unit and the levelling unit should line up (see
  [agency anchor vs post-model reconciliation](agency-anchor-vs-post-model-reconciliation.md)).

In training, a city is the Census place boundary: a block group belongs to a city when
its centre is inside the place polygon (`crime_blockgroup_mapping.boundaries`).

## Options considered

### A — Census place

Same definition as training. But many block groups lie outside any incorporated place
(unincorporated and rural areas), so it doesn't cover every block group without a
fallback.

### B — UCR agency jurisdiction

Matches the source of the agency anchor, so ranking and levelling share one unit.
County sheriffs cover unincorporated areas, which helps coverage. Needs a block group →
agency mapping nationally, and agencies overlap or change.

### C — CBSA (metro area)

Covers urban areas consistently. Much larger than a city, so "worst 10%" means something
different (a whole metro, mixing city and suburbs); rural block groups outside any CBSA
still need a fallback.

### D — County

Covers every block group, with stable boundaries. Mixes very different places in large
counties, and doesn't match the training unit.

## Current answer

None. The choice is open and blocks #9; #13 lists it as an open question for the
production plan.

## Decision link

None yet.

## Open points

- Which unit customers expect a "within-city" rank to mean.
- Whether to use a primary unit with a fallback (e.g. place, else agency, else county)
  and how to report metrics for each.
- Which block groups enter the ranking population: all block groups in the unit, or only
  those the model scores (#9).
