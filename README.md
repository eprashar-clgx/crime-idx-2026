# crime-idx-2026

Proof of concept for a block-group crime-risk model. Start with
`.github/copilot-instructions.md`, `docs/glossary.md` (vocabulary) and `docs/architecture.md`.

## Docs

- `docs/glossary.md`: what each term means, in plain English, with its name in the code.
- `docs/decisions/`: numbered decision records; `README.md` there is the log (status,
  date, superseded-by, issue).
- `docs/concepts/`: long design questions with the options weighed and the current answer.
- `docs/architecture.md`: module map, import rules and design principles.
- `docs/end_to_end_pipeline.md`: sources to outputs, with what is built, in progress and not started.
- `docs/bigquery_table_log.md`: every BigQuery table, what built it and its stage.
- `docs/features/`: feature definitions, hypotheses and backlog.

Doc file names describe their content; avoid generic names such as `CONTEXT`, `notes` or `misc`.

## Setup

```bash
poetry install --no-root
poetry run pytest -q
```

Data under `data/` is gitignored; see `data/README.md`.

## Workflow

Every change goes **issue → branch → PR → squash merge**; nothing is committed straight to `main`.

1. Open work lives in GitHub Issues. Each issue has Goal, Scope, Done when and a
   **Context** brief for the session that picks it up, plus optional "Decisions needed" and
   "Concepts touched" fields (`.github/ISSUE_TEMPLATE/`).
2. `bin/start-issue N` creates a worktree at `../crime-idx-2026.worktrees/N-slug` from
   `origin/main`, shares `data/` and `.venv` with this checkout, and opens it in a new VS Code
   window. A folder-open task (git-excluded `.vscode/tasks.json`) starts a Copilot session
   named after the branch in that window's terminal; trust the folder if VS Code asks.
   Re-run it to resume (inside the worktree, or with `--no-code`, it starts the session in
   the current terminal). `--dry-run` shows the steps.
3. Open a PR that says `Closes #N` (`.github/pull_request_template.md`). Its checklist asks
   whether a decision record, glossary term or concept doc is needed. Squash-merge once
   approved, then remove the worktree from the root checkout.

Details are in the Copilot skills: `.github/skills/issue-workflow/` and
`.github/skills/domain-glossary/` (vocabulary rules and `lint_glossary.py`).

To call `start-issue` from any folder, put a dispatcher on your `PATH` that runs the
current repo's `bin/start-issue`:

```bash
cat > ~/.local/bin/start-issue <<'SH'
#!/usr/bin/env bash
top="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)/.." || top=""
[[ -x "$top/bin/start-issue" ]] || { echo "start-issue: not in a repo with bin/start-issue" >&2; exit 1; }
exec "$top/bin/start-issue" "$@"
SH
chmod +x ~/.local/bin/start-issue
```
