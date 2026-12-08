# ADR 0017 — Orchestrator review before an issue session asks the user

- **Status:** Accepted · **Date:** 2026-12-08 · **Issue:** #37 · **Amends:** 0012

**Decision:** At three checkpoints, an issue's session first sends its findings and proposal
to the `orchestrator` session (the planning session in the root checkout):

- its kickoff plan;
- any decision or options question;
- its pre-PR summary.

It uses the Copilot CLI peer-session tools for this. It waits up to 2 minutes for a reply, then
asks the user, showing the original proposal, the orchestrator's comments, the modified
proposal and why it changed. If the tools are off, there is no `orchestrator` session, or no
reply arrives in time, the session asks the user directly and says the review was skipped.
The protocol is in the `issue-workflow` skill, in its "Orchestrator review" section.

**Why:** The orchestrator wrote the briefs and sees every open issue. It catches stale briefs,
conflicts between issues and rule breaches before they reach the user. The user still
decides; the orchestrator's comments are advice, not approval.
