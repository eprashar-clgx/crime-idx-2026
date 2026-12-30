---
name: verify-claims
description: Check unverified claims before they reach the user. Use whenever a draft answer, plan, paper, issue or PR would say "I believe", "I think", "maybe", "probably", "may be wrong", "should be" or "as far as I know" about something that can be looked up, computed or tested; whenever a recommendation rests on a fact not yet checked; and before changing or withdrawing an earlier recommendation. Starts background research agents for checks that take more than a moment.
---

# Verify claims

The user makes decisions from these answers. A guess written as advice, then taken back later, costs them more than a short wait.

The user has approved starting background research agents for this purpose. No need to ask each time.

## Steps

1. **Find the unchecked claims.** Read the draft. Mark each statement of fact that has not been checked in this conversation, with or without a hedge word. A confident guess is still a guess.
2. **Keep the ones that matter.** A claim matters if the user would decide or publish differently were it false. Cut the others.
3. **Check it.**
   - Quick (a file, a query on local data, one page): check it now, before answering.
   - Longer, or it needs several sources: start a background research agent. Run separate questions in parallel. Do not start a second agent on a question already being checked.
4. **Brief each agent** with the exact claim, why it matters, where to look, and these rules: try to prove it wrong; use the original source, not a search summary; return Confirmed, Wrong or Unclear with a short quote or number and a link; say what could not be read; change nothing in the project; put no personal or project details in outside requests.
5. **Read the result critically.** An agent's report is evidence, not proof. Open the source for any number that will be published or that decides something.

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
