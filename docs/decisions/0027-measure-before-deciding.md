# ADR 0027 — Measure before deciding

- **Status:** Accepted · **Date:** 2026-12-30 · **Issue:** #64 · **Amends:** 0017

**Decision:** A choice between rules, definitions, sources or fixes reaches the user only with
its measured size: how many block groups each option changes, by how much, and whether the
model changes (paired LOCO, read with ADR 0010's tolerance). The measuring stops as soon as the
answer can't change the choice. Anything not measured is named as such, never shown as zero.

- The `design-study` skill holds the short decision check and the full study design for bigger questions.
- The `verify-claims` skill says where each kind of fact is checked in this repo.
- The orchestrator asks for the numbers when a proposal lacks them.
- New decision records carry an **Evidence** line; "judgement call" is a valid entry.

Domain rules (jobs predictors, protected attributes, ODbL data) are not open to this trade-off.

**Why:** #48 asked the user to choose how to count street intersections on block-group and
county lines without saying how many block groups each rule affects, and the orchestrator's
review of its plan didn't ask.

**Evidence:** tried on #48's questions. Splitting or reassigning shared intersections changes 89–98%
of block groups, fixing the county-line quirks 1–2%, and no option moves city-mean r² by 0.005 on either target.
The table is in the `design-study` skill. Whether the rule leads to better decisions is a judgement call.
