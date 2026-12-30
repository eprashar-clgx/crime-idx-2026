# ADR 0030 — The pipeline diagram shows build status; `architecture.md` keeps only the code map

- **Status:** Accepted · **Date:** 2026-12-30 · **Issue:** #70
- **Related:** [ADR 0026](0026-bigquery-table-log.md), [ADR 0021](0021-feature-sql-package-and-crime-features-dataset.md);
  `docs/end_to_end_pipeline.md`, `docs/architecture.md`, `scripts/pipeline_status.py`

**Decision:**

- `docs/end_to_end_pipeline.md` has one diagram, the target pipeline, coloured by status:
  green = done, yellow = in progress or partly built, red = not started, grey = outside
  source. Each box also says its status in words and names its issue.
- Updating it is part of every PR. `scripts/pipeline_status.py` compares each box with GitHub
  issues and issue branches. The PR author fixes whatever it reports, other issues' boxes
  included.
- `docs/architecture.md` keeps the module map, import rules, design principles and one line
  per `models/` file. A test fails if a package or `models/` file is missing from it.

**Why:** the "Today" diagram had to be kept in step with the target one by hand, nothing
checked it, and it went out of date within three weeks. `architecture.md` repeated the
pipeline and the module docstrings, so its data flow went out of date too. An issue's own
branch can't change `main` while the work is in progress, so the check looks for issue
branches and the next PR to merge corrects the colour.

**Evidence:** judgement call; documentation only, no model effect. On 2026-12-30 the old
diagram still listed #45 as open (closed 2026-12-08) and left out `stg_city_bgs` (#54).

**Revisit** if the check has to run without a person, for example in CI.
