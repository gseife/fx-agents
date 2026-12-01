# 5. Verify memory changes offline, before and after

Date: 2026-12-01

## Status

Accepted

## Context

A change to the memory rules can fix one risk and break something that worked. Live model runs cost money, vary
between calls, and need a key. The benchmark alone cannot show our fix: no question asks about a trap sentence, a
negation or a question (risk E2 in [docs/risks.md](../risks.md)), and by default it extracts perfectly (risk E1).

## Decision

Every memory change is measured offline: the real FrameX engine, scripted or recorded model replies, and no key. Each
measurement runs on the unchanged commit and on the change:

| Measure | Tool | Expected |
|---|---|---|
| The targeted risks | `evaluation/risk_checks.py` | The fixed risks flip to NOT CONFIRMED; all others stay CONFIRMED |
| False and lost facts per extraction row | `evaluation/quote_check_rows.py` | Gold and strong-model rows: nothing lost |
| End-to-end answers | `evaluation/dreamrag/bench.py`, strategy *rules*, `--out` outside the repository | Gold, strong-model and noisy runs unchanged |
| Regressions | The test files that reach the memory, plus the new tests | Same results as before |

- **Rules strategy for benchmark comparisons.** We compare benchmark runs with the *rules* strategy, because its only
  model call, the interpretation of the question, does not depend on the memory. Hybrid runs miss recorded calls once
  memory lines change.
- **Before and after.** "Before" is the unchanged commit, exported to a separate folder and run with the same engine.

## Consequences

- **The quote check was measured this way, with these results:**
  - only W1 to W3 flipped;
  - no gold or strong-model row was lost;
  - the weak extractor gained correct answers;
  - 487 existing tests and 18 new tests pass.
- **These measurements found a flaw and changed the design.** The first version lost 26 correct facts and made one
  answer worse, which led to [ADR 3](0003_pronoun_quote_checked_against_its_clause.md) and
  [ADR 4](0004_misquoted_correction_puts_older_value_in_doubt.md).
- **Not every test file runs, for time.** Files that do not use the memory are left out. The full suite
  (`scripts/verify-agents.sh`) takes about 30 minutes.
- **The benchmark still cannot show gains for trap sentences** until it gets question types for them.
