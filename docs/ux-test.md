# UX/UI test: "unknown", "please clarify" and the proof

Test category of Hackathon 3, 1 December 2026. Two questions:
1. Does the user understand "unknown", "please clarify" and a proof?
2. Can a developer see what happened?

**Method.** The outputs below are real: the memory's answer pipeline and rules ran offline on the FrameX engine, with
scripted model replies (`/v1/memory/<profile>/ask` returns exactly this record, and the memory panel shows it under
"Das Gedächtnis fragen"). The panel code is `src/framex_agents/static/memory.js:136-161`. A test with real users is
still open; a short protocol for it is at the end.

**Memory used.** Dana: "I live in Zurich." (1 Sep, u1), "I moved to Bern last week." (10 Sep, u2). Bob: "Dana lives in
Basel." (10 Sep, u3), added for the conflict case.

## What the user sees

| Case | Question | Answer text | Outcome | Proof |
|---|---|---|---|---|
| Answered | Where does Dana live? | `Dana lives_in: bern (from the rules).` | answered | 148 lines, cut at 8,192 characters. The first half explains why the router chose the route; the source sentence appears after about 70 lines. |
| Never said | What does Dana like? | `The memory does not say.` | unknown | 81 lines, only about the route. Nothing says why the answer is unknown. |
| Yes/no on an old value | Does Dana live in Zurich? | `The memory does not say.` | unknown | Only about the route. The memory knows Dana moved from Zurich to Bern, and says nothing about it. |
| Conflict | Where does Dana live? (after u3) | `Statements about dana's lives_in contradict; the memory asks for clarification.` | conflict | Only about the route. Neither Bern nor Basel, nor who said them, appears. |
| Search | Did Dana ever mention Zurich? | the answer model's sentence | answered | 12 lines, only about the route. Nothing about how the answer was found. |
| Why not (agent's why) | Why does Dana live in Zurich? | | not derived | Raw JSON with `claim_27f9…[dr#current -> true]` blockers and the hint "Do not invent a missing fact", written for a model. |

## Findings

| ID | Finding | Who | Evidence | Fix idea | Sev |
|---|---|---|---|---|---|
| X1 | **"Unknown" does not say why.** The same sentence covers "nobody ever said it", "it was said but replaced" and "the question did not map to a slot". A user cannot tell an honest gap from a lost fact. | user | outputs above · `dreamrag_pipeline.py:236-237` | Three texts: "Nobody has told me.", "This was true until u2: Dana moved to Bern.", "I could not match the question to what I store." The yes/no case should answer "No, since 10 Sep Dana lives in Bern (u2)." | High |
| X2 | **"Please clarify" hides what to clarify.** The answer names neither the values (Bern, Basel) nor who said them, uses the slot key `lives_in`, and asks no question. Sources are bare ids (u2, u3). | user | outputs above · `dreamrag_pipeline.py:235` | "Dana said on 10 Sep she moved to Bern; Bob said the same day she lives in Basel. Which is right?" with both quotes. | High |
| X3 | **The clarify note gives the wrong reason.** The panel and `view.fx` say "two values in one utterance" ("zwei Werte in einer Aussage"). Here they came from two messages by two people on the same date. | user | `static/memory.js:346`, `dreamrag.py:644`, `dreamrag.py:713` | "Two statements with the same date contradict." | Medium |
| X4 | **The proof starts at the wrong end.** It first proves why the router picked "exact" (question kind, person, view slot), then the answer. The part a user wants, which sentence and quote the fact rests on, is buried and can be cut off by the 8,192-character limit. | user, developer | outputs above · `dreamrag_pipeline.py:183-188` | Show a one-line summary first ("Bern, from u2: «I moved to Bern» by Dana, 10 Sep; replaces u1"), then the fact proof, and the routing proof last and folded. | High |
| X5 | **Unknown, conflict and search answers have no real proof.** Their proof is only the routing. For unknown there is no why-not, for conflict no conflicting memories, for search no retrieved lines. | user, developer | outputs above | Add FrameX's why-not for unknown, the conflicting memories for conflict, and the shown lines with scores for search. | High |
| X6 | **Engine words reach the user.** Route and outcome are shown as raw keys (`exact`, `answered`, `fallback`, `exact, then search`), slots as identifiers (`lives_in`, `age_now_range`), names in lowercase ("dana's"). | user | `static/memory.js:147-150`, `dreamrag_pipeline.py:229` | Labels per outcome and slot (the profile already has descriptions); capitalised names. | Medium |
| X7 | **The German interface answers in English.** The answer texts are fixed English sentences in Python, so a German user reads "The memory does not say." next to "Antwort", "Ergebnis". | user | `dreamrag_pipeline.py:229-237`, `static/i18n.js` | Return an outcome code and let the interface word it in the chosen language. | Medium |
| X8 | **"(from the rules)" sounds certain.** It is attached to rumours and guesses alike; speaker, date and basis are missing (risk R2). | user | `docs/risks.md` R2 | Name source, speaker, date and basis; "possibly" for an assumption. | Medium |
| X9 | **A rejected citation looks like a detail.** "Zitatprüfung: rejected (u7)" is one row under the answer, which is still shown in full (risk R1). | user | `static/memory.js:153` | Show a warning above the answer, or withhold it. | High |
| X10 | **Two numbering schemes.** Answers cite `uN` (every message), while the panel's "Anfrage N" and the agent's why count only messages with proposals. With chit-chat in between, "u7" and "Anfrage 7" are different messages. | user, developer | `dreamrag.py:288-289` vs `dreamrag.py:687-689`, `memory_actions.py:44-48` | One numbering everywhere, and a link from a cited id to its message. | Medium |
| X11 | **Panel questions leave no record.** "Ask the memory" returns the trace to the browser and stores nothing: no journal entry, no log line. After reloading, a developer cannot see what was asked, which route ran or what the model answered. The agent's ask_memory is recorded as a tool call. | developer | `service.py:669-677`, `dreamrag_pipeline.py:413-451` | Store each trace (question, interpretation, route, shown lines, model calls, verdict) and list it in the panel. | High |
| X12 | **The trace has more than the panel shows.** Retrieved lines and scores, the lines shown to the answer model, model calls with tokens and latency, and FrameX time are in the record but not displayed. | developer | `dreamrag_pipeline.py:145-148`, `static/memory.js:146-154` | A folded "Details" block with these fields. | Medium |
| X13 | **Why-not is unreadable.** Raw JSON with generated claim ids and model-directed hints. | user, developer | outputs above · `memory_actions.py:163` | Translate blockers into sentences: "u1 «I live in Zurich» was replaced by u2 on 10 Sep." | Medium |
| X14 | **The agent rephrases the receipt.** In chat, the user sees the agent model's own wording of the memory's answer. Whether it keeps "unknown" apart from "no" depends on a prompt sentence. | user | `assistant.py:35-39` (DREAMRAG_KINDS) | Show the memory's outcome as a badge under the chat answer. Not tested here, because it needs a live model. | Medium |

**What already helps a developer:** every decision has a FrameX proof; `~/.framex-agents/memory/<profile>/report.md`
lists each proposal with the rules' verdict; the panel shows the interpretation and the citation verdict;
`bin/framex-chat` shows each step live and has `/why`; `bin/framex-agents show TASK_ID` replays an agent task.

## A five-minute user test

Ask 3 to 5 people who did not build the system. Show only the panel's answer, without explaining it. A task passes
when the person's answer matches the expected one.

| # | Show them | Ask | Expected |
|---|---|---|---|
| 1 | "Never said" output | "Does Dana like anything? What would you tell a friend?" | "Nobody said" (not "no") |
| 2 | "Yes/no on an old value" output | "Did Dana ever live in Zurich?" | They cannot tell; most will guess "no idea". This shows X1. |
| 3 | "Conflict" output | "What should you do next, and what exactly is unclear?" | They name Bern vs Basel. Expect a failure (X2). |
| 4 | "Answered" output with the proof open | "Which sentence is this answer based on? Point to it." | They find «I moved to Bern» within 30 seconds. Time it (X4). |
| 5 | A search answer with a rejected citation | "How much do you trust this answer?" | They notice the warning (X9). |

Record per task: pass or fail, seconds, and the words they used. Run it again after a fix to show the gain.
