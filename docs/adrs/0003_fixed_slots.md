# 3. Slots that cannot change: `fixed`

Date: 2026-12-01

## Status

Accepted

## Context

A one-value slot (`single`) treats a later value as an update: where someone lives can change. Some facts
cannot change: a birthday, a year of birth. For them a later, different value is a contradiction, and
letting the later date win silently picks one side.

ADR 1 made a self-report outrank others. That leaves the case of two other people who disagree on dates
that differ: with `single`, the later one wins.

The provided benchmark datasets contain an error here. To create upcoming birthdays for the gift questions,
the generator (`endgame()` in `evaluation/dreamrag/dataset.py`) gives 6 people a second December birthday
without checking whether they already have one (M: fatima, alice; L: chiara, bob, britta, vito). The gold
answers take the later date.

## Decision

A new slot kind `fixed` (`--key birthday=fixed`): one value that never changes. On a fixed slot:
- A self-report still outranks others (ADR 1).
- A later self-report still replaces an earlier one, so a person can correct a mistake.
- A later claim by another person does not replace an earlier one. Two others who disagree are a conflict
  on any dates, so the memory asks.

`birthday` and `born` are `fixed` in the agent's DreamRAG profile (`profiles/dreamrag/dreamrag.json`), and
`birthday` in the benchmark profile (`evaluation/dreamrag/dataset-profile.fx`). The rule is `dr#fixed` in
`policies/dreamrag.fx`.

We keep the provided datasets unchanged and record their error instead of fixing the generator:
regenerating M and L would change conversation lines, invalidate recorded extraction calls for every
strategy, and make our runs incomparable with the other teams'.

## Consequences

- The memory no longer turns a contradiction about an unchangeable fact into a silent update.
- On the provided data, 2 gift questions on M are answered «The memory does not say» (Fatima: her own past
  birthday wins; Alice: Tara and Hanna conflict). The grader counts them as abstentions. These gold answers
  are wrong, and the error is documented in `evaluation/dreamrag/README.md` ("Known error in the provided
  datasets") and in `docs/gian/fixes.md`.
- Profiles created before this change keep `single` for their slots; `fixed` applies to new profiles and to
  profiles that declare it.
