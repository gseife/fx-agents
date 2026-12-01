# FrameX-Agents

FrameX-Agents is a hybrid agent framework: a **language model proposes** the next action, and
**FrameX rules decide** whether it is allowed, whether the task continues, whether it is really
complete and when it stops. The host carries out only what the rules admitted and records every
step in a journal, so each result can be inspected, explained and replayed.

It runs locally: a browser interface, a terminal client and a command line, with a memory whose
decisions are readable rules, tools in an OS sandbox, schedules, and rule files you can change
safely.

## Hackathon 3 submission

**Team:** EvoSym

| Member | Role | Part B branch |
|---|---|---|
| Gian Seifert | Developer (memory flow and cost) | `gian` |
| Cyril Gabriele | Domain Expert | TODO |
| Filipp | Auditor | TODO |

**Project overview.** We analysed the DreamRAG memory of a personal assistant (remember, answer,
dream; see [memory](docs/memory.md)), sorted our findings into the six categories, and each member
improved one feature and measured it before and after. Setup and run instructions: [Setup](#setup)
and [Hackathon 3: the DreamRAG memory](#hackathon-3-the-dreamrag-memory) below.

### Declaration of AI use

- **Coding agent:** Claude Code with Claude Opus 5.5 (`claude-opus-5-5`), used by Gian to run and
  trace the system, write probe scripts, draft the Part A findings, and implement and test the
  Part B change. Every number in the findings comes from a run we can reproduce with the commands
  given there; we reviewed the agent's output before committing it. Cyril and Filipp: TODO tool and model.
- **Language model inside the system:** `openai/gpt-6-luna` only, with the team's key and only for
  runs marked `--live`. It is the default in `evaluation/dreamrag/bench.py` (`--model`) and
  `evaluation/dreamrag/pipeline.py` (`DEFAULTS`). All other runs replay recorded model calls offline.
  The team key was not used by the coding agent.

### Checkpoint A (Coding Part A)

Photo of our team board at the end of A2 (categories in order, notes grouped and ordered, fix ideas
next to the top items):

![Team board](docs/part-a-board.jpg)

Category order, as numbered on the board: 1 Memory quality, 2 Trust & explainability, 3 Performance &
cost, 4 Robustness, 5 Privacy & control, 6 UX / UI. Detailed findings with evidence:
[docs/gian/part-a-findings.md](docs/gian/part-a-findings.md).

One comment per person, the feature each of us improves:

- **Gian:** who said it. A rumour replaces what a person said about themselves (rumour 0/0/5 on M),
  and their own word against a same-day report is always a «conflict» (conflict 0/5/0). A person's
  own statement should outrank what others say about them.
- **Cyril:** TODO
- **Filipp:** TODO

### Coding Part B (per person)

**Gian:** a person's own statement outranks what others say about them; the citation verdict «by
rules» for the rule routes; `fixed` slots for a birthday. What changed and why, the files, the
before / after per question type, what got worse and the run files:
[docs/gian/fixes.md](docs/gian/fixes.md).

**Cyril: TODO.** Same four points.

**Filipp: TODO.** Same four points.

## Setup

You need [uv](https://docs.astral.sh/uv/), Python 3.11+ and a Rust toolchain
([rustup](https://rustup.rs)) to build the FrameX engine.

```sh
uv sync                          # .venv with the FrameX client and framex_agents
sh scripts/install-engine.sh     # builds the FrameX engine into .venv/bin/framex
cp .env.example .env             # then put your OPENAI_API_KEY into .env
sh bin/startagent.sh             # opens http://127.0.0.1:8795
```

Stop it with `sh bin/stopagent.sh`. The FrameX core (Rust engine and Python client) is not part of
this repository; it comes from the public release <https://gitlab.com/ds-unisg/framex-core>, pinned
to one commit in `pyproject.toml`.

## Using it

- **Browser** (<http://127.0.0.1:8795>):
  - **Chats:** give the agent work, with permissions per task.
  - **Agents:** pre-configured requests.
  - **Schedules:** recurring work and an inbox.
  - **Settings:** language, rule files, memory.
- **Terminal:** `bin/framex-chat` shows every step live: the model's proposal, the rules'
  decision, and the data that left the computer.
- **Command line:**

```sh
set -a; . ./.env; set +a
bin/framex-agents ask "Read notes.txt and create summary.txt" --workspace ~/files --allow-write
bin/framex-agents show TASK_ID
```

Reading the workspace is always allowed. Creating or changing files, web search, tools and memory
are granted per request.

## Hackathon 3: the DreamRAG memory

The memory of the System overview (remember · answer · dream) is the agent's DreamRAG memory
([memory](docs/memory.md)); [`evaluation/dreamrag/`](evaluation/dreamrag/README.md) measures it on the
datasets S, M and L with six strategies. After the setup above (`uv sync` and the engine), it runs
**offline from recorded model calls**, without a key:

```sh
uv run python evaluation/dreamrag/bench.py run --dataset S --strategy all -v
uv run python evaluation/dreamrag/bench.py report evaluation/dreamrag/runs/M_*.json
uv run python evaluation/dreamrag/explore.py          # http://127.0.0.1:8797/
```

Live runs (a new prompt, new retrieval settings, your own data) need your team's key, in
`OPENAI_API_KEY` or `OPENROUTER_API_KEY`, and `--live`; only `openai/gpt-6-luna` is allowed. Label every
live run as such.

## Documentation

| Document | Content |
|---|---|
| [Architecture](docs/architecture.md) | How the loop works: proposals, rules, execution, journal, statuses |
| [Configuration](docs/configuration.md) | Models and keys, permissions, `service.json`, where data is stored |
| [Rules](docs/rules.md) | F-Logic basics, the agent's policies, your own rule files, agent specifications |
| [Memory](docs/memory.md) | Key/value memory and DreamRAG, the system overview's memory: remember, answer through a rules router, dream |
| [Tools](docs/tools.md) | Files, commands, web search and citations, skills, MCP |
| [Service](docs/service.md) | Browser, terminal client, schedules, HTTP API |
| [Development](docs/development.md) | Tests and how to extend the agent |
| [Examples](examples/README.md) | Tool templates |
| [Evaluation](evaluation/README.md) | Paired evaluator, the τ²-bench gate and the DreamRAG benchmark |

## Repository layout

```
framex-agents/
├── bin/                 framex-agents (CLI), framex-chat (terminal),
│                        startagent.sh / stopagent.sh / resetagent.sh
├── src/framex_agents/   the program (Python package)
│   ├── policies/        the agent's FrameX rules (*.fx); assistant.fx is the main policy
│   ├── profiles/        the DreamRAG memory profile startagent.sh sets up
│   ├── static/          the browser interface
│   └── *.py             runtime and journal, assistant, model adapters, service, memory, tools
├── docs/                the documentation above
├── tests/               offline tests (test_*.py, test_browser.cjs)
│   ├── fixtures/        recorded test data, analysis datasets
│   └── helpers/         fake servers the tests start
├── examples/            tool templates (commands/)
├── evaluation/          paired evaluator, LLM judges, τ²-bench gate (tau2/)
├── skills/              skill packages (guidance the model loads when a skill is selected)
└── scripts/             install-engine.sh, verify-agents.sh, setup-analysis-env.sh
```

## Tests

```sh
sh scripts/verify-agents.sh                    # all offline tests: scripted model, real engine, no key
uv run python tests/test_dreamrag.py            # one file
```

## License

MIT, see [LICENSE](LICENSE).
