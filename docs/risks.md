# Risk register: the FrameX-Agents memory

Possible risks of the system as it is on 1 December 2026, for Coding Part A of Hackathon 3 (collect findings, group,
prioritise, pick fixes). The focus is the DreamRAG memory: what gets stored, what the current view says, what forgetting
removes, how answers are proved, and who can read or change the memory. Availability and the benchmark follow at the end.

**How it was checked.** The whole repository was read: memory, rules, router, service, browser, start scripts, tools and
the benchmark. 22 of the 46 risks were reproduced with [`evaluation/risk_checks.py`](../evaluation/risk_checks.py): the
real FrameX engine (built from the pinned commit) and the real rules, with scripted model replies, so no key and no live
model call. The existing 57 DreamRAG tests pass on the same engine. A scripted check proves that the rules and the code
*accept* a bad proposal; it does not measure how often a real model makes one.

**Legend.**
- **ID:** the letter is the group. W: false facts get stored. U: the current view goes wrong. F: forgotten facts still
  answer. R: answers and their proof. A: access control and privacy. V: availability and scale. E: what the benchmark
  can show.
- **Evidence:** ✔ means reproduced by the check with the same ID. "code" means found by reading. "slide" means taken
  from the hackathon briefing and not re-run. Paths are relative to `src/framex_agents/` unless they start with a folder
  of the repository root.
- **Kind** follows the prep sheet: *model decides* (a model decides what the rules should decide), *weak evidence*,
  *unused check* (a check that nothing depends on), *missing policy*. Further kinds: *trust boundary*, *privacy*,
  *robustness*, *validity*.
- **Sev:** High, Medium or Low in the default setup of `bin/startagent.sh`: open people, the DreamRAG profile
  preselected with permission to remember, models through OpenRouter.

## What hurts most

1. **The quote does not prove the fact (W1, W2, W3). Fixed, see [the quote check](improvement-quote-check.md).** Any substring of the request counts as the quote, and the value
   is never compared with it, so negations, "maybe" and questions become facts. Fix: Python measures "value occurs in
   the quote" and flags negation, modal words and questions; one rule rejects. Where: a changed rule plus a measurement.
2. **A rumour or a guess replaces the person's own word (U1, U5).** Supersession compares dates only and ignores the
   basis. Fix: a person's own statement beats reports, and an assumption never supersedes. Where: a changed rule. The
   speaker field is self-declared, so record who entered it.
3. **A failed citation check changes nothing (R1).** The verdict "rejected" is recorded, and the answer is delivered
   anyway. Fix: a rule turns it into outcome "unverified", and the answer is withheld or re-asked. Where: rule and route.
4. **Forgetting misses copies (F3, F4, F1, F2).** The forget request itself is stored and searchable, the conversation
   history keeps the text, paraphrases survive, and withdrawing whole messages revives old values. Fix: claim-level
   withdrawal and redaction in every store. Where: Python and retrieval.
5. **Forgetting or a rule edit can lock the memory (V1, V2).** Both clear the dream archive, so the claim count jumps
   over its bound of 256 and the memory can no longer be read. Teams edit `policies/dreamrag.fx` in Part B. Fix: do not
   count withdrawn claims, keep the archive across migrations. Where: Python.
6. **Sensitive data reaches the model (A2, A3, A4).** "I" or "my" always unlocks the owner's health data, and search and
   drafted rules bypass the filter. Fix: focus decided by topic in a rule, sensitive messages hidden in search. Where:
   rule and retrieval.
7. **Panel corrections are dropped silently (W5).** The extraction prompt asks for "the words used", while places,
   employers and partners need identifiers, so "I moved to Bern" is refused and the old city stays current. Fix:
   generate the prompt from the profile and normalise values. Where: prompt and Python.
8. **Untrusted content can write memory (W8, A6).** Web search, MCP and remembering are on together by default, and
   instruction-like slots steer every later task. Fix: no memory proposals in tasks that read untrusted content.
   Where: rule and configuration.

## W · False facts get stored

W1 to W3 are fixed by the quote check ([improvement-quote-check.md](improvement-quote-check.md)); their checks now
report NOT CONFIRMED.

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| W1 | The quote check proves almost nothing | Any non-empty substring of the request passes, and the value is never compared with the quote. The quote "s" stored `me lives_in paris`. The repository's own test stores `lives_in bern` from the quote "Mia". | weak evidence | ✔ · `memory.py:331`, `policies/dreamrag.fx:38-42`, `tests/test_dreamrag.py:188` | Python states `valueInQuote` (the normalised value occurs in the quote) and a minimum quote length; a rule requires both. (rule) | High, fixed |
| W2 | Negation, "no longer" and "might" become facts | "I can't stand olives" gives likes olives (quote "I can"). "I no longer live in Zurich" gives lives_in zurich. "I might move to Geneva" gives lives_in geneva and replaces the old city. | weak evidence | ✔ | Python flags negation and modal words in the quote's sentence; a rule rejects them, or keeps them as an assumption that never supersedes. (rule) | High, fixed |
| W3 | Questions and hypotheticals are stored | "Is it true that Bob lives in Basel?" gives bob lives_in basel. With memory write on, the agent remembers unasked in every contract mode, and only a prompt sentence says not to remember questions. | model decides | ✔ · `assistant.py:44-46`, `dreamrag.py:61-74` | Python states whether the quote's sentence is a question or a condition; a rule rejects. Make unasked remembering opt-in. (rule) | High, fixed |
| W4 | Open people: any name becomes a person | With `people: "open"` every identifier passes the "known person" check. "Alice" and "Alice Meier" became two people with two cities and no conflict. A typo creates a new person. | weak evidence | ✔ · `profiles/dreamrag/dreamrag.json:3`, `dreamrag.py:199-200` | A person list, or owner confirmation for a new person, plus an alias table the rules read. (profile and rule) | Medium |
| W5 | Panel and CLI messages lose corrections | For this profile the extraction prompt says "Values: the words used" and still says "propose nothing for … dislikes", although dislikes is a slot. Link slots (lives_in, works_at, partner, child …) refuse "Bern" because they need an identifier, so "I moved to Bern" is dropped and zurich stays current. | robustness | ✔ · `dreamrag_pipeline.py:65-73`, `memory.py:316-319` | Build the extraction prompt from the profile (descriptions, identifiers for links); normalise values to lowercase ASCII identifiers before admission. (prompt and Python) | High |
| W6 | A wrong value format disables derived facts silently | A birthday stored as "14 October" instead of MM-DD gives no age at all: no born_year, age_now or range, and no rejection reason. | missing policy | ✔ · `profiles/dreamrag/age.fx` | A format check per slot (birthday MM-DD, years as numbers) with a visible reason. (Python and rule) | Medium |
| W7 | Pasted texts count as the owner's own words | "Take a text into memory" stores the whole text as one message of `me`, and the import prompt assumes "a text the owner wrote about themselves". A pasted e-mail in which Bob writes "I moved to Bern" can become `me lives_in bern`. | missing policy | code · `service.py:637-644`, `dreamrag.py:875-888` | Ask for the author when importing; otherwise speaker unknown and basis assumption. (panel and rule) | Medium |
| W8 | Prompt injection can poison memory for good | The browser preselects web search and MCP, when configured, together with remembering. A fetched page can tell the model what to remember, and any substring of the request passes as the quote (W1). Slots such as response_style and notes then steer every later task. | trust boundary | code, not run against a live model · `static/ui.js:185-192` | No memory proposals in a task that read untrusted content, or W1's value check; show instruction-like slots as data only. (rule and prompt) | High |
| W9 | Old schedules restate old facts | Every scheduled run records its request as a new message dated now, and the agent remembers the facts it states. A schedule written while you lived in Zurich keeps overriding a later move. | missing policy | code · `memory.py:269-276` | Do not record scheduled runs as messages, or turn off unasked remembering for them. (service) | Low |

## U · The current view goes wrong

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| U1 | A rumour or a guess replaces the person's own statement | Bob: "I live in Locarno now" (28 Aug). Emil: "I heard Bob moved to Frauenfeld" (9 Nov). The memory says Frauenfeld (prep sheet D1). The owner's "I think Bob moved to Chur", with basis assumption, wins too: no rule reads the basis. | missing policy | ✔ · `policies/dreamrag.fx:51-53` | Changed supersede rule: a person's own statement beats reports by others; an assumption never supersedes a stated fact. (rule) | High |
| U2 | Dates are compared as text | Any date that looks like ISO is accepted. A message dated 2099 pinned Basel against two later corrections. "Bern", said 3.5 hours after "Basel" in another time zone, lost because the offset is ignored. | weak evidence | ✔ · `dreamrag_pipeline.py:371`, `policies/dreamrag.fx:53` | Reject future dates; normalise every date to UTC with one precision. (Python) | Medium |
| U3 | Message date, not event date | "Last year I lived in Basel" (13 Sep) replaced "I moved to Lucerne" (12 Sep). | missing policy | ✔ | Extraction marks past tense and time phrases; a past statement does not supersede the current one, or goes to a history slot. (prompt and rule) | Medium |
| U4 | Lists only grow | After "I don't like tea anymore" the memory holds likes tea and dislikes tea, both current. | missing policy | ✔ | A later dislikes value supersedes the same likes value and the other way round; "no longer" withdraws a list value. (rule) | Medium |
| U5 | The speaker is self-declared | The panel and the API accept any speaker identifier. Once U1 trusts own statements, anyone can enter a rumour as speaker bob. | trust boundary | code · `dreamrag_pipeline.py:369-370`, `service.py:688-693` | Record who entered a message; trust own statements only from a bound channel. (Python and rule) | Medium |

## F · Forgotten facts still answer

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| F1 | Paraphrases survive forgetting | "Forget that I like hiking" withdrew the message with the value hiking. "hiking in the alps" from another message stayed current, because forget matches values exactly. | weak evidence | ✔ · `memory_actions.py:93-95` | Match normalised and similar values; show the related facts that remain and ask before finishing. (Python and prompt) | High |
| F2 | Forget withdraws whole messages | Forgetting "my partner is Lina" also dropped "I moved to Bern" from the same message, and the older zurich became current again. Forgetting a person's newer statement can also let a rumour win. The repository's tests expect this. | missing policy | ✔ · `memory_actions.py:94-103`, `memory.py:422` | Withdraw single claims, not messages; never revive a superseded value without asking. (rule and Python) | High |
| F3 | The forget request remembers the fact | With memory write on, every request is stored as a message. "Please forget that my therapist is Dr. Keller" stayed active. Search later showed it to the answer model, and the answer "Your therapist is Dr. Keller" was delivered with an accepted citation. | missing policy | ✔ · `memory.py:269-276`, `dreamrag_pipeline.py:427` | Do not store forget requests as messages, or store them withdrawn; hide messages that name a forgotten value from search. (Python and retrieval) | High |
| F4 | The conversation history keeps the forgotten text | A follow-up in the same conversation receives earlier requests and answers in full. A withdrawn source only gets the flag `memory_source_withdrawn`. | unused check | code · `conversation_context.py:55-60` | Replace withdrawn turns with "[forgotten]" in the history. (Python) | High |
| F5 | Session search returns forgotten text | When `allow_session_retrieval` is granted, old requests and answers are searched. Forgotten ones come back with a flag only, and answers that restated the fact are not flagged at all. | unused check | code · `session_retrieval.py:131-147` | Drop or redact hits from withdrawn sources and the answers that restate them. (retrieval) | Medium |
| F6 | Forget is not erase | The text stays in SQLite (messages, proposals, vectors, a memory snapshot per step, chat messages, recorded model calls), in `journal.fx` and `report.md`, in `GET /v1/memory`, in the database copies that `bin/resetagent.sh` keeps, and at the model provider. | privacy | code · `memory.py:403-433`, `static/memory.js:353`, `bin/resetagent.sh:15-19` | An erase mode that deletes or redacts the text in every store and rewrites the files; document the provider's retention. (Python) | High |
| F7 | A drafted rule can read forgotten text | `journal.fx` keeps forgotten messages with their text. The rule `?X[said_text -> ?T] <- ?U:dr#Utterance[dr#speaker -> ?X; dr#text -> ?T]` previewed "My therapist is Dr. Keller." after it was forgotten. | trust boundary | ✔ · `memory_rules.py:97-132`, `dreamrag.py:401` | Rule bodies may read only current memories and view slots; leave the text of withdrawn messages out of `journal.fx`. (rule check) | Medium |
| F8 | Rules can hard-code a fact | A rule body may assign constants (`?V := "10-14"`), so an approved reminder can keep Bob's birthday after the message is forgotten. | weak evidence | code · `memory_rules.py:85-95` | Refuse constants as the head's value; flag rules without a memory condition. (rule check) | Low |

## R · Answers and their proof

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| R1 | A rejected citation is still delivered | The check marks "rejected" when an answer cites lines it was never shown, and the answer is returned anyway (prep sheet D5). The agent gets the verdict but no instruction to withhold. The repository's own test asserts "recorded, not enforced". | unused check | ✔ · `dreamrag_pipeline.py:189-190`, `dreamrag_pipeline.py:334-345`, `assistant.py:842` | A rule: rejected citation gives outcome "unverified"; withhold the answer or ask the answer model again. (rule and route) | High |
| R2 | "(from the rules)" sounds certain | Exact answers end with "(from the rules)" even when the fact is a rumour or an assumption. Speaker, date and basis are not shown. | model decides | ✔ · `dreamrag_pipeline.py:229` | Answer with source, speaker, date and basis; say "possibly" for an assumption. (Python) | Medium |
| R3 | The model's question type picks the route | The interpretation model decides the kind (fact, history, count …). A history question labelled "fact" gets the current value from the exact route. | model decides | code · `policies/dreamrag-route.fx:18-19`, `dreamrag_pipeline.py:132-142` | Rules check cue words (before, used to, how often), or a history route over superseded memories. (route) | Medium |
| R4 | No route for counts, history or "everyone" | These go to search, which keeps 8 varied lines out of 20 (MMR). Repeated statements vanish (prep sheet D3) and many people do not fit. | missing policy | slide and code · `dreamrag_retrieval.py:23`, `dreamrag_retrieval.py:111-123` | A count rule and route, a history route, a list-everyone route. (rule and route) | Medium |
| R5 | The search answer model decides what is current | Rule labels are only hints to the answer model, and an invalid status counts as "answered". | model decides | code · `dreamrag_pipeline.py:326`, `prompts/dreamrag/answer-1.txt` | Map an invalid status to "error"; leave superseded lines out unless the question asks for history. (Python and retrieval) | Low |

## A · Access control and privacy

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| A1 | No sign-in for local programs | The API on 127.0.0.1 needs no credential. Any program or OS user on the machine can read every chat and memory, sensitive slots and forgotten text included. It can also forget, reset, apply rules, add messages as anyone, run agents and approve prepared MCP writes. Other websites are blocked well (exact Host, Origin, Sec-Fetch-Site, JSON only). | trust boundary | code · `service_http.py:106-117`, `docs/service.md` | A random token per start (a cookie for the browser, a header for the API), or a Unix socket with file permissions. (service) | Medium, High on shared machines |
| A2 | The sensitive-slot filter is a word test | "I", "my" and "me" always put the owner in focus, so the owner's therapist reached the model for "Write my weekly plan". "Will" names a person called will, and "Alice" also names alice_meier. | weak evidence | ✔ · `dreamrag.py:262-276` | Show a sensitive slot only when the request is about that topic, decided by a rule, not by a name match. (rule) | High |
| A3 | Search bypasses the sensitive filter | Search hides only messages with a current, extracted sensitive claim. "Dana told me her depression is getting worse every week", with no health claim, went to the answer model. | weak evidence | ✔ · `dreamrag_pipeline.py:425-427` | Mark messages as sensitive, not only claims (any sensitive proposal or keyword), and hide them unless the person is in focus. (retrieval and rule) | High |
| A4 | Drafted rules bypass the sensitive filter | A derived slot that reads `slot#health` is shown for everyone. "alice care_note diabetes" appeared while her health slot was withheld. | trust boundary | ✔ · `dreamrag.py:214-222`, `memory_rules.py:97-132` | Derived slots that read sensitive slots inherit the focus condition, or the rule check refuses them. (rule check) | Medium |
| A5 | Forget and "start over" skip the write ceiling | With `allow_memory_write: false` a new message is refused, but forget and reset still run. | trust boundary | ✔ · `service.py:593-612`; the other checks at `service.py:583`, `623`, `659`, `686` | Apply the same check. (service) | Medium |
| A6 | Remembering is on by default | `bin/startagent.sh` sets `allow_memory_write` to true on every start, even after you turned it off. The browser preselects the DreamRAG profile with remembering, plus web search and MCP. | missing policy | code · `bin/startagent.sh:136`, `static/ui.js:185-192` | Keep the existing setting; make remembering opt-in per request. (configuration) | Medium |
| A7 | Memory receipts leak other facts | Forget's receipt lists every fact of the withdrawn messages, other people's sensitive slots included. Why shows 300 characters of the raw message. | weak evidence | code · `memory_actions.py:62`, `memory_actions.py:100-103` | Filter receipts through the same focus rule. (Python) | Low |
| A8 | Memory content leaves the machine | Every step sends the memory view, and search sends message lines, to the model provider: OpenRouter by default, or any model in the selectable list from several providers. A neural embedder sends every message to the embedding endpoint. | privacy | code · `bin/startagent.sh:81`, `bin/startagent.sh:139-141`, `dreamrag_retrieval.py:58-75` | Restrict providers for profiles with sensitive slots or use a local model; record it in a data-processing note. (configuration) | Medium |
| A9 | Any local program can approve an MCP write | The approval needs only the proposal hash, which the same API returns. | trust boundary | code · `mcp_write_service.py:74-90` | Tie the approval to A1's token and a user action. (service) | Low |

## V · Availability and scale

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| V1 | Forgetting one message can lock the memory | Forget clears the dream archive, so archived claims count again against the bound of 256. With 260 claims, 249 of them archived, one forget made reading, dreaming and remembering fail. | robustness | ✔ · `memory.py:425`, `dreamrag.py:478` | Do not count withdrawn claims; dream again before reading; bound active claims only. (Python) | High |
| V2 | Editing the rules can lock the memory too | A changed `policies/dreamrag.fx` triggers an automatic migration that also clears the archive, with the same failure. Teams edit this file in Part B. | robustness | ✔ · `memory.py:102-105`, `memory.py:126` | Keep the archive across migrations, or dream right after migrating. (Python) | Medium |
| V3 | A rebuilt engine refuses every memory | Profiles store the hash of the engine binary. A rebuilt or updated FrameX gives "use the original engine", so a database copied to a teammate's machine may not open. | robustness | code · `memory.py:100-101` | Store the engine version instead of the binary hash, or offer a migration. (Python) | Low |
| V4 | Hard limits count forgotten items | At most 256 proposals, forgotten ones included (rejected ones until a dream), and 512 recorded requests; after that, requests are silently no longer recorded. Forgetting never frees room. | robustness | code · `dreamrag.py:35-48`, `memory.py:269` | Count active items only; tell the user when recording stops. (Python) | Medium |
| V5 | It does not scale to the L dataset | Supersession compares every pair of statements per person and slot ("match limit exceeded" on 6,000 messages). The full history overflows the small model's context. | robustness | slide · `policies/dreamrag.fx:51-57` | Keep only the latest memory per slot in the program; consolidate before reading. (rule and Python) | Medium |

## E · What the benchmark can show

These matter for Coding Part B, which has to show a gain in a test.

| ID | Risk | What goes wrong | Kind | Evidence | Fix idea (where) | Sev |
|---|---|---|---|---|---|---|
| E1 | The benchmark extracts perfectly by default | With `extraction: "gold"` no model extracts, so W1 to W3, W5 and W6 cannot show up. | validity | code · `evaluation/dreamrag/pipeline.py:47` | Report gold and model extraction side by side. | Medium |
| E2 | No question type for the risky cases | S, M and L ask current, rumour, conflict, list, never, previous, count, free, procedure and gift. Nothing asks about forgetting, negation, "maybe", sensitive slots, access or dates. | validity | data · `evaluation/dreamrag/datasets/*/questions.jsonl` | Add question types; `evaluation/risk_checks.py` covers some cases as checks. | Medium |
| E3 | Samples are small | S has 2 questions per type, M and L have 5. One changed answer moves a type by 20 to 50 points. | validity | data | Report counts next to percentages; add cases. | Medium |
| E4 | Grading is lenient | Without values, an answer is correct when the gold word appears anywhere in its text. Free answers match key terms as substrings. | validity | code · `evaluation/dreamrag/grade.py:50`, `evaluation/dreamrag/grade.py:65` | Grade the values, with word boundaries. | Low |
| E5 | The benchmark forgets differently | It removes a forgotten message from the journal entirely; the agent only marks it inactive (F3 to F6). A forgetting result does not transfer. | validity | code · `evaluation/dreamrag/datamemory.py:206` | Forget in the benchmark the way the agent does. | Low |

## Controls that already work

- Every decision has a FrameX proof, and the readable files rerun with the `framex` binary.
- Conflicts abstain instead of guessing (prep sheet D2), and something never said is "unknown" in strict mode.
- Browser attacks on the local API are blocked: exact Host header against DNS rebinding, Origin and Sec-Fetch-Site
  checks, JSON-only bodies.
- The agent's forget needs memory-write permission and the exact words of the request.
- A dream checks that the memory view stays the same before it archives anything.
- Registered commands run in an OS sandbox without network unless a port or host is declared.

## Rerun the checks

```sh
uv sync && sh scripts/install-engine.sh          # once: .venv with the FrameX engine
uv run python evaluation/risk_checks.py --quick  # every check except V1 and V2, a few seconds each
uv run python evaluation/risk_checks.py V1 V2    # about a minute each
```

CONFIRMED means the risk is present. After a fix, the check for that risk should report NOT CONFIRMED, which gives the
before/after comparison Part B asks for.
