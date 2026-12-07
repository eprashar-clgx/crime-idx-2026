# ADR 0013 — Decision log, glossary and concept docs; descriptive doc names

- **Status:** Accepted · **Date:** 2026-12-02 · **Issue:** #18

**Decision:**
- **Decisions** live in one folder, `docs/decisions/` (formerly `docs/adr/`): one numbered
  file per decision plus an index, the [decision log](README.md). Not one big file.
- **One glossary**, `docs/glossary.md`, written so a product manager can explain each term
  to Sales or clients, with an *In code:* line per term. Not separate developer and PM
  versions. Developer material (module layout, design vocabulary) lives in
  `docs/architecture.md`. `docs/CONTEXT.md` is deleted.
- **Concepts**, long conceptual back-and-forths, are written up in `docs/concepts/`. A
  concept usually ends in a decision record.
- **Doc file names describe their content.** No generic names such as `CONTEXT`, `notes`
  or `misc`.
- The issue forms and PR template ask for the three; the `issue-workflow` skill checks
  them before a PR opens.

**Why:** Decisions made in chat were being lost, `CONTEXT.md` mixed developer layout with
domain vocabulary that product managers also need, and long design discussions had no home
between a chat and a decision record.
