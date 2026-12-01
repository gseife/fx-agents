# Coding Part B: Gian's fixes

Gian Seifert, Developer. Findings referenced by ID are in [part-a-findings.md](part-a-findings.md).

## Fix 1 · A person's own statement outranks what others say about them

**What and why.** Before, the later date always won on a one-value slot, regardless of who said it, so a rumour
replaced what the person said about themselves (M1), and the person's own statement against a third-party
report on the same day was always a «conflict» (M3). Now a self-report (speaker = subject) outranks others'
claims of the same day or later. A later claim by someone else stays visible in the answer, with speaker, date
and message id («A newer claim: carol said fribourg on 2026-11-13 (u605).»). Only a later self-report replaces a
self-report. Two speakers of the same standing on the same day (two self-reports, or two other people) are
still a conflict. This also covers C1 (anyone can overwrite facts about anyone) and T1 (the proof showed the
speaker, but no rule used it).

**Files.**
- `src/framex_agents/policies/dreamrag.fx`: new `dr#selfReport`, `dr#outranked` and `dr#newerClaim` rules;
  supersede and conflict take the speaker's standing into account; an outranked memory is not current.
- `src/framex_agents/dreamrag_pipeline.py`: `_exact()` appends newer claims to the answer and its sources
  (`_newer_claims()`); search labels lines «outranked».
- `docs/memory.md`: the rule summary.
- Tests: `tests/test_dreamrag.py` (new `test_a_later_claim_of_others_does_not_replace_a_self_report`, the
  conflict test now uses two third parties), `tests/test_dreamrag_bench.py` (rumour and conflict now
  «correct» on S with the rules strategy).

## Fix 2 · Citation verdict «by rules» for the rule routes

**What and why.** The citation check («was every cited line shown to the model?») stamped «accepted» on every
exact and steps answer, although there the cited lines are the shown lines by construction (T3, T8). It looked
like a check that passed when no check ran. Now answers of the rule routes (exact, steps, episodes) get the
verdict «by rules». A fallback answer comes from search, so it is still checked.

**Files.** `src/framex_agents/policies/dreamrag-route.fx` (`dr#byRules`), `dreamrag_pipeline.py`
(`check_citations` records which question an answer answers), `evaluation/dreamrag/bench.py` (report column
«by rules»), and the tests above.

**Rejected alternative: «every answer value appears in a cited line».** Replayed over all bundled runs it
rejects 164 of 487 wrong model answers but also 83 of 515 correct ones, and nearly all of its rejections are
counts (the number is never in the text; all 31 correct counts rejected) and paraphrased gift ideas. Wrong
answers mostly cite a real line that does contain their value; the line is outdated, a rumour or a
contradiction. That is what Fix 1 addresses, so the support check was dropped.

## Fix 3 · A birthday cannot change: `fixed` slots

**What and why.** A `single` slot can change (where someone lives): the later date wins. A birthday cannot
change, so a different later value is a contradiction, not an update. New slot kind `fixed`: the
person's own statement still outranks others, a later self-report still replaces an earlier one (a
correction), but two other people who disagree are a conflict on any dates instead of the later one winning.
`birthday` and `born` are `fixed` in the agent's DreamRAG profile, `birthday` in the benchmark's profile.

**Files.** `policies/dreamrag.fx` (`dr#fixed`: no supersede by others, conflict on any dates),
`dreamrag.py` (kind `fixed` accepted, `dr#fixed` in `profile.fx`), `runtime.py` (`--key NAME=fixed`),
`profiles/dreamrag/dreamrag.json`, `evaluation/dreamrag/dataset-profile.fx`, `docs/memory.md`,
`tests/test_dreamrag.py` (`test_a_fixed_slot_cannot_change`).

## Review fixes

An independent review of Fixes 1 and 2 (each finding reproduced with FrameX) found, and this change fixes:
- An outranked claim could still create a conflict with another person's claim (one other agrees with the
  self-report, one does not, same day), so the memory asked for clarification although the self-report
  settled it. The conflict rule now skips outranked claims (`test_an_outranked_claim_neither_counts_nor_asks`).
- The panel, `report.md` and the task audit did not know the new state: an outranked claim showed as plain
  «accepted» and a task whose claim was outranked failed its memory check. New state «outranked»
  («überstimmt») in `dreamrag.verdicts`, the evidence, `memory.audit` and `static/memory.js`.
- The command-line example in `docs/memory.md` promised a conflict that the new rule settles.

## Before / after

Same settings, offline replay, nothing live: `uv run python evaluation/dreamrag/bench.py run --dataset M
--strategy hybrid --out <dir>` (and `--dataset S`), model `openai/gpt-6-luna`, gold extraction.

- Before: the bundled runs `evaluation/dreamrag/runs/{S,M}_hybrid_openai--gpt-6-luna.json`.
- After: [runs-after/](runs-after/), run on the working tree with Fixes 1 to 3 on 2026-12-01.

**M, per question type (correct / abstained / wrong, out of 5):**

| Type | Before | After |
|---|---|---|
| rumour | 0/0/5 | **5/0/0** |
| conflict | 0/5/0 | **5/0/0** |
| gift | 5/0/0 | **3/2/0** (dataset error, see below) |
| previous | 1/3/1 | 1/1/0, 3 not graded (see below) |
| count | 0/0/5 | 0/0/5 |
| current, free, list, never, procedure | 5/0/0 each | 5/0/0 each |
| **Total** | **31/8/11 of 50** | **39/3/5 of 47** |

Citations on M: before 39 accepted, 11 none; after 35 by rules, 12 accepted, 0 none.

**S:** before 13/3/4 of 20; after 15/0/1 of 16. Rumour 0/0/2 → 2/0/0, conflict 0/2/0 → 2/0/0.

**What got worse or is not measured.**
- **Gift: 2 abstentions caused by an error in the provided dataset.** The gold answers for these questions are
  wrong. A birthday cannot change, but the dataset generator gives 6 people a second, different birthday
  (`endgame()` in `evaluation/dreamrag/dataset.py` assigns an upcoming December date without checking for an
  existing one), and the gold takes the later date. On M: Fatima said «My birthday is on 19 February» herself
  (u106); later Paula said 10 December (u595). Alice's birthday came from Tara (1 August, u251) and later from
  Hanna (12 December, u581). With Fix 1 Fatima's own date wins, and with Fix 3 Tara and Hanna are a conflict.
  Neither date is upcoming, so there is no gift idea («The memory does not say.»). The memory behaves
  correctly; the data is wrong. All 6 people are listed in `evaluation/dreamrag/README.md` («Known error in
  the provided datasets»). We keep the data as provided so the runs stay comparable.
- **Not graded offline: 3 questions on M and 4 on S** (previous ×3 on M; previous ×2, count ×1, free ×1 on S). They
  go to search, and the new «outranked» label changes the prompt, so the recorded model answer no longer
  matches («answer call … is not recorded; use --live»). They need a live run with the team key, labelled
  as such. Until then the totals above are out of 47 and 16, not 50 and 20.
- **`test_bundled_runs_replay_to_their_recorded_numbers` fails.** It checks that the bundled runs replay to their
  recorded grades, which this change alters on purpose. It passes again once the bundled S runs are
  re-recorded. `tests/test_dreamrag.py` passes (61 tests).
- **Count (M2) is unchanged.** The count route planned in Part A is not in this change.
