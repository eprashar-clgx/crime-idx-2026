# ADR 0012 — Issue → worktree → PR → squash-merge workflow

- **Status:** Accepted (amended by [ADR 0017](0017-orchestrator-review-before-asking-user.md): orchestrator review) · **Date:** 2026-11-17 · **Issue:** #10 (PR #12)

**Decision:** Every change goes GitHub issue → its own branch and git worktree
(`bin/start-issue N`) with its own Copilot session → PR → squash merge into `main`; never
commit to `main` directly. Issues carry a `### Context` brief for the session that picks
them up, and changed docs are checked with the glossary linter. The repo allows squash
merges only and deletes merged branches; there is no branch protection. Details live in
the `issue-workflow` skill (`.github/skills/issue-workflow/SKILL.md`).

**Why:** Several issues can be in progress at once without interfering, each change is
reviewable on its own, and a new session starts from a written brief instead of
re-reading every doc.
