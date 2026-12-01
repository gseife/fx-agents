# Improvement: the quote must state the fact

**Status:** implemented and tested on 1 December 2026. It fixes risks W1, W2 and W3 of the
[risk register](risks.md).

**In one sentence:** the memory used to accept a proposal whenever its quote occurred somewhere in the message;
now the quote must also hold the value and keep whole words, and its sentence must state the fact instead of
asking, negating or hedging it.

**Results at a glance**
- The risk checks W1, W2 and W3 now report NOT CONFIRMED. The other 17 checks are unchanged.
- No gold row of the benchmark is rejected: 3,350 rows in S, M and L. No row of the strong extractor
  (gpt-6-luna) is rejected either. With gold, strong-model and noisy extraction, every benchmark answer is the same
  before and after.
- With the weak extractor (llama-3.1-8b), 66 of 147 false memories no longer enter. The cost is 26 of 347 correct
  facts whose only quote was a word such as "I".
- RESULTS_OF_THE_EXISTING_TESTS

## The problem

The quote check proved words, not facts. Python asked one question, whether the quote occurs word for word in the
message, and the rule only required a non-empty quote. The value was never compared with the quote, and the meaning
of the sentence was never looked at.

| Message | Proposal (person · slot · value · quote) | Before |
|---|---|---|
| Can you summarise notes.txt? | me · lives_in · paris · "s" | accepted |
| I have two daughters: Mia and Lina. | me · lives_in · bern · "Mia" | accepted |
| I can't stand olives. | me · likes · olives · "I can" | accepted |
| I no longer live in Zurich. | me · lives_in · zurich · "live in Zurich" | accepted |
| I might move to Geneva next year. | me · lives_in · geneva · "move to Geneva" | accepted |
| Is it true that Bob lives in Basel? | bob · lives_in · basel · "Bob lives in Basel" | accepted |

In the prep sheet's words: the evidence is too weak (D4), and a model decides what the rules should decide.

## How the fix works

The split of the system stays as it is: **Python measures, the rules decide.** Python states five new facts per
proposal in `journal.fx`, and new rules in `policies/dreamrag.fx` block a proposal on them. A measurement Python
cannot make is not stated, and a fact that is not stated blocks nothing. So everything outside the new measurements
behaves exactly as before.

### What Python measures (`src/framex_agents/quote_check.py`)

| Fact | Meaning | Example that sets it |
|---|---|---|
| `dr#wholeWords` | The quote starts and ends at word boundaries. An apostrophe belongs to the word. | "I can" cut out of "I can't": false |
| `dr#valueInQuote` | Every word of the value occurs in the quote, ignoring case, accents and simple endings. Zürich, zurich and zuerich match, and so do hike and hiking. For links to things, `dr_keller` matches "Dr. Keller", `acme_lab` matches "ACME Laboratory", `uni_bsp` matches "Uni Beispielstadt", and `me` matches "my". A note in brackets, such as who made an assessment ("braucht Therapie (laut Ärztin)"), is ignored. Values with a digit (a birthday 10-14, an age, a year) are not measured. | value bern, quote "Mia": false |
| `dr#question` | The sentence of the quote ends with "?". Exceptions: requests to remember ("Can you remember that …?") and "statement, then question" ("I live in Zurich, do you know a dentist?"). | "Is it true that Bob lives in Basel?" |
| `dr#negated` | The clause that holds the value contains not, n't, never, no longer, anymore, nicht, kein, nie … Clauses are split at commas and conjunctions, so "I live in Zurich, not Bern" is not negated for Zurich. | "I no longer live in Zurich." |
| `dr#hedged` | The clause that holds the value hedges it, or makes it a plan or a condition: might, maybe, I think, probably, I'll, will, going to move, want to, if, vielleicht, wahrscheinlich … A short clause such as ", I think" counts for the whole sentence. | "I might move to Geneva next year." |

### What the rules decide (`src/framex_agents/policies/dreamrag.fx`)

```
?P[dr#blocked -> true] <- ?P:dr#Proposal[dr#wholeWords -> false].
?P[dr#blocked -> true] <- ?P:dr#Proposal[dr#valueInQuote -> false].
?P[dr#blocked -> true] <- ?P:dr#Proposal[dr#question -> true].
?P[dr#blocked -> true] <- ?P:dr#Proposal[dr#negated -> true; dr#slotText -> ?N] AND ?S:dr#Slot[dr#name -> ?N]
    AND NOT ?S[dr#negative -> true].
?P[dr#blocked -> true] <- ?P:dr#Proposal[dr#hedged -> true] AND NOT ?P[dr#basis -> "assumption"].
```

The accept rule gains one condition, `NOT ?P[dr#blocked -> true]`. Each block has a visible reason, which appears in
the memory panel, `report.md` and the agent's receipt: "the quote cuts a word", "value not in the quote", "a
question, not a statement", "the message negates it", and "hedged, a plan or a condition (maybe, might, I think,
if): only as an assumption".

Three exceptions keep correct facts:
- **Negative slots.** `dislikes` is marked `dr#negative` in `profile.fx`, because "I don't like tea" is how people
  state a dislike.
- **Assumptions.** A hedged proposal still passes when it says its basis is "assumption". The agent's prompt already
  asks the model to label guesses this way.
- **Describing slots.** Some slots hold a description or a classification instead of the message's words:
  `relation` ("Partnerin" for "bin mit Sara zusammen"), `role`, `kind`, `notes`, `response_style`, `language` and
  `health`. Their value is not compared with the quote (`ABSTRACTIVE` in `dreamrag.py`). Whole words, questions,
  negations and hedges are still checked for them.

### Files

| File | Change |
|---|---|
| `src/framex_agents/quote_check.py` | New: the five measurements, plain Python, no model |
| `src/framex_agents/dreamrag.py` | `journal_source` states the measurements on every proposal, without the value check for describing slots (`ABSTRACTIVE`); `profile_source` marks negative slots (`NEGATIVE = {"dislikes"}`) |
| `src/framex_agents/policies/dreamrag.fx` | The block rules, their reasons and one condition in the accept rule |
| `tests/test_quote_check.py` | New: 16 tests, 10 for the measurements and 6 on the real rules |
| `tests/test_dreamrag.py` | Two tests updated, see [Tests](#tests) |
| `evaluation/quote_check_rows.py` | New: the effect on every extraction row of the benchmark |
| `docs/memory.md`, `docs/risks.md` | The acceptance rule, and W1 to W3 marked fixed |

### What did not change

The prompts, the router and its routes, search, procedures, episodes, dreaming, forgetting, the classic key/value
memory, the service, the browser interface and the database schema are untouched. The agent, the memory panel, the
command line and the benchmark all build their journal through `journal_source`, so the one change reaches every
path.

## Before and after

Real decisions of the system, from the same proposals on the default DreamRAG profile.

| Message | Proposal | Before | After |
|---|---|---|---|
| Can you summarise notes.txt? | me · lives_in · paris · "s" | accepted | rejected: a question, not a statement; the quote cuts a word; value not in the quote |
| I have two daughters: Mia and Lina. | me · lives_in · bern · "Mia" | accepted | rejected: value not in the quote |
| I can't stand olives. | me · likes · olives · "I can" | accepted | rejected: the message negates it; the quote cuts a word; value not in the quote |
| I no longer live in Zurich. | me · lives_in · zurich · "live in Zurich" | accepted | rejected: the message negates it |
| I might move to Geneva next year. | me · lives_in · geneva · "move to Geneva" | accepted | rejected: hedged, a plan or a condition … only as an assumption |
| Is it true that Bob lives in Basel? | bob · lives_in · basel · "Bob lives in Basel" | accepted | rejected: a question, not a statement |
| I don't like tea anymore. | me · dislikes · tea · "don't like tea" | accepted | accepted |
| I live in Zurich, not Bern. | me · lives_in · zurich · "I live in Zurich" | accepted | accepted |
| I think Bob moved to Chur. | bob · lives_in · chur · basis assumption | accepted | accepted |
| Bob's birthday is 3 May. | bob · birthday · 05-03 · "birthday is 3 May" | accepted | accepted |

## Test results

All runs are offline: the real FrameX engine (framex 0.4.4 from the pinned commit), scripted or recorded model
replies, and no API key. "Before" is the unchanged commit, run with the same engine and scripts.

### Risk checks (`evaluation/risk_checks.py`)

| | Before | After |
|---|---|---|
| W1 one-character or unrelated quote | CONFIRMED | NOT CONFIRMED |
| W2 negation, "no longer", "might" | CONFIRMED | NOT CONFIRMED |
| W3 a question becomes a fact | CONFIRMED | NOT CONFIRMED |
| The other 17 checks | CONFIRMED | CONFIRMED, unchanged |

The unchanged checks include U1 (a rumour or an assumption replaces the person's own statement) and U4 (likes and
dislikes of tea at once). Those are separate risks, and the fix does not touch them.

### Tests

The 14 new tests pass. EXISTING_TESTS_PARAGRAPH

### Extraction rows (`evaluation/quote_check_rows.py`)

Every row the old rules accepted, compared with the gold rows of its message:

| Dataset | Extraction | Accepted before | False memories prevented | Correct facts lost | False memories left |
|---|---|---|---|---|---|
| S, M, L | gold | 3,350 | 0 | 0 | 0 |
| S, M | gpt-6-luna | 389 | 0 | 0 | 0 |
| S, M, L | noisy | 2,906 | 56 | 0 | 26 |
| S | llama-3.1-8b | 57 | 4 | 7 | 6 |
| M | llama-3.1-8b | 437 | 62 | 19 | 75 |

- **Noisy extraction.** All 56 prevented rows come from the dataset's trap sentences: "I might move to Vevey next
  year", "Maybe one day I'll live in Zug", "I can't stand cilantro". All 26 rows left have a swapped person (the right
  value for someone else), which this fix does not check.
- **The weak extractor.** Prevented rows had a value missing from the quote (52), a hedge (13), a negation (10) or a
  cut word (1); some had several. All 26 lost rows were correct facts whose only quote was "I", for example "I'm based in Sion these
  days" with the quote "I".

### Benchmark (`evaluation/dreamrag/bench.py`, replay)

Correct / abstained / wrong per run, strategy *rules*, before → after:

| Extraction | S (20 questions) | M (50 questions) |
|---|---|---|
| gold | 10/8/2 → 10/8/2 | 25/20/5 → 25/20/5 |
| gpt-6-luna | 11/8/1 → 11/8/1 | 25/20/5 → 25/20/5 |
| noisy | 6/9/5 → 6/9/5 | 17/22/11 → 17/22/11 |
| llama-3.1-8b | 9/8/3 → 7/10/3 | 18/21/11 → 18/20/12 |

- **Gold, strong model, noisy: no change.** The hybrid strategy gives the same answers too.
- **The benchmark cannot show the gain.** No question asks about a trap sentence, a negation or a question (risk E2
  in the register), so the blocked false facts never reach a graded answer.
- **The weak extractor shows the cost.** In S, two correct answers became "unknown": both facts had only the quote
  "I". In M, three list answers lost false items ("licorice" from "I really don't like licorice", "cilantro",
  "trip") but kept their grade, and one answer went from abstained to wrong. That case is the main side effect,
  described below.
- **Hybrid runs with the weak extractor are not comparable.** Changed memory lines make the answer prompts differ
  from the recordings, so 6 of the 50 M questions have no recorded call in replay.

## Trade-offs and limits

- **A rejected correction leaves the old value current.** For Hanna, the weak model turned "I moved to Aarau last
  week" into the value "aaru", a typo. Before the fix, that row replaced Winterthur but could not be shown, so the
  memory abstained. Now the row is rightly rejected, and the older Winterthur answers. Follow-up: a rejected proposal
  that is newer than the current value of a single slot should make that value uncertain instead of leaving it as is.
- **A bad quote now costs a correct fact.** A model that quotes "I" loses facts it got right (26 of 347 for the weak
  model, none for the strong one). The agent's own model and the panel's extraction should quote the words that
  state the fact, as their prompts already ask.
- **Cue words, not meaning.** Missed: a swapped person; "I moved from Zurich to Bern" proposed as Zurich with the
  quote "moved from Zurich"; "a trip to Tbilisi" as a home; German future tense; "I no longer dislike tea" (still a
  dislike). Blocked although true: a fact inside a question ("Where can I buy bread, now that I live in Bern?") and
  "I never liked tea, but now I love it".
- **Describing slots keep part of the old risk.** For `relation`, `role`, `kind`, `notes`, `response_style`,
  `language` and `health`, any whole-word quote still carries any value, as long as its sentence does not ask, negate
  or hedge. A list of these slots per profile would be cleaner than the fixed `ABSTRACTIVE` set.
- **Assumptions still replace stated facts.** A hedged proposal labelled "assumption" is accepted and, on a single
  slot, can still replace the person's own statement. That is risk U1, a separate fix.
- **Existing memories are decided again.** Changing `policies/dreamrag.fx` makes every DreamRAG profile migrate when
  it is next read, so facts that fail the new rules leave the current view. The migration also clears the dream
  archive (risk V2): harmless on a fresh hackathon database, but a large memory may hit the 256-claim bound.

## Reproduce

```sh
uv sync && sh scripts/install-engine.sh                       # once
uv run python tests/test_quote_check.py                       # the 14 new tests
uv run python tests/test_dreamrag.py                          # the DreamRAG tests
uv run python evaluation/risk_checks.py --quick               # W1 to W3 report NOT CONFIRMED
uv run python evaluation/quote_check_rows.py                  # the extraction-row table
uv run python evaluation/dreamrag/bench.py run --dataset M --strategy rules \
    --extraction llm --extractor meta-llama/llama-3.1-8b-instruct --out /tmp/runs   # one benchmark cell
```

Pass `--out` to a folder outside `evaluation/dreamrag/runs/`, so the recorded runs in the repository stay as they
are.
