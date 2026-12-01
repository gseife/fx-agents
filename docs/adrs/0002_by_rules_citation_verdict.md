# 2. Citation verdict «by rules» for the rule routes

Date: 2026-12-01

## Status

Accepted. What else the check should verify is still open (see Consequences).

## Context

The citation check (⑥ in the System overview, `policies/dreamrag-route.fx`) asks one question: was every
cited line shown to the answer model? Its verdict is recorded, not enforced.

Replayed over all bundled runs:
- 588 wrong answers were «accepted»; only 4 answers were ever «rejected».
- On the exact and steps routes the shown lines are set to the cited lines, so the verdict is «accepted»
  by construction. It looked like a check that passed when no check ran (Part A findings T3, T8).

We measured two stronger checks before deciding:

| Candidate | Wrong answers rejected | Correct answers rejected | Why |
|---|---|---|---|
| Every answer value appears in a cited line | 164 of 487 | 83 of 515 | Almost all of its rejections are counts (the number is never in the text; all 31 correct counts rejected) and paraphrased gift ideas. Elsewhere it catches about 9 wrong answers and rejects about 8 correct ones. |
| A cited line is outdated | 16 | 21 | False alarms on "where did X live before" questions, where an old line is the right one. |

Wrong answers mostly cite a real line that does contain their value. The line is just outdated, a rumour or
a contradiction. A citation check cannot see that; the memory rules can (ADR 1).

## Decision

Answers of the rule routes (exact, steps, episodes) get the verdict «by rules» instead of
accepted / rejected / none. A router rule decides it (`dr#byRules`): the answer names its question
(`dr#answers`), and the question's route and outcome are known. An answer after a fallback comes from
search and is still checked. Search answers keep the current check.

The value-in-cited-line check is not added.

## Consequences

- The reports stop counting rule-built answers as verified: on M hybrid, 39 accepted / 11 none becomes
  12 accepted / 35 by rules. `bench.py report` has a «by rules» column.
- Grades do not change.
- The check still says nothing about whether a search answer is right. Open options, to be measured
  before adopting: compare a search answer with what the rules hold for the asked person and slot; flag a
  search answer that cites only lines the rules label `superseded`, `outranked` or `conflicted` when the
  question asks for the current value.
