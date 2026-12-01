# 2. Exceptions to the quote check: negative slots, assumptions and describing slots

Date: 2026-12-01

## Status

Accepted

## Context

The quote check of [ADR 1](0001_quote_must_state_the_fact.md) would also block correct facts in three cases:

- **Dislikes.** "I don't like tea" contains a negation, but it is exactly how people state a dislike.
- **Guesses.** "I think Bob moved to Chur" is hedged. The memory has a basis "assumption" so that guesses can be kept,
  marked as guesses.
- **Describing slots.** Some slots hold a description or a classification instead of the message's words. "Partnerin"
  for "bin mit Sara zusammen", a note, a health assessment or a language never occur in the quote. Two existing
  tests failed on this: text import with a relation label, and an assessment "braucht Therapie (laut Ärztin)".

## Decision

- **Negative slots.** `dislikes` is a negative slot (`NEGATIVE` in `dreamrag.py`). `profile.fx` states
  `slot#dislikes[dr#negative -> true]`, and a negation does not block it.
- **Assumptions.** A hedged proposal passes when its basis is "assumption".
- **Describing slots.** `relation`, `role`, `kind`, `notes`, `response_style`, `language` and `health` are describing
  slots (`ABSTRACTIVE` in `dreamrag.py`). Python states no `dr#valueInQuote` for them. Whole words, questions,
  negations and hedges are still checked.
- **Notes in brackets.** A note in brackets in a value, such as who made an assessment, is not part of what the quote
  must hold.
- **Identifiers.** A value that names a thing may be an identifier or an abbreviation: `dr_keller` for "Dr. Keller",
  `qds` for "Quantum Data Science", `uni_bsp` for "Uni Beispielstadt".

## Consequences

- **Working features stay as they were.** The existing tests pass without change, apart from one relation test that
  reused the quote "Max Muster" for six facts. That is exactly risk W1, so the test now quotes each fact.
- **Describing slots keep part of the old risk.** Any whole-word quote still carries any value there, unless its
  sentence asks, negates or hedges.
- **The lists are fixed in code.** A list of describing and negative slots per memory profile would be cleaner.
- **Assumptions still replace stated facts** on a one-value slot. That is risk U1, a separate decision.
- **"I no longer dislike tea" is still a dislike,** because a negative slot ignores negation.
