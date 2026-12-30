---
name: design-study
description: Work through the design of a study, experiment, benchmark or evaluation with the user, one choice at a time, before anything runs. Use when the user is planning or rethinking what to test, which data or cases to include, what to compare against, how to score it, or how to train; when they ask whether a comparison is fair, standard or complete; and before writing a decision record or starting a run whose result will be published. Not for small analyses the user just wants run.
---

# Design a study

The goal is a design the user understands and can defend, settled before any result is seen. Most design mistakes are cheap to fix on paper and expensive after a run.

## Before the first choice

1. **State the study in three lines:** the question, who would use the answer, and what is already known.
2. **List the choices** and show each as *agreed*, *proposed* or *open*. Common ones: the question, cases, data sources, time windows, what to compare against, the answer key, scores, training and splits, the rule for reading the result.
3. **Find the record.** Decisions go in one file in the project (a handoff, design or decision document). If there is none, propose one.
4. **Agree what stays untouched.** Name the cases that must not be scored until the design is settled. Counting them and checking their coverage is fine. Cases already looked at are a pilot: they can shape ideas, not confirm them.

## For each choice, in this order

Take one choice at a time. Do steps 1 to 5 before recommending anything.

1. **Say it plainly.** What is being chosen and why it matters, in words a newcomer would follow. Explain each term once.
2. **Is it possible?** Count the real data: how many cases exist, how many survive each filter, what is missing. A design with an empty group is not a design.
3. **Is it fair?**
   - Is the answer key made from the same data or formula as one of the competitors?
   - Does one side get better dates, more inputs, more tuning or an easier split?
   - Is each side given its best reasonable chance? Would a critic say the strongest opponent was left out?
4. **Has someone done it?** Find the closest studies and open the original text. Say what they compared, what they found, and whether the approach is standard or ours. Check that the passage is still in the latest version. Quote it if the design will rest on it.
5. **What else could explain the result?** Name anything that changes together with the thing being tested, such as size, date, region or source. Say how to separate them, or that it can't be done.
6. **Recommend one option,** with the reason and its main weakness. Mention an alternative only if the user might reasonably prefer it.
7. **Ask what is unclear, then ask for the decision.** End with one question.
8. **Write it down at once:** the choice, the reason, the evidence, and what was rejected and why. Use the same plain words as in the chat, so they can go into the paper.

Use the `verify-claims` skill for the checks in steps 2 to 5, if it is available. Start independent checks together.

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
- **Cost** is estimated for anything paid, and the user has agreed to it.

Then ask for the go-ahead. Do not draw cases, score or start paid work before it.

## Avoid

- Recommending first and checking afterwards.
- Many choices in one message, or a survey of options with no recommendation.
- Terms that only the people in the chat understand.
- Dropping an awkward comparison silently. Say why it is out, and show its number somewhere.
- Treating a deadline as a reason to skip a check. Say what skipping it would risk and let the user choose.
