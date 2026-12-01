# 3. A quote of just a pronoun is checked against its clause

Date: 2026-12-01

## Status

Accepted

## Context

With the first version of the quote check ([ADR 1](0001_quote_must_state_the_fact.md)), the weak extractor
(llama-3.1-8b) lost 26 correct facts. All of them had the quote "I", for example "I'm based in Sion these days" with
the quote "I" and the value sion. Two benchmark answers turned from correct to unknown because of this.

The same weak extractor also turned "I'm planning a trip to Tbilisi with George" into homes and likes.

We considered two alternatives:
- **Keep the strict rule.** It loses facts the model got right.
- **Accept the value anywhere in the sentence.** That would weaken every quote, not only bare pronouns.

## Decision

- **A quote that is only a pronoun** (I, I'm, me, my, we, ich, mein …) points at the speaker's own statement. For it,
  `dr#valueInQuote` is measured against the clause the pronoun stands in, not against the pronoun alone.
- **Every other quote must hold the value itself.** "Mia" still cannot carry lives_in bern.
- **"Planning a …", "planning an …" and "planning on …" are plan cues** for `dr#hedged`.

## Consequences

- **No correct fact is lost.** For the weak extractor, the lost correct facts fall from 26 to 0, and the blocked false
  memories rise from 66 to 93 of 147. Gold, strong-model and noisy rows are unchanged.
- **A bare pronoun is weaker evidence than a full quote.** "I moved from Zurich to Bern" with the quote "I" and the
  value zurich passes. A model should still quote the words that state the fact, as the prompts ask.
- **The plan cue stays in its own clause.** "I live in Bern and I'm planning a trip to Rome" keeps Bern, and "I work
  in urban planning" is no plan.
