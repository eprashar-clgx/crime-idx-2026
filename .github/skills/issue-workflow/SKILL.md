---
name: issue-workflow
description: Plan → issue → branch → PR → squash-merge workflow for this repo. Use when planning a batch of work, starting new work, picking up a GitHub issue, opening a PR, or merging into main.
---

# Issue workflow

Every change to this repo follows: **GitHub issue → branch → PR → squash merge into `main`**. Use the `gh` CLI for all GitHub operations. Never commit directly to `main`. The repo allows squash merges only and deletes merged branches automatically.

## 0. Plan a batch (when the user lists several work items)

1. **Size the items.** One issue = one PR that can be reviewed in one sitting, has one clear "Done when", and can merge on its own. Merge items that share a source and change (e.g. two predictors from the same BigQuery pull). Split items that touch different sources, modules or notebooks.
2. **Order them.** Note dependencies between items. If one item changes something others read (a `FEATURE_SOURCES` entry, a predictor set, `build_model_table`), say so in the issues and confirm the order with the user.
   Also flag sub-issues that will edit the **same file**, especially the same notebook or `regression_modelling/constants.py`. They should run one after another, or each needs a rebase before merging. Notebook merge conflicts are painful, so prefer sequencing over parallel work on one notebook.
3. **Propose the grouping to the user and confirm before creating anything.**
4. **Create a parent tracking issue** (title ends with `(tracking issue)`). Its body holds the batch Goal, a summary of the sub-issues and their order, and "Done when: all sub-issues closed".
5. **Create each sub-issue** as in step 1, including its **Context brief** (see below), then link it to the parent:

   ```bash
   id=$(gh api repos/{owner}/{repo}/issues/<child#> --jq .id)
   gh api -X POST repos/{owner}/{repo}/issues/<parent#>/sub_issues -F sub_issue_id=$id
   gh api repos/{owner}/{repo}/issues/<parent#>/sub_issues --jq '.[].number'   # verify
   ```

6. Each sub-issue then goes through steps 1–5 independently. Close the parent once all its sub-issues are closed.

New domain terms mentioned in the items (predictors, metrics, sources) belong in the sub-issue's scope as a `docs/glossary.md` update. Decisions the item needs go in the issue's "Decisions needed" field, and long design questions it reopens go in "Concepts touched" (`docs/concepts/`).

### Context brief

The planning session has already read the docs and made decisions. A brief in each issue hands that over, so the issue's session doesn't start from scratch. Write it under a `### Context` heading in the issue body:

- **Read first:** exact files and line ranges (docs, decision records in `docs/decisions/`, concept docs in `docs/concepts/`, `src/` modules, notebook cells), and what the session can skip.
- **Data:** BigQuery tables or cached Parquet under `data/interim`, keys (`geoid`), grain, the target and city pool (`target_pool(target)`), and prior art in the repo.
- **Decisions:** what's already settled with the user, and column, metric and term names to use (from `docs/glossary.md`).
- **Gotchas:** other issues that edit the same file, slow notebooks to avoid re-running, domain rules at risk (jobs predictors, protected attributes, ODbL data), and **open questions** the session must ask the user before writing code.

Point to files rather than copying them, and keep it short (around 20 lines). Only write down facts you checked in this session; label anything unverified as an open question. If a brief turns out to be wrong after the issue starts, edit the issue (`gh issue edit <N> --body-file …`) and tell the user to have the issue's session re-read it.

## 1. Start: issue

If the user references an existing issue, read it with `gh issue view <N>`. Otherwise create one:

```bash
gh issue create --title "<imperative summary>" --label <label> --body-file <body.md>
```

- Labels: `modelling`, `predictors`, `data-quality`, `compliance`, `repo` (tooling, docs structure, workflow). Add `parked` for work that is deliberately on hold.
- If the issue creates, renames, moves or drops a BigQuery table, **Done when** includes "its tables are in `docs/bigquery_table_log.md`".
- If the issue builds or changes a pipeline step, its number goes in that box in `docs/end_to_end_pipeline.md`, and **Done when** includes "its boxes in the pipeline diagram are up to date".
- Body must include **Goal**, **Scope** (task checklist), and **Done when** (acceptance criteria). Match the forms in `.github/ISSUE_TEMPLATE/`.
- Add a **Context** brief (see step 0) whenever this session has context the next one would otherwise have to rediscover.
- Confirm title and scope with the user before creating if the request is ambiguous.
- Write bodies to a file and pass `--body-file`. Don't build `gh` commands in shell loops; use a Python `subprocess` script for batches.

## 2. Branch (one worktree + one session per issue)

The root checkout stays on `main` and is used for planning. Each issue gets its own git worktree, a sibling folder on its own branch, so several issues can be in progress at once without interfering.

The user normally starts an issue with `start-issue <N>` (`bin/start-issue`). It creates the worktree from `origin/main`, symlinks the gitignored `data/{raw,interim,processed,temp}` and `.venv` from the root checkout, opens the worktree in a new VS Code window, and a folder-open task there launches a session named `<N>-<slug>` that is already in the worktree. In that case, skip this step. To start an issue for the user from another session (e.g. the planning session), run `bin/start-issue <N> --no-code --no-copilot` from the repo and tell them to run `start-issue <N>`, which resumes it.

- Work in that folder in a dedicated Copilot session named after the branch; resume it later with `copilot --resume <N>-<slug>` (or re-run `start-issue <N>`).
- If the current session is already inside the issue's worktree, skip this step.
- Never `git switch main` inside a worktree: `main` is checked out in the root folder, so git refuses.
- Abort and tell the user if the working tree is dirty with unrelated changes.
- **Shared data and venv.** Cached pulls written under `data/` land in the root checkout and are visible to every worktree. If the issue changes `pyproject.toml`, replace the `.venv` symlink with its own environment (`rm .venv && poetry install --no-root`) so other worktrees aren't affected.

## 3. Work

- **Start from the brief.** Read the issue (`gh issue view <N>`) and its Context section first, then open only the files and line ranges it lists.
- **Kick off with a plan, then wait.** Before editing anything, draft the goal (two or three lines), a numbered action plan, anything in the brief that is missing, stale or contradicts the code, and open questions. Send the draft for [orchestrator review](#orchestrator-review), then present it to the user. Start work only after the user approves; resolve open questions before writing code.
- **Measure before asking (ADR 0027).** Before asking anyone to choose between rules, definitions, sources or fixes, run the decision check in the `design-study` skill: how many block groups each option changes, by how much, and whether the model changes. Check the facts behind it with `verify-claims`. If something wasn't measured, say so and why.
- **Decisions and options go through review too.** Before asking the user to choose between options or settle a design question, send the findings and your recommendation for orchestrator review. Widen the search only when the brief falls short, and note any gap for the PR's "Brief feedback". If there's no brief, read `.github/copilot-instructions.md`, `docs/glossary.md`, `docs/architecture.md`, `docs/end_to_end_pipeline.md` and `docs/decisions/README.md` first.
- Follow `.github/copilot-instructions.md`: domain rules, module boundaries (ADR 0008), notebooks as drivers, predictor sets by name.
- Use the vocabulary in `docs/glossary.md`; add new terms there (see the `domain-glossary` skill) and lint changed files before opening the PR.
- **A decision made during the issue gets its own numbered record** in `docs/decisions/` (full or lightweight form, see `docs/decisions/README.md`) and a row in the log there. Changing an existing decision means a new record that supersedes it, or a dated amendment; don't rewrite history.
- A long design discussion (options weighed, no quick answer) gets a concept doc in `docs/concepts/`, or an update to an existing one, linked from its decision record.
- Update `docs/architecture.md` in the same branch when a module or its boundaries change.
- Name doc files after their content (e.g. `loco-vs-spatial-block-cv.md`), never generic names such as `CONTEXT`, `notes` or `misc`.
- Commit in small logical steps; end messages with `Refs #<N>` and the `Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>` trailer.

## Orchestrator review

The **orchestrator** is the planning session in the root checkout, named `orchestrator`. It wrote the briefs and sees every open issue. An issue's session checks its proposals with the orchestrator before asking the user, so cross-issue conflicts, stale briefs and rule breaches are caught first (ADR 0017).

**Checkpoints:** the kickoff plan (§3), any decision or options question (§3), and the pre-PR summary (§4).

**Mechanism:** Copilot CLI peer-session tools (`list_sessions`, `send_session_message`). The user enables them with `/settings sessionManagementTools.enabled on`.

**Issue session:**

1. Find the session named `orchestrator` with `list_sessions`.
   - A session renamed after it started may still be listed under its ID. If no listed session has that name, look the ID up with `grep -l '^name: orchestrator$' ~/.copilot/session-state/*/workspace.yaml`. The ID is the folder name. Other projects also have a session named `orchestrator`: use the one whose `cwd:` in that file is this repo's root checkout. Use it only if `list_sessions` shows it, and send to the full ID.
   - If the tools are missing or neither lookup finds it, skip to step 4 and say "orchestrator review skipped: not available". Missing tools usually mean this session is open in more than one terminal: ask the user to close every copy and run `start-issue <N>` once.
2. Send one message:

   ```text
   [review-request #<N> <kickoff|decision|pre-pr>] from <N>-<slug>
   Proposal: <the plan, recommendation or PR summary, as you would show the user>
   Evidence: <files and lines read, commands run, results; for a decision, the decision-check table or why it wasn't measured>
   Questions for the user: <list, or none>
   ```

3. Wait up to **2 minutes** for a `[review-reply #<N>]` message. End the turn with a one-line status ("sent to orchestrator, waiting up to 2 min"). If you can schedule a prompt, schedule one for 2 minutes later and cancel it when the reply arrives. If you wake with no reply, go to step 4 and say "orchestrator review timed out".
4. Ask the user with these headings:
   - **Original proposal**: what you sent.
   - **Orchestrator comments**: the reply verbatim, or why the review was skipped.
   - **Modified proposal**: the version after the comments, or "unchanged".
   - **Why it changed**: one line per change. If you rejected a comment, say why.

   The user decides. The orchestrator's comments are advice, not approval.

**Orchestrator:** reply within 2 minutes, in one message:

```text
[review-reply #<N>] verdict: <ok | amend | block>
1. <comment: what to change and why, with file:line or issue #>
```

Check:
- the issue's brief and "Done when";
- decisions in `docs/decisions/`;
- evidence: a choice between options states how many block groups it changes and how much (ADR 0027). If it doesn't, ask for the numbers before giving a view;
- domain rules (no jobs predictors, protected attributes or ODbL data);
- the vocabulary in `docs/glossary.md`;
- other open issues or PRs that touch the same files or tables.

Use `block` only for rule breaches or conflicts with other work. If the reply corrects the brief, edit the issue too (step 0).

## 4. Pull request

Before opening the PR:

```bash
poetry run pytest -q                                               # full suite must pass
python3 .github/skills/domain-glossary/lint_glossary.py <changed files>
```

Then check five things, and tick them (or mark n/a) in the PR template:

- **Decision:** was anything decided? It has a numbered record in `docs/decisions/` and a row in the log.
- **Glossary:** did a new term, predictor, metric or source appear? It's defined in `docs/glossary.md`.
- **BigQuery table log:** did a table appear, move or go away? Run `poetry run python scripts/bigquery_table_log.py --only <dataset.table prefix>` for your tables, fill in each `TODO`, and rerun until it reports no problems. Steps are at the top of `docs/bigquery_table_log.md`.
- **Pipeline diagram:** recolour the boxes this issue changes in `docs/end_to_end_pipeline.md`, then run `python3 scripts/pipeline_status.py --closing <N>`. Fix everything it reports, including boxes for other issues that have started or closed since (ADR 0030).
- **Concept:** did the work reopen or settle a question in `docs/concepts/`? That doc's "Current answer" and "Open points" are up to date.

Send the PR summary (what changed, validation results, the five checks above, follow-ups) for [orchestrator review](#orchestrator-review) before showing it to the user and opening the PR.

Re-execute a notebook only if its code or upstream logic changed. LOCO notebooks are slow (`02` ~8 min, `05` ~18 min); don't re-run them for markdown-only edits.

If `main` moved since the branch was created (e.g. another sub-issue merged), rebase first and re-validate:

```bash
git fetch origin && git rebase origin/main
```

```bash
git push -u origin HEAD
gh pr create --base main --title "<issue title>" --label <label> --body-file <body.md>
```

PR body follows `.github/pull_request_template.md` and **must** contain `Closes #<N>`. Summarise what changed, how it was validated (tests, notebooks executed, headline metrics before and after with the predictor set and target named), and any follow-ups. Under "Brief feedback", note what the issue's brief missed or got wrong, or "none".

## 5. Merge

Only merge when the issue's "Done when" criteria are met and the user approves:

```bash
gh pr merge <PR#> --squash        # repo auto-deletes the remote branch
```

Then clean up from the **root checkout**, not from inside the worktree:

```bash
cd <root checkout>
git worktree remove ../<repo>.worktrees/<N>-<slug>    # data/ and .venv are symlinks; the root copies survive
git branch -D <N>-<slug>          # -D: squash-merged branches aren't ancestors of main
git pull --ff-only && git fetch --prune
```

Squash commit title: `<issue title> (#<PR#>)`. Verify the issue closed (`gh issue view <N>`). Tell the user that the issue's session can now be closed.

## Follow-ups

Out-of-scope findings become new issues (`gh issue create`), not extra commits on the current branch.
