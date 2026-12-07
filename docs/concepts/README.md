# Concepts

Write-ups of long conceptual discussions: a question that took more than a quick chat
to think through, with the options weighed. A concept usually ends in a decision, which
is then recorded in [`docs/decisions/`](../decisions/README.md); the concept doc keeps
the reasoning and the options that lost.

Add or update a concept doc when an issue reopens one of these questions or raises a new
one. File names describe the question (e.g. `loco-vs-spatial-block-cv.md`).

## Index

| Concept | Current answer | Decision |
|---|---|---|
| [LOCO vs spatial block CV](loco-vs-spatial-block-cv.md) | LOCO stays the headline | ADR 0003, ADR 0008 §5 |
| [Missing GTFS feed vs no transit](missing-gtfs-feed-vs-no-transit.md) | Zero-fill; coverage audit planned | ADR 0011 |
| [Agency anchor vs post-model reconciliation](agency-anchor-vs-post-model-reconciliation.md) | Anchor as a predictor; levelling built, not adopted | ADR 0007 |
| [National within-city ranking unit](national-within-city-ranking-unit.md) | Open; blocks #9 | — |
| [Organising `src/` by pipeline stage](pipeline-stage-package-layout.md) | Open; task layout plus the ingestion layer for now | ADR 0014 (ingestion only) |

## Template

```markdown
# Concept title

- **Status:** Open | Answered · **Last updated:** YYYY-MM-DD · **Issues:** #N

## Question

One or two sentences.

## Why it matters

What depends on the answer: a metric, a product claim, a blocked issue.

## Options considered

### Option A — name
What it is, what it tests or costs, and why it would or wouldn't work here.

## Current answer

What we do today, and how sure we are.

## Decision link

The record in `docs/decisions/` that settles it, or "none yet".

## Open points

What would change the answer, and what still needs checking.
```
