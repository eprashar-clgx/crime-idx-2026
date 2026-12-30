---
name: design-study
description: Measure before choosing. Use whenever two or more rules, definitions, sources or model settings are on the table (how to count a shared intersection, whether a quirk is worth fixing, which predictor form to use), before asking the user or the orchestrator to pick one; and to design a larger comparison, experiment or evaluation one choice at a time before it runs. Contains a short decision check for everyday choices and a full study design for bigger ones.
---

# Design a study

The goal is a decision the user understands and can defend, resting on numbers from this project's data, with the rule for reading them fixed before the result is seen.

## Which form to use

| Situation | Use |
|---|---|
| A choice between rules, definitions, thresholds, sources or fixes inside an issue | **Decision check** (below) |
| A new target, evaluation protocol, benchmark comparison, predictor family or anything whose result goes to the client or a regulator | **Full study** (rest of this file) |
| A domain rule covers it (no jobs predictors, protected attributes or ODbL data) | Neither. The rule stands, whatever the numbers say |
| Naming, layout, or a choice that is cheap to undo | Neither. Choose, and say it was a judgement call |

## Decision check

Climb the steps in order. **Stop as soon as the answer can no longer change the choice**, and say where you stopped.

1. **Write the choice down.** The options, today's behaviour, and what result would make you pick each one. Do this before measuring.
2. **How many?** Count the block groups each option changes, out of how many, and in which cities. Use every city in `target_pool(target)`, never one example city. First reproduce today's column exactly (0 mismatches); otherwise you are measuring your own bug.
3. **How much?** Among the changed block groups: the median and 95th percentile change. Across all of them: the within-city Spearman between the old and new column, mean and worst city. Trees use little more than the order of a predictor, so a rank that barely moves will rarely move the model. Also check whether the change shifts whole cities up or down.
4. **Does the model change?** Run paired LOCO, changing only that column:
   - same rows (`selection.common_rows` if missing values differ), parameters, agency anchor and seed on both sides;
   - `tuning.run_loco_parallel` with `predictor_set("<promoted set>+agency", target)` and `TUNED_GBM_PARAMS`, then `selection.paired_delta(new, today, score="city_mean")`;
   - at least 3 seeds. If the sign flips between seeds, the difference is noise;
   - read it with ADR 0010's rule: under 0.005 of city-mean r² is no measurable difference, and `recall@10` must not be worse in at least half of the cities. Look on `wprop`, confirm on `wtotal`.
5. **Recommend one option,** with the main weakness and what was not measured.

### Reading it honestly

- **No model effect is not the same as "doesn't matter".** A rule can be flat in the model and still be wrong. If the options tie, prefer the one that is correct and easiest to explain to a regulator, then the cheapest.
- **Our cities are not the nation.** The model will score every block group. Say whether the problem would be more common outside the pool (county lines, state lines, rural areas).
- **"Not measured" is never zero.** If the data to see the problem isn't loaded, say that and name what is missing.
- **These cities have been looked at many times,** and there are no lockbox cities (ADR 0010). A gain found here is exploratory. Don't try variants until one wins.
- **Ports copy first, fix second.** A SQL port reproduces today's values, quirks included (ADR 0021), so a mismatch means a porting error. Measure the quirks now anyway: the size decides whether the fix is urgent, later or never.

### How to show it

One table, then the recommendation:

| Option | Block groups changed | Typical change | Within-city Spearman (mean / worst) | City-mean r² vs today (`wprop` / `wtotal`) |
|---|---|---|---|---|

Say what the table shows, what it can't show, and what you recommend. Then ask one question. The same table goes in the decision record's **Evidence** line and in the `[review-request]` to the orchestrator.

### Worked example: #48, street intersections on block-group and county lines (2026-12-30)

20 `wprop` cities, 20,439 block groups; `selected_v1+agency`, 3 seeds; each change tested alone.

| Option (today's rule in brackets) | Block groups changed | Typical change | Within-city Spearman (mean / worst) | City-mean r² vs today (`wprop` / `wtotal`) |
|---|---|---|---|---|
| Combine counties before counting streets (one county at a time) | 254 (1.2%) | 6% | 0.9998 / 0.999 | −0.0001 / +0.0013 |
| Look for ramps and interstates across the county line (own counties only) | 337 (1.6%) or more | about 25% | 0.99 / 0.93 | +0.0003 / +0.0019 |
| Shared intersection split between its block groups (counted fully in each) | 20,033 (98%) | 23% | 0.992 / 0.979 | +0.0031 / +0.0015 |
| Shared intersection given to one block group (counted fully in each) | 18,258 (89%) | 24% | 0.978 / 0.914 | +0.0036 / +0.0018 |
| `roadway_x_ratio` and `roadway_deadend_share` count points on the line (inside only) | 16,321 (80%) for `roadway_x_ratio` | 0.07 for `roadway_x_ratio` | 0.886 / 0.787 | −0.0028 / −0.0024 |

- **Shows:** no option clears 0.005, so the model gives no reason to change any rule during the port.
- **Can't show:** dead ends at state lines (neighbouring states' streets aren't loaded, so not measured); how common these problems are nationally; the parameters were tuned on today's columns, which slightly favours today.
- **Steps 2 and 3 alone would have misled us:** the shared-intersection rule changes almost every block group, and still doesn't move the model.

# Full study

Most design mistakes are cheap to fix on paper and expensive after a run.

## Before the first choice

1. **State the study in three lines:** the question, who would use the answer, and what is already known.
2. **List the choices** and show each as *agreed*, *proposed* or *open*. Common ones: the question, cases, data sources, time windows, what to compare against, the answer key, scores, training and splits, the rule for reading the result.
3. **Find the record.** Decisions go in a numbered record in `docs/decisions/`; a long discussion goes in a concept doc in `docs/concepts/`. Read the ones that already cover the question: 0003 (LOCO), 0007 (target and city level), 0010 (predictor selection).
4. **Agree what stays untouched.** Name the cases that must not be scored until the design is settled. Counting them and checking their coverage is fine. Cases already looked at are a pilot: they can shape ideas, not confirm them. All current cities have been looked at (ADR 0010), so a claim that needs confirming needs a new city or a new year of data. Say so if there is none.

## For each choice, in this order

Take one choice at a time. Do steps 1 to 5 before recommending anything.

1. **Say it plainly.** What is being chosen and why it matters, in words a newcomer would follow. Explain each term once.
2. **Is it possible?** Count the real data: how many cases exist, how many survive each filter, what is missing. City pools come from `target_pool(target)`; `wtotal` has half as many cities as `wprop`. A design with an empty group is not a design.
3. **Is it fair?**
   - Is the answer key made from the same data or formula as one of the competitors?
   - Does one side get better dates, more inputs, more tuning or an easier split?
   - Do both sides get the lagged agency anchor? Without it, predictors that carry city level are misjudged (ADR 0010).
   - Is each side given its best reasonable chance? Would a critic say the strongest opponent was left out?
4. **Has someone done it?** Find the closest studies and open the original text. Say what they compared, what they found, and whether the approach is standard or ours. Check that the passage is still in the latest version. Quote it if the design will rest on it.
5. **What else could explain the result?** Name anything that changes together with the thing being tested, such as city size, density, year, region or source. New York is about a third of the rows, so report city-mean next to pooled. Say how to separate them, or that it can't be done.
6. **Recommend one option,** with the reason and its main weakness. Mention an alternative only if the user might reasonably prefer it.
7. **Ask what is unclear, then ask for the decision.** End with one question.
8. **Write it down at once:** the choice, the reason, the evidence, and what was rejected and why. Use the same plain words as in the chat and the terms in `docs/glossary.md`.

Use the `verify-claims` skill for the checks in steps 2 to 5. Start independent checks together.

## How to lay out each choice

Use the same short sections each time, so the user always knows where to look:

1. **Where we are:** one line. Which choice this is, what is settled, what comes after.
2. **What it means:** the choice in plain words, with a real example from the study.
3. **How it would work,** or the options, as two or three bullets.
4. **What the evidence shows:** one small table, then what it shows and what it cannot show. Say whether it is exploratory.
5. **What other studies do:** one line or table row each, with a link. If this was not checked, say so.
6. **Where I'm leaning,** and the **main weakness**.
7. **One question.** First ask what is unclear. Ask for the decision once that is answered.

Leave out a section that has nothing to say. Define each term where it first appears. Bold the point of a bullet, not single words inside it.

## When the user questions something

- "This is confusing" is a finding about the design or the explanation. Look for the flaw before rewording.
- "What does this mean?" about a caveat: check whether the caveat should change the design, not only be disclosed.
- If the user states a belief, check it. Say plainly when it is wrong, and what that changes.
- If a check overturns earlier advice: what I said, what is wrong with it, what I suggest now.
- A new answer can undo an agreed choice. Say which ones it touches.

## Before anything runs

Check the whole design once more, and show the user the result as tables:

- **Every group × every question** has an expectation, "no firm prediction", or "not tested, because".
- **Every expectation** has a reason, and a rule fixed now for what counts as support. Groups without a prediction are reported as exploratory.
- **Every comparison** names what is predicted from what, on which cases, with which score.
- **Selection** follows a written rule with a random seed, and the full list of candidates is kept.
- **Known weaknesses** are listed, each with what will be done about it: fixed, tested, or disclosed.
- **Cost** is estimated: dry-run bytes for large BigQuery scans, minutes for LOCO runs. The user has agreed to anything large.

Then ask for the go-ahead. Do not score or start large runs before it.

## Avoid

- Recommending first and checking afterwards.
- Asking the user to choose between rules without saying how many block groups each one changes.
- Many choices in one message, or a survey of options with no recommendation.
- Terms that only the people in the chat understand.
- Dropping an awkward comparison silently. Say why it is out, and show its number somewhere.
- Treating a deadline as a reason to skip a check. Say what skipping it would risk and let the user choose.
