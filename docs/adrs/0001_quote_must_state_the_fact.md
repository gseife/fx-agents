# 1. The quote must state the fact

Date: 2026-12-01

## Status

Accepted

## Context

A memory proposal (person · slot · value · quote) was accepted as soon as its quote occurred somewhere in the message.
Python made this one check, and the rule only required a non-empty quote. The value was never compared with the
quote, and the meaning of the sentence was never looked at. So false facts entered the memory (risks W1 to W3 in
[docs/risks.md](../risks.md)):

- the quote "s" from "Can you summarise notes.txt?" stored lives_in paris;
- "I can't stand olives" with the quote "I can" stored likes olives;
- "I no longer live in Zurich", "I might move to Geneva" and "Is it true that Bob lives in Basel?" were stored as
  facts.

We considered three other places for the fix:
- **A better extraction prompt.** The model would still decide what the rules should decide.
- **A second model as a verifier.** It costs calls, and a model would still decide.
- **The value anywhere in the quote's sentence.** Too loose: "I moved from Zurich to Bern" holds both cities.

## Decision

Python measures, the rules decide, as everywhere else in the memory.

`src/framex_agents/quote_check.py` measures five facts for each proposal, and `dreamrag.journal_source` states them
in `journal.fx`:

| Fact | Meaning |
|---|---|
| `dr#wholeWords` | The quote does not cut a word ("I can" out of "I can't"). |
| `dr#valueInQuote` | Every word of the value occurs in the quote, ignoring case, accents and simple endings. |
| `dr#question` | The sentence of the quote asks instead of stating. |
| `dr#negated` | The clause that holds the value negates it. |
| `dr#hedged` | The clause that holds the value hedges it, or makes it a plan or a condition. |

`policies/dreamrag.fx` blocks a proposal on any of them, and gives a visible reason for each block. The accept rule
gains `NOT ?P[dr#blocked -> true]`.

A measurement Python cannot make is not stated, and a fact that is not stated blocks nothing. Examples are a value
with digits, such as the birthday 10-14, or a quote that is not in the message. Everything outside the measurements
behaves as before.

## Consequences

- **False facts are blocked.** Risks W1 to W3 are fixed, and their checks in `evaluation/risk_checks.py` report NOT
  CONFIRMED.
- **No correct fact is lost in the benchmark data.** No gold row is rejected (3,350 rows in S, M and L), and no row of
  the strong extractor either (389 rows).
- **Every rejection is explained.** The reason appears in the memory panel, `report.md` and the agent's receipt.
- **Cue words, not meaning.** A swapped person passes, and so does a value quoted in the wrong role. A fact inside a
  question is blocked although true.
- **Old memories are decided again.** Changing the rules makes every DreamRAG profile migrate when it is next read.
  The migration also clears the dream archive (risk V2).
- **Exceptions and refinements** are recorded in [ADR 2](0002_exceptions_negative_assumption_describing_slots.md),
  [ADR 3](0003_pronoun_quote_checked_against_its_clause.md) and
  [ADR 4](0004_misquoted_correction_puts_older_value_in_doubt.md). Details and measurements are in
  [docs/improvement-quote-check.md](../improvement-quote-check.md).
