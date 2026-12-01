# 4. A misquoted correction puts the older value in doubt

Date: 2026-12-01

## Status

Accepted

## Context

Rejecting a proposal can leave an outdated value current. The weak extractor filed Hanna's "I moved to Aarau last
week" with the value "aaru", a typo. Before the quote check, that row replaced Winterthur but could not be shown, so
the memory abstained by luck. After the quote check, the row was rightly rejected, and the older Winterthur answered:
a benchmark answer went from abstained to wrong.

We considered three options:
- **Leave it.** Stale answers are wrong answers, and they look certain.
- **Mark a conflict.** The agent would then ask the user before any work, for every careless proposal.
- **Doubt the older value.** The memory says unknown until a statement with a good quote arrives.

## Decision

A newer proposal on a one-value slot puts the older memory in doubt (`dr#doubted`) when:
- its value is not in its quote;
- it is about the same person and slot;
- its message was not forgotten;
- it is not a question, a negation or a hedge, because those state no new value.

A doubted memory is not current (`policies/dreamrag.fx`), so the exact route answers "the memory does not say". A
later statement with a good quote is newer than the doubt and becomes current as usual.

## Consequences

- **The stale answer is gone.** The Hanna answer is unknown again, not wrong.
- **The weak extractor now scores better than before the quote check,** together with
  [ADR 3](0003_pronoun_quote_checked_against_its_clause.md): in M, 18 → 20 correct and 11 → 9 wrong. No benchmark
  answer got worse, and gold, strong-model and noisy runs are unchanged.
- **A careless proposal can hide a value.** lives_in bern from "I have two daughters: Mia and Lina." hides the current
  city until it is stated again. The answer is "unknown", never a wrong value.
- **"Unknown" does not yet say why.** The user is not told that a newer statement could not be read. That is UX
  finding X1 in [docs/ux-test.md](../ux-test.md).
