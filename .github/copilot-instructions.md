# Copilot instructions — crime-idx-2026

Proof of concept for a **block-group (BG) crime-risk model** for insurance. It predicts
weighted crime rates per BG from national predictors, is evaluated **leave-one-city-out
(LOCO)** on city incident data (20 cities for property crime `wprop`, 10 for total crime
`wtotal`), and is benchmarked against the incumbent agency-scale model.

Read before non-trivial work:
- `docs/glossary.md`: domain glossary and metric vocabulary, each term with its code name.
  **Names there are load-bearing.**
- `docs/architecture.md`: module map, import rules, design principles and what each `models/` file owns.
- `docs/end_to_end_pipeline.md`: data flow from sources to outputs, coloured by what is built.
- `docs/decisions/`: numbered decision records; `README.md` there is the log with status and
  superseded-by (key: 0003 CV protocol, 0004 bias testing, 0007 target and level strategy,
  0008 module boundaries, 0010 predictor selection, 0011 national GTFS).
- `docs/concepts/`: long design questions with the options weighed (e.g. LOCO vs spatial
  block CV, agency anchor vs post-model reconciliation).
- `docs/features/*.md`: feature definitions, hypotheses, backlog.

## Work tracking and workflow

- **Every change goes issue → branch → PR → squash merge.** Never commit directly to `main`.
  Follow the `issue-workflow` skill (`.github/skills/issue-workflow/SKILL.md`).
- **Open work lives in GitHub Issues** (`gh issue list`), labelled `modelling`, `predictors`,
  `data-quality`, `compliance` and `repo`, plus `parked` for work on hold. Check open issues at session start.
- Each issue gets its own worktree and Copilot session: `start-issue N` (`bin/start-issue`).
  The root checkout stays on `main` for planning.
- Issues carry a `### Context` brief for the session that picks them up. Read it first and
  open only the files it lists.
- **Orchestrator review (ADR 0017):** before asking the user about a kickoff plan, a decision or a
  PR, an issue session sends its proposal to the `orchestrator` session and waits up to 2 minutes for a reply.
  It then shows the user the original proposal, the orchestrator's comments, the modified proposal and why it changed.
  See the skill's "Orchestrator review" section.
- **Measure before deciding (ADR 0027).** Never ask the user to choose between rules or fixes without saying how many
  block groups each option changes, by how much, and whether the model changes. Use the `design-study` skill for
  this and `verify-claims` for the facts behind it. "Not measured" is never reported as zero.
- Log new follow-ups as issues (`gh issue create`). Don't leave them only in chat or in session todos.
- Vocabulary: follow the `domain-glossary` skill. Lint changed docs and notebooks with
  `python3 .github/skills/domain-glossary/lint_glossary.py <paths>`.

## Environment and commands

- Python ≥3.12, Poetry. If needed: `export PATH="/snap/bin:$HOME/.local/bin:$PATH"`.
- Tests: `poetry run pytest -q` (`tests/conftest.py` puts `src/` on the path).
- Scripts: `PYTHONPATH=src poetry run python path/to/script.py`.
- Execute a notebook **from its own directory**:
  `poetry run jupyter nbconvert --to notebook --execute --inplace NB.ipynb --ExecutePreprocessor.kernel_name=python3 --ExecutePreprocessor.timeout=5400`.
  LOCO notebooks are slow (`02` ~8 min, `05` ~18 min), so don't re-execute for markdown-only edits.
- BigQuery and GCS are read through `regression_modelling.data_wrangling`. Pulls cache to
  Parquet under `data/interim` (`refresh=False` by default).

## Layout and conventions

- `src/` has **one module per statistical task**, plus one shared foundation:
  - `crime_blockgroup_mapping`: the shared foundation (cities, crime taxonomy, BG counts and rates, weighted scores);
  - `regression_modelling`: the POC model;
  - `carrier_eval`: a side-quest.
  - No task→task imports. No `core` / `utils` / `prediction` modules.
- **Source → GCS → BigQuery loaders live in `src/ingestion/<source>/`** (ADR 0014), using
  `ingestion.bigquery` and registered in `INGEST_SOURCES`. `ingestion` imports only the
  foundation; tasks may import it; the foundation never does.
- **New feature work is BigQuery SQL** (ADR 0015): cleaning through the model-ready table. Python only for
  raw-file parsing and reprojection at ingestion, values fitted on training data, and the model itself.
- **Feature SQL lives in `src/features/<family>/NN_<step>.sql`** (ADR 0021), run in `NN_` order by
  `PYTHONPATH=src poetry run python -m features <family>` into the `crime_features` dataset
  (`stg_<family>_<step>`, `bg_<family>`, `legacy_<family>`). Families and their dependencies are in
  `FEATURE_FAMILIES`. Import order: foundation ← `ingestion` ← `features` ← tasks. A port passes a data diff
  (`features.data_diff`) before flipping its `FeatureSource` to `backend="features"`.
- **Log every BigQuery table** (ADR 0026): a PR that creates, renames, moves or drops one updates
  `docs/bigquery_table_log.md` with `scripts/bigquery_table_log.py --only <prefix>`.
- **Don't edit frozen modules** (docstring says `FROZEN (ADR 0021)`): today `data_wrangling/transit/`,
  `data_wrangling/roadway/` and the foundation's `boundaries.py`/`crime.py`/`rates.py`/`scores.py`. Change the SQL in
  `src/features/` instead. A module is marked frozen when its port sub-issue is created, or at the latest
  in the PR that adds that port's first SQL step.
- `config.py` holds paths only. Constants, dataclasses and registries live in each module's `constants.py`.
- **Notebooks are drivers.** Reusable logic goes in `src/`. Notebooks live in `notebooks/`,
  mirroring the module tree. Figures are saved to `docs/images/<notebook-number>/`.
- Join key: the 12-char `geoid`. Normalize to it before any merge.
- SQL lives under `regression_modelling/data_wrangling/sql/{build,pull,explore}/` and is templated with
  `{bq_project}`, `{idap_project}` and similar placeholders. Sources are declared in the `FEATURE_SOURCES` registry.
- Predictors: model-form columns come from `*_MODEL_TRANSFORMS` (`{col}_log` etc.).
  Named sets are resolved by `predictor_set(name, target)` (current: `selected_v1`; a `+agency` suffix adds
  the lagged agency anchor). Notebooks refer to sets by name, never by inline lists.
- City pools come only from `target_pool(target)`. Never hardcode city counts.
- `models/` split (ADR 0008):
  - `dataset` → `training` (`run_cv`, estimators, `TUNED_GBM_PARAMS`) → `results.FoldRun`;
  - `metrics`, `diagnostics`, `attribution`, `levelling`, `figures` read a `FoldRun`;
  - `tuning.run_loco_parallel` is the fast LOCO.
  - Keep `metrics` free of `training` imports.
- Edit notebooks with `nbformat` or format-preserving JSON edits to avoid huge diffs.

## Domain rules (do not violate)

- **Never use jobs or employment predictors** (LODES `c000`, jobs counts or ratios). A state DOI rejected them.
- **Never use protected attributes or close proxies** as predictors. Protected attributes
  live only in `bias_testing` (ADR 0004). Bias checks soft-flag predictors; they never drop them automatically.
- **No OSM / Overture / ODbL data.** Use public-domain or attribution-only sources only.
- 7 primary crimes. Composites exclude vandalism. A weighted score is an equal-representation average of
  relative risks vs national `*_pt_u` rates (`docs/weightage_methodology.md`).
- Target: `log1p` of the weighted rate per 1,000 residents. Zero/NaN-population BGs are dropped.
- Evaluation is LOCO (random k-fold leaks spatially). Headline metrics:
  - `r2_pooled` (all held-out BGs);
  - `r2_city` (equal-weight per-city mean R²);
  - within-city Spearman;
  - `recall@10` (within city; chance = 0.10).
  - A correlation is never called "R²".
- `*_lag6` columns are **spatial** lags (pooled over the 6 nearest neighbouring BGs), **not**
  time lags. `_nbr` columns are adjacent-BG means or sums.
- Check definitions in code or docs; don't infer them from column names.

## Working style

- Discuss requirements before large implementations. Keep explanations concise.
- Commit on the issue branch in small steps, ending messages with `Refs #N` and the
  `Co-authored-by: Copilot` trailer. Open the PR with `Closes #N`; merge only when the user approves.
- Tests: a few focused cases in `tests/` for new behaviour. Run the full suite before opening a PR.
- A decision made during an issue gets its own numbered record in `docs/decisions/` and a log
  row; new terms go in `docs/glossary.md`; long design discussions go in `docs/concepts/`.
  Update `docs/architecture.md` when a module changes.
- Every PR recolours the boxes it changes in `docs/end_to_end_pipeline.md` and passes
  `python3 scripts/pipeline_status.py --closing N` (ADR 0030).
- Name doc files after their content (e.g. `loco-vs-spatial-block-cv.md`), never generic
  names such as `CONTEXT`, `notes` or `misc`.
