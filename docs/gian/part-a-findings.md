# Coding Part A: findings on the DreamRAG hybrid memory

Gian (Developer: memory flow and cost). All numbers come from offline replays (`bench.py run`, no `--live`) of the bundled runs in `evaluation/dreamrag/runs/` and from probe scripts; every finding was re-checked by a second pass. Code references are `file:line` at commit `ec2537a`.

Shorthand: **S / M / L** = datasets with 65 / 605 / 6,005 messages (20 / 50 / 50 questions). **C/A/W** = correct / abstained / wrong. **uN** = message id. **Exact route** = rules answer, Python writes the text; **search route** = top 20 by cosine, MMR keeps 8, LLM answers. Unless stated otherwise: strategy hybrid, model `gpt-6-luna`, gold extraction.

## Baseline

| Size | Hybrid C/A/W | USD / question | Calls (questions) | Context tokens (median) |
|---|---|---|---|---|
| S | 13 / 3 / 4 | 0.00008 | 26 (20) | 169 |
| M | 31 / 8 / 11 | 0.00009 | 65 (50) | 134 |
| L | 29 / 10 / 11 | 0.00008 | 65 (50) | 146 |

M per question type (C/A/W out of 5): current 5/0/0 · rumour 0/0/5 · conflict 0/5/0 · list 5/0/0 · never 5/0/0 (correctly «unknown») · previous 1/3/1 · count 0/0/5 · free 5/0/0 · procedure 5/0/0 · gift 5/0/0. Routes on M: exact 30, search 15, steps 5.

Reproduce: `uv run python evaluation/dreamrag/bench.py run --dataset M --strategy hybrid --out <dir> -v`; current code reproduces all 16 bundled S/M hybrid runs (650/650 records) despite changed rule-file hashes.

## Top priorities (what hurts the user most)

1. **Confident wrong with a proof**: rumours beat the person's own statement (M1), counts are capped by MMR (M2), rejected newer statements revive old values (R1), misread questions get certified answers (T2).
2. **Hidden errors**: errors graded as «wrong» or «fallback» (T5), «The memory does not say» used for two different things (T4), missing questions shrink the denominator (P6).
3. **Wrong abstentions**: same-day own statement vs rumour always «conflict» (M3), no history route (M4).
4. **Cost**: interpretation is 66% of the hybrid's cost (P1).

## Flight Mode Task 2.2 checked against the real system

| Item | Team's trace | Real system |
|---|---|---|
| a · 12 Sept alice «I might move to Geneva next year.» | stored in a «might move» slot | No such slot (schema: livesIn, worksAt, birthday, likes + procedures). Luna proposes nothing for all 33 M hedges/negations; Llama proposes 31, rules accept 23 (acceptance rule `dreamrag.fx:38-42` has no hedge/negation condition) → see R2. |
| b · 14 Sept bob «Alice lives in Basel now.» | supersedes Bern | Confirmed: supersede compares dates only (`dreamrag.fx:51-53`); rumour 0/0/5 on M, answered from the rules with a proof citing the third party. |
| c · «How many times did Carol say she likes opera?» | count() in FrameX, exact route | No count route: interpretation correctly returns `kind: count, person: carol, slot: likes, value: opera`, router sends it to search (`dreamrag-route.fx:28`), MMR keeps 1 of the 4 opera lines, answer «once» (gold 4), citation accepted. |

## 1 · Memory quality

| ID | Severity | Finding | Evidence | Fix idea |
|---|---|---|---|---|
| M1 | confident wrong | Rumour beats the person's own statement. A later third-party message (Carol: «George lives in Fribourg now.», u605, 13 Nov) supersedes George's own «I moved to Davos last week.» (u565, 14 Oct). Answer «George livesIn: fribourg (from the rules)» with a valid proof. | rumour 0/0/5 on S, M, L; `dreamrag.fx:51-53` compares dates only; `dr#saidBy` is stored (`dreamrag.fx:38`) but no rule reads it | Own statement beats a later third-party one on one-value slots (third-party memory must also lose, otherwise both stay current). Simulated: rumour + conflict 0/10 → 10/10 on M. Policy change: discuss with team. |
| M2 | confident wrong | Count questions go to search; MMR drops the repeated lines, so the LLM counts what it was shown. Carol's 5 «baking» lines are all in the top 20, MMR keeps 2, answer «2 times» (gold 5). The rules already hold the exact count. | count 0/0/5 on M and L, 0/0/2 on S; `dreamrag_retrieval.py:23,111-123`; route falls to search `dreamrag-route.fx:28`; rules count = 5/4/4/4/3 = gold | **Count route** (my Part B): count the person's own `dr#Memory` rows for slot + value, cite them, no LLM call. Expected M 31→36 correct, 65→60 calls. |
| M3 | wrong abstain | Same-day own statement vs third-party report is always a conflict; gold expects the person's own word. All 5 M conflicts are own vs hearsay. | conflict 0/5/0 on M; `dreamrag.fx:55-57` | Own statement settles a same-day conflict (same rule as M1). |
| M4 | wrong abstain | No history route: «Where did Alice live before Lucerne?» goes to search. In 3 of 5 cases the right line was retrieved and then dropped by MMR. Alice's answer «Winterthur» (gold Biel). The rules hold the full dated history. | previous 1/3/1 on M and L; history rows exist (`dreamrag.fx:38-42`) | History route: own value just before the named one (simulated 5/5 on M and L). |
| M5 | degradation | The hybrid caps strong models: Sonnet hybrid 31 vs Sonnet full-history 44 on M. Retrieval is the ceiling. | bundled M runs | Better embedder (sentence-transformers gives 34), or MMR off for count/previous. |
| M6 | info | LLM dreaming (episodes) fixes «free» questions at L (3 → 5) and adds +5 correct to the rules strategy on M and L; rules-only dreaming changes no grades. | `*_dream-*` runs | Keep; consider as a feature. |

## 2 · Trust & explainability

| ID | Severity | Finding | Evidence | Fix idea |
|---|---|---|---|---|
| T1 | confident wrong | The proof already shows who said it, and that alone would flag every wrong exact answer: «speaker ≠ subject» marks 5/5 wrong exact answers on M (5/5 L, 2/2 S), one false alarm on livesIn (M q5, correct by luck). Nothing reads it and the user never sees it. | proof bindings `Sp`, `T` (`dreamrag.fx:38-42`) | Hearsay rule + speaker and date in the answer text («fribourg: Carol said so on 2026-11-13, u605»). |
| T2 | confident wrong | A misread question gets a fully certified wrong answer: 8/8 probe misreadings that reached exact/steps were answered wrong with a valid rule proof and an accepted citation. An invented value yields a fake «The memory does not say». The model's `kind` is never checked. | `dreamrag-route.fx:18-19` checks only that person and slot exist; `dreamrag_pipeline.py:138-141` | Cue check in the router («before», «how many» must match the kind); otherwise «I read this as …, right?». Simulated: 9/9 probes caught, 0 false flags for Luna/Sonnet (flags Llama's 8 correct gift answers). |
| T3 | hidden error | The citation check proves «was shown», not «is right». 0 rejected citations in every hybrid run; all 11 wrong M answers are «accepted». On exact/steps it is true by construction (`shown = cites`). On search, 61/61 answered values appear in a cited line, including all 32 wrong ones: wrong answers come from evidence never shown. | `dreamrag_pipeline.py:230,256,334-345`; `tests/test_dreamrag.py:815` «recorded, not enforced» | Don't expect a support check to help; compare the answer with what the rules hold (count/history). Enforcing the verdict (D5) changes nothing on any hybrid run. |
| T4 | hidden error | «The memory does not say» means two things: never stated (rules) and search did not find it in 8 lines, even when the rules hold the fact (previous questions). | 97 search unknowns and 139 exact unknowns share the text | Fixed text per route: «Search over 8 similar messages found no answer; the rules did not check this.» |
| T5 | hidden error | Errors are hidden: graded «wrong» (`grade.py:36-37`); L full-history Llama fails 50/50 with HTTP 400 and shows 0/0/50 at $0; in contextual mode a provider error becomes outcome «fallback» and the agent never gets the status. | `bench.py:110,134`; `dreamrag_pipeline.py:179-182` | Grade errors as their own outcome; add errors and missing columns to the report. |
| T6 | misleading trace | Proofs are cut before the important part: route + outcome proofs fill the first ~3,700 chars; the agent cuts at 4,096 chars → 0/25 answers show a speaker. The run file cuts at 8,192 → list/gift proofs miss most cited lines (10/20). | `dreamrag_pipeline.py:40,183-188`; `assistant.py:842` | Memory proof first, plus a 3-line human summary (quote, speaker, date, uN, what it replaced). |
| T7 | misleading trace | On the search route the «outcome» field is the model's own claim, stored where rule-decided outcomes go. «(from the rules)» marks exact answers; search answers have no marker although 55% of hybrid search answers are wrong (exact: 28%). | 185 hybrid search answers, 102 wrong, all «accepted» | `outcome_by: rules|model`; marker «(model, from 8 retrieved messages, not checked by the rules)». |
| T8 | misleading trace | «Accepted» is stamped on 110 abstentions; the rules strategy looks 100% accepted because 263 unchecked answers (citation None) are left out of the tally. | `bench.py:132` | Citation «n/a» when not answered; count None as «not checked». |
| T9 | missing trace | Conflict answers hide both values and both speakers; `bench.py why` returns empty blockers for unknown and conflict; steps answers carry no memory proof. | `why_paula.txt`, `why_carol.txt` probes | Conflict text «carol said chur (u597); paula said thun (u598)»; list superseding/conflicting memories in why. |
| T10 | missing trace | Not recorded: the 20 candidates and what MMR dropped (only the 8 kept lines), the «superseded/current» labels the model saw, and rejected extraction proposals with their reasons (Llama M: 131/610 rejected, invisible). | `dreamrag_pipeline.py:284-306`; `pipeline.py:232-236` | Store candidates with scores, labels per line, and `build.rejected` in the run file. |
| T11 | misleading trace | Labels don't say whose statement they judge: in Alice's «previous» question the model saw Tara's own city labelled «superseded:livesIn» and answered Winterthur (gold Biel). | recorded prompt for M q26 | Label as «carol livesIn: superseded by u605 (2026-11-13)». |
| T12 | missing trace | Proofs are unreadable: 19 KB of raw F-logic for one city, 206 KB for one gift idea; locations read `<json-source>:166` and shift when a rule file changes. The explorer shows no proof, outcome, labels or scores. | `explain_george.txt`, `explain_gift_alice.txt` | Load rule files by name; render proof summary in the explorer. |
| T13 | missing trace | After a forget, live proofs update, but stored answer traces stay stale with the old citation; explanation rows omit speaker and date. | forget probe on M | Store a memory revision per answer and mark stale traces. |

## 3 · Performance & cost

| ID | Severity | Finding | Evidence | Fix idea |
|---|---|---|---|---|
| P1 | cost | Interpretation is 50 of 65 calls and 66% of the hybrid's cost on M; with gold interpretation the grades are identical (31/8/11) with 15 calls. Luna's interpretation matches gold 50/50. | `M_hybrid_..._goldq.json`; `pipeline.py:240-247` | Cheaper interpreter or a lexical fast path for template questions (needs a re-run). |
| P2 | info | Hybrid cost is flat from S to L: about 1.3 calls, ~410 input tokens, $0.00008 per question. Full history grows 53× ($0.00023 → $0.0121), summary 30× ($0.00031 → $0.0095 incl. build). | bundled runs | Report the split in the README. |
| P3 | cost | Summary vs hybrid: on M summary is +8 correct for $0.0072 per extra correct answer; on L summary is worse (28/0/22 vs 29/10/11) at 113× the cost per question. Sonnet summary 45/50 on M at ~330× the hybrid cost. | bundled runs | Same score → cheaper wins: hybrid. |
| P4 | hidden error | Summary's per-question cost hides its build: real L cost is 18% higher ($0.0095 vs $0.0081 shown; build $0.073 over 121 calls). | `bench.py:110` vs `:126` | Report (cost + build) / graded. |
| P5 | hidden error | Full-history context estimate is 1.5× too low (L: 77k estimated vs 120k real input tokens); Llama's limit is 131k. | `dreamrag_retrieval.py:138-140`; `prices.json:8` | Record provider tokens next to the estimate. |
| P6 | hidden error | Missing answers shrink the denominator: noisy runs show 27/46 and 19/36; contextual reruns lose 2 to 8 questions. Run files with the same options overwrite each other; recorded hashes are never checked. | noise runs at 0.05 / 0.30 | Always print n of total; refuse to compare runs with different hashes or graded counts. |
| P7 | degradation | Build time grows much faster than data: journal load S 16 ms, M 91 ms, L 3.7-4.5 s (37× for 8.7× memories); per-question FrameX time stays 4-7 ms. | bundled run files | Bind the person first in the supersede/conflict joins; dream regularly. |
| P8 | info | Contextual fallback: +5 calls, +11% cost, 0 grade changes on M. | `M_hybrid_..._contextual.json` | Keep strict as default. |

## 4 · Robustness

| ID | Severity | Finding | Evidence | Fix idea |
|---|---|---|---|---|
| R1 | confident wrong | A rejected or dropped newer statement brings back the old value: «I moved to Aarau» rejected (slot noise) → «Hanna livesIn: winterthur», citation accepted. 15 of 19 cited wrong hybrid answers under noise come from correctly rejected rows. Over 20 seeds every wrong rules answer carries an accepted citation. | `--extraction noisy`, seed 7, q4 @0.15; `dreamrag.fx:44-46,51-53` | A rejected proposal about a known person/slot, dated after the current memory, marks the slot «needs clarification». |
| R2 | confident wrong | Hedges and negations pass every check with a weak extractor: Llama turns 31/33 M trap messages into proposals, 23 accepted (13 livesIn hedges, 10 likes from negations). Samuel's current city is a hedge for 160 days, Paula's for 91. The only defence is one line in the extraction prompt (`extract-1.txt:7`), which Luna obeys and Llama ignores. | `--extraction llm --extractor meta-llama/llama-3.1-8b-instruct` | Message-level hedge/negation filter in the acceptance rule (tested with `--memory`: removes all 23, 0 false rejections over gold rows in S/M/L; zero only because the generator has no negated-but-true facts). Domain Expert fix. |
| R3 | confident wrong | Negations and empty values reach gift ideas: the system recommends cilantro to Samuel, who «can't stand» it, and «» for Lena. The grader marks both correct (needs one liked item, ignores extras). | M x-llm q49, q50; `grade.py:51-54` | `AND ?V != ""` in the accept rule; grade gift answers by precision too. |
| R4 | confident wrong | Sentences about someone else get stored for the speaker: «I heard Tara moved to Solothurn» (by Carol) → `carol livesIn solothurn`. 71 third-person gold rows in M are exposed. | noise @0.30, q11 | Reject when the quote names a different known person. |
| R5 | confident wrong | One stray procedure step replaces a whole procedure: «The landlord promised to fix it» → «To renew the parking permit: fix it.» The rules derive `dr#missingStep` for every procedure failure, but the steps route ignores it. | M x-llm q41; `dreamrag.fx:68-77,83-84`; `dreamrag_pipeline.py:240-256` | Accept a step only if the procedure name/step text is in the quote; answer «unclear» when a step is missing (~5 lines). |
| R6 | confident wrong | People are matched by first name only: two people called Rosa share every memory. | probe | Resolve people to ids; reject ambiguous names. |
| R7 | confident wrong | The quote check is a substring test that never ties the value to the quote: one-word quotes like «I» pass. Llama M: 67 accepted rows with a quote of ≤ 1 word, 97 accepted values not in the quote; a third of Llama's accepted memories are false (139/437; Luna 0/339). Lists 5/5 → 0/5 with Llama extraction. | `datamemory.py:130`; `memory.py:331` | Value must occur in the quote (as episodes already require, `dreamrag.fx:111-112`), minimum quote length; dates need a formatter. |
| R8 | wrong abstain | A newer value that is not a known place wipes the right home: «Vevey» (capitalised), «zürich», or an unlisted city supersede the true city and leave «unknown». Llama M: 46 non-place livesIn memories, 2 people end with an empty view. | `dreamrag.fx:51-53`; `dataset-profile.fx:22-23` | Normalise values (casefold, accents, aliases); only a valid value may supersede. |
| R9 | wrong abstain | Birthdays never come round again: dates are compared with the year, so after 2026 there are no reminders or gift ideas (M: 5 → 0). Non-ISO birthdays («18 may 2026») never trigger. | `dataset-profile.fx:30` | Compare month and day (`dr#monthDay` exists in `dreamrag.py`). |
| R10 | confident wrong | Relative time is ignored: «last week», «this month» count as the message date (M 28, L 314 cases). The gold answers make the same choice, so the benchmark cannot see it. | `reltime.py` probe | Let extraction propose a time offset; add event-time questions. |
| R11 | degradation | The hash embedder matches words, not meaning: «I moved to Olten» ranks 485/605 for «Which city does Bob live in now?» (sentence-transformers: 7). Gold evidence in top 20: hash 62/93, sentence-transformers 88/93. Question wording alone swings recall 3× (3 to 10 of 24 people); «Zürich» is split into odd tokens. | `dreamrag_retrieval.py:29-50` | sentence-transformers for search (already recorded for M: hybrid 31 → 34), or query expansion. |
| R12 | degradation | MMR at λ 0.5 treats repeats and paraphrases as duplicates (the lines count/previous need); the forgetting curve plus MMR promotes recent rumours (similarity 20 → 16, rumour 3 → 0). | λ sweep: repeats kept hash 9/20 at 0.5, 18/20 at 0.7; st 20/20 at 0.7 | MMR off for count/previous, or λ 0.7; apply forgetting after MMR. |
| R13 | degradation | Hedges/negations look like real facts to the embedder and are retrieved as evidence (22 trap lines in top 8, hash); the rules' labels tell the model those lines are «current». | `label_truth.py` | Label lines with no accepted memory as «no fact extracted». |
| R14 | hidden error | L without `--max-matches` crashes before the first question: no run file, no grade, and `--strategy all` silently loses rules and hybrid. The README's 50M is overstated (~1.5M works); `--dream rules` makes L fit the default budget. | `README.md:46,73` | Catch the error and write a run file; recommend `--dream rules`. |
| R15 | hidden error | Noise results swing ±6 by seed (rules at 15% noise: mean 19.6, range 14-27); one seed is not a measurement. Fragility order: list > procedure > current > conflict; gift fails safe. | 20-seed sweep | Add `--seed`, report mean and range. |
| R16 | info | Robust to a weak answer model: 81-93% of the hybrid's correct answers come from the rule routes (exact+steps 25/5/5 on M for Luna, Llama and Sonnet). Spread across models: hybrid 4 points, full history and summary 20. On L, Llama hybrid = Luna hybrid (29), Llama full history fails 50/50. Llama returns empty answers on 6/15 M search questions. | bundled runs | Report rule-routed vs search-routed split. |

## 5 · Privacy & control

| ID | Severity | Finding | Evidence | Fix idea |
|---|---|---|---|---|
| C1 | risk | Anyone can write facts about anyone: third-party statements become memories about other people (M1, R4) with the same authority as the person's own words. | `dreamrag.fx:38-42` | Hearsay flag; own statement wins; ask before storing facts about others. |
| C2 | risk | Forget works per message in the rules only; summary and search index keep their copy, and stored answer traces keep citing the forgotten message (T13). | forget probe | Rebuild index/summary after forget; mark stale traces. |
| C3 | risk | Two people with the same first name share all memories (R6). | probe | Person ids. |
| C4 | limit | The agent refuses new facts after 256 claims; L needs about 1,500 even after dreaming (≈ 6×). The benchmark never hits the cap. | computed from archive counts | Dream before the cap; bench option for the cap. |

## 6 · UX / UI

| ID | Severity | Finding | Fix idea |
|---|---|---|---|
| U1 | confusing | Exact answers read like code: «Alice livesIn: lucerne (from the rules).»; gift ideas can contain «», person names or dislikes. | Natural sentence with source: «Alice lives in Lucerne (she said so on 3 Oct, u535).» |
| U2 | confusing | Conflict text hides what conflicts («Statements about carol's livesIn contradict»). | Show both values with speaker and date and ask which one holds. |
| U3 | confusing | «unknown», «please clarify», search-unknown and errors look alike (T4, T5); Llama gives empty answers. | One fixed text per outcome and route. |
| U4 | missing | Users never see the interpretation, so a misread question goes unnoticed (T2). | «I read this as: Bob's current city.» |
| U5 | missing | The explorer (`explore.py`) hides proof, outcome, labels, retrieval scores and rejected proposals (T10, T12). | Render them in the question card. |

## Part B candidates

| Fix | Findings | Size | Expected before → after (M) |
|---|---|---|---|
| **Count route** (Gian) | M2 | route copy + ~20 lines in `dreamrag_pipeline.py` | count 0/0/5 → 5/0/0; 31 → 36 correct; 65 → 60 calls |
| Hedge/negation filter (Domain Expert) | R2, R3, R13 | `--memory` copy of `dreamrag.fx` | Llama extraction: 23 false memories → 0; gold unchanged |
| Hearsay rule + speaker in answer (Auditor) | M1, M3, T1, C1 | rules + answer text | rumour/conflict 0/10 → up to 10/10 (policy change) |
| History route | M4 | like the count route | previous 1/3/1 → 5/0/0 (simulated) |
| Missing step → unclear | R5 | ~5 lines | procedure failures under noise become abstentions |
| Enforce citation verdict (D5) | T3 | small | no change on any hybrid run: not recommended |

Scratch scripts and outputs used for these numbers: `/private/tmp/claude-501/fxwork/` (local, not in the repo).
