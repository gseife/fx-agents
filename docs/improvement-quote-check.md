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
- With the weak extractor (llama-3.1-8b), 93 of 147 false memories no longer enter, and no correct fact is lost. Its
  benchmark score improves: in S from 9 to 10 correct and 3 to 2 wrong, in M from 18 to 20 correct and 11 to 9 wrong.
- 487 existing tests in 22 test files give the same results before and after, and all pass. They include every test
  file that reaches the memory. The 18 new tests pass too.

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
| `dr#valueInQuote` | Every word of the value occurs in the quote, ignoring case, accents and simple endings. Zürich, zurich and zuerich match, and so do hike and hiking. For links to things, `dr_keller` matches "Dr. Keller", `acme_lab` matches "ACME Laboratory", `uni_bsp` matches "Uni Beispielstadt", and `me` matches "my". A note in brackets, such as who made an assessment ("braucht Therapie (laut Ärztin)"), is ignored. A quote of just a pronoun ("I", "my") points at the speaker's statement, so the value must stand in the clause it points at: "I'm based in Sion these days" with the quote "I" holds sion. Values with a digit (a birthday 10-14, an age, a year) are not measured. | value bern, quote "Mia": false |
| `dr#question` | The sentence of the quote ends with "?". Exceptions: requests to remember ("Can you remember that …?") and "statement, then question" ("I live in Zurich, do you know a dentist?"). | "Is it true that Bob lives in Basel?" |
| `dr#negated` | The clause that holds the value contains not, n't, never, no longer, anymore, nicht, kein, nie … Clauses are split at commas and conjunctions, so "I live in Zurich, not Bern" is not negated for Zurich. | "I no longer live in Zurich." |
| `dr#hedged` | The clause that holds the value hedges it, or makes it a plan or a condition: might, maybe, I think, probably, I'll, will, going to move, planning a trip, want to, if, vielleicht, wahrscheinlich … A short clause such as ", I think" counts for the whole sentence. | "I might move to Geneva next year." |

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

**Doubt.** A newer statement on a one-value slot whose value is not in its quote cannot replace the older value, but
it shows that the older value may be outdated. The weak model filed "I moved to Aarau last week" as "aaru"; the old
city must not keep answering. So the older value is no longer current, and the memory says unknown:

```
?M[dr#doubted -> true] <- ?M:dr#Memory[dr#about -> ?X; dr#slot -> ?S; dr#validFrom -> ?T1] AND ?S[dr#functional -> true]
    AND ?X[dr#name -> ?N] AND ?S[dr#name -> ?SN]
    AND ?P:dr#Proposal[dr#of -> ?U; dr#subjectText -> ?N; dr#slotText -> ?SN; dr#valueInQuote -> false; dr#activeSource -> true]
    AND ?U:dr#Utterance[dr#saidAt -> ?T2] AND ?T1 < ?T2
    AND NOT ?P[dr#question -> true] AND NOT ?P[dr#negated -> true] AND NOT ?P[dr#hedged -> true].
```

The current-view rule gains `NOT ?M[dr#doubted -> true]`. Questions, negations and plans state no new value, so they
raise no doubt. A later statement with a good quote settles it.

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
| `src/framex_agents/policies/dreamrag.fx` | The block rules, their reasons, one condition in the accept rule, and the doubt rule with one condition in the current view |
| `tests/test_quote_check.py` | New: 18 tests, 11 for the measurements and 7 on the real rules |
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
| I'm based in Sion these days. | bob · lives_in · sion · "I" | accepted | accepted: the clause of "I" holds sion |
| I live in Zurich. Later: I moved to Aarau last week. | me · lives_in · aaru (a typo) | accepted, replaces zurich | rejected; zurich is in doubt, so the memory says unknown |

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

The 18 new tests pass. The existing tests were run file by file, as `scripts/verify-agents.sh` does, on the old commit
and on the changed code:

| Test files | Files | Tests | Before | After |
|---|---|---|---|---|
| Every file that reaches the memory: `test_dreamrag`, `test_memory`, `test_dreamrag_bench`, `test_assistant`, `test_service`, `test_dialogue`, `test_tool_dialogue`, `test_cooperation`, `test_skills`, `test_grounding`, `test_cli_profiles` | 11 | 226 | all pass | all pass |
| Other areas: `test_analysis`, `test_command_runner`, `test_citations`, `test_artifacts`, `test_chatgpt`, `test_calendar`, `test_commands`, `test_commands_crash`, `test_agent_specs`, `test_command_keys`, `test_analysis_stability` | 11 | 261 | all pass | all pass |

- **The memory files were chosen by what they touch.** They are every test file that uses the DreamRAG memory,
  memory profiles or the benchmark.
- **The memory files ran again after the last change** (the pronoun rule and the doubt rule): all pass. The other
  areas ran with the version before it, which they do not reach.
- **The other 39 test files did not run, for time.** None of them uses the DreamRAG memory, memory profiles or the
  benchmark.
- **One flaky test.** `test_service`'s timeout test failed under parallel load, once on the old commit and once on the
  changed code. The whole file passes when run alone, so it is timing, not the change.
- **Two existing tests changed on purpose.**
  - `test_dreamrag`'s first test expects one more rejection reason. In "Alice also likes hiking.", the proposal
    carol · likes · tea with the quote "likes hiking" now also gets "value not in the quote".
  - The relation test used the quote "Max Muster" for six different facts, which is exactly risk W1. Each fact now
    gets the words of the text that state it ("leite den Lehrstuhl KI", "Meine Partnerin Sara" …). The graph it
    tests (types, family, belongs_to) is unchanged.

### Extraction rows (`evaluation/quote_check_rows.py`)

Every row the old rules accepted, compared with the gold rows of its message:

| Dataset | Extraction | Accepted before | False memories prevented | Correct facts lost | False memories left |
|---|---|---|---|---|---|
| S, M, L | gold | 3,350 | 0 | 0 | 0 |
| S, M | gpt-6-luna | 389 | 0 | 0 | 0 |
| S, M, L | noisy | 2,906 | 56 | 0 | 26 |
| S | llama-3.1-8b | 57 | 5 | 0 | 5 |
| M | llama-3.1-8b | 437 | 88 | 0 | 49 |

- **Noisy extraction.** All 56 prevented rows come from the dataset's trap sentences: "I might move to Vevey next
  year", "Maybe one day I'll live in Zug", "I can't stand cilantro". All 26 rows left have a swapped person (the right
  value for someone else), which this fix does not check.
- **The weak extractor.** Prevented rows had a hedge (69, mostly "I'm planning a trip to …"), a value missing from
  the quote (39), a negation (10) or a cut word (1); some had several. No correct row is lost. The first version lost
  26, all quoted as just "I", until the pronoun rule checked their clause.

### Benchmark (`evaluation/dreamrag/bench.py`, replay)

Correct / abstained / wrong per run, strategy *rules*, before → after:

| Extraction | S (20 questions) | M (50 questions) |
|---|---|---|
| gold | 10/8/2 → 10/8/2 | 25/20/5 → 25/20/5 |
| gpt-6-luna | 11/8/1 → 11/8/1 | 25/20/5 → 25/20/5 |
| noisy | 6/9/5 → 6/9/5 | 17/22/11 → 17/22/11 |
| llama-3.1-8b | 9/8/3 → 10/8/2 | 18/21/11 → 20/21/9 |

- **Gold, strong model, noisy: no change.** The hybrid strategy gives the same answers too.
- **The benchmark cannot show the gain.** No question asks about a trap sentence, a negation or a question (risk E2
  in the register), so the blocked false facts never reach a graded answer.
- **The weak extractor improves.** Three list answers went from wrong to correct (what Oskar, Bob and Carol like),
  because false likes such as "licorice" from "I really don't like licorice", or names from "I'm planning a trip with
  …", no longer enter. Gift ideas lost false items such as "cilantro" and kept their grade. No answer got worse.
- **Hybrid runs with the weak extractor are not comparable.** Changed memory lines make the answer prompts differ
  from the recordings, so some questions have no recorded call in replay (6 of 50 in M with the first version).

## Trade-offs and limits

- **A misquoted statement hides the older value.** The doubt rule makes the older value unknown after any newer,
  misquoted statement on the same one-value slot. That stops stale answers (Hanna's Aarau move filed as "aaru"), but
  a careless proposal, such as lives_in bern from "I have two daughters: Mia and Lina.", also hides the current city
  until it is stated again. The answer is "unknown", never a wrong value.
- **A quote of just "I" is weaker evidence.** It passes when its clause holds the value, so "I moved from Zurich to
  Bern" with the quote "I" and the value zurich still passes. A model should quote the words that state the fact, as
  the prompts already ask.
- **Cue words, not meaning.** Missed: a swapped person; "I moved from Zurich to Bern" proposed as Zurich with the
  quote "moved from Zurich"; a trip without a plan word ("We fly to Tbilisi in June") as a home; German future tense; "I no longer dislike tea" (still a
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
uv run python tests/test_quote_check.py                       # the 18 new tests
uv run python tests/test_dreamrag.py                          # the DreamRAG tests
uv run python evaluation/risk_checks.py --quick               # W1 to W3 report NOT CONFIRMED
uv run python evaluation/quote_check_rows.py                  # the extraction-row table
uv run python evaluation/dreamrag/bench.py run --dataset M --strategy rules \
    --extraction llm --extractor meta-llama/llama-3.1-8b-instruct --out /tmp/runs   # one benchmark cell
```

Pass `--out` to a folder outside `evaluation/dreamrag/runs/`, so the recorded runs in the repository stay as they
are.
