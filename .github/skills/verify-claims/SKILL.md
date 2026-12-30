---
name: verify-claims
description: Check facts before they reach the user, the orchestrator or a PR. Use whenever a draft answer, plan, issue, review reply, decision record or PR would say "I believe", "probably", "should be" or "a few" about something that can be looked up, counted or tested in this repo, BigQuery or a source document; whenever a recommendation rests on a fact not yet checked; and before changing or withdrawing an earlier recommendation. Starts background agents for checks that take more than a moment.
---

# Verify claims

The user makes decisions from these answers. A guess written as advice, then taken back later, costs them more than a short wait.

The user has approved starting background agents for this purpose. No need to ask each time.

This skill checks **facts**. To choose between options, use the decision check in `design-study`.

## Steps

1. **Find the unchecked claims.** Read the draft. Mark each statement of fact that has not been checked in this conversation, with or without a hedge word. A confident guess is still a guess.
2. **Keep the ones that matter.** A claim matters if the user would decide or publish differently were it false. Cut the others.
3. **Check it.**
   - Quick (a file, a query on local data, one page): check it now, before answering.
   - Longer, or it needs several sources: start a background agent (`research` for web and other repos, `explore` for this repo, `general-purpose` if it must run code). Run separate questions in parallel. Do not start a second agent on a question already being checked.
4. **Brief each agent** with the exact claim, why it matters, where to look, and these rules: try to prove it wrong; use the original source, not a search summary; return Confirmed, Wrong or Unclear with a short quote or number and a link; say what could not be read; change nothing in the project; put no client, table or project details in outside requests.
5. **Read the result critically.** An agent's report is evidence, not proof. Open the source for any number that will be published or that decides something.

## Where to check

| Claim about | Check it in | Not enough |
|---|---|---|
| What a column means or how it is built | The SQL in `src/features/` or the builder in `src/`, cited as `file:line` | The column name (`_lag6` is a spatial lag, not a time lag) |
| How many block groups or rows | A count on the BigQuery table or cached Parquet, with the denominator and the cities | "A few", "rare", one example city |
| Two versions giving the same values | `features.data_diff` | Matching row counts or averages |
| A predictor helping or hurting | Paired LOCO (`design-study`, step 4) | One run, a correlation, or feature importance |
| Something being decided | `docs/decisions/README.md`, including **Superseded by** | Memory of an earlier chat |
| A BigQuery table: what, who, how fresh | `docs/bigquery_table_log.md`, then the table's metadata | The table name |
| What an issue, PR or colleague's repo contains | `gh issue view`, `gh pr diff`, the file itself | A summary from another session |
| How a source defines a field (Census, FBI, GTFS) or its licence | The publisher's own documentation or licence page | A blog or a search summary |

- Give every count as "254 of 20,439 block groups (1.2%), mostly Denver and New York".
- If the check can't see the problem, for example because a neighbouring state's file isn't loaded, the answer is **not measured**, never zero.
- Run a dry run before a large BigQuery scan. Never write to a table while checking.
- Recount from the data before quoting a number from notes or an earlier summary.

## What to write

| State | Write |
|---|---|
| Checked and true | State it plainly, with the source |
| Checked and false | Leave it out. If the user was told it earlier, correct it (below) |
| Still being checked | "Not checked yet: <claim>. I'm checking it now." Build no recommendation on it |
| Checked, evidence is mixed or missing | Say what is known, what is not, and what would settle it |

- Do not delete a hedge to sound sure. Remove the doubt by checking, or name it exactly.
- Predictions, opinions and design choices cannot be looked up. Call them what they are: "I expect", "I recommend, because".
- If only an abstract or a summary was read, say so.

## Correcting an earlier statement

Say it in this order, in plain words: what I said, what is wrong with it, what I suggest now. Never put the new view beside the old one and leave the user to work out which stands.

## When an agent reports back

Tell the user the verdict on each claim and what it changes. If nothing changes, one sentence is enough.
