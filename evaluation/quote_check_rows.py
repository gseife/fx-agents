"""What the quote check (src/framex_agents/quote_check.py) does to the benchmark's extraction rows.

For every row the old rules accepted (its quote occurs in the message, the person and the slot are known), it counts:
  prevented   a wrong row the new rules block: a false memory that no longer enters
  lost        a correct row (equal to a gold row of that message) the new rules block
  false left  a wrong row that still passes
Gold rows are correct by construction, so every gold row blocked would be a false rejection. No engine and no model:
the measurements are plain Python. See docs/improvement-quote-check.md.

    uv run python evaluation/quote_check_rows.py
"""
import collections
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "evaluation/dreamrag"), str(REPO / "src")]

import datamemory  # noqa: E402
from framex_agents import quote_check  # noqa: E402

SLOTS = {"livesIn", "worksAt", "birthday", "likes"}  # dataset-profile.fx
EXTRACTORS = (("llama-8b", "meta-llama--llama-3.1-8b-instruct"), ("gpt-luna", "openai--gpt-6-luna"))


def norm(value):
    return " ".join(quote_check._words(str(value)))


def blocked(text, row):
    """The reasons the new rules give for a row (the benchmark's rows state no basis, so a hedge blocks)."""
    f = quote_check.measure(text, str(row.get("quote", "")), str(row.get("value", "")))
    return [name for name, bad in (("wholeWords", f["wholeWords"] is False), ("valueInQuote", f["valueInQuote"] is False),
                                   ("question", f["question"]), ("negated", f["negated"]), ("hedged", f["hedged"])) if bad]


def main():
    print(f"{'dataset':8}{'extraction':11}{'rows':>6}{'accepted before':>17}{'prevented':>11}{'lost':>6}{'false left':>12}"
          "   prevented by")
    for size in "SML":
        folder = REPO / f"evaluation/dreamrag/datasets/{size}"
        people = set(re.findall(r"^(\w+):dr#Person", (folder / "vocabulary.fx").read_text(), re.M))
        utterances = [json.loads(line) for line in (folder / "conversation.jsonl").read_text().splitlines() if line]
        by_uid = {u["uid"]: u for u in utterances}
        sources = {"gold": {u["uid"]: u["gold_rows"] for u in utterances}, "noisy": datamemory.noisy_rows(utterances, 0.15, 7)}
        for name, slug in EXTRACTORS:
            if (folder / f"extractions-{slug}.jsonl").exists():
                sources[name] = datamemory.recorded_rows(folder / f"extractions-{slug}.jsonl")
        for name, rows in sources.items():
            count, reasons = collections.Counter(), collections.Counter()
            for uid, proposed in rows.items():
                u = by_uid[uid]
                truth = {(g.get("subject"), g.get("slot"), norm(g.get("value"))) for g in u["gold_rows"] if "slot" in g}
                for row in proposed:
                    if row.get("kind") == "step" or "slot" not in row:
                        continue
                    count["rows"] += 1
                    quote = str(row.get("quote", ""))
                    if not (quote and quote in u["text"] and row.get("subject") in people and row.get("slot") in SLOTS):
                        continue  # the old rules reject it already
                    count["accepted before"] += 1
                    why = blocked(u["text"], row)
                    correct = (row.get("subject"), row.get("slot"), norm(row.get("value"))) in truth
                    if why and correct:
                        count["lost"] += 1
                    elif why:
                        count["prevented"] += 1
                        reasons.update(why)
                    elif not correct:
                        count["false left"] += 1
            print(f"{size:8}{name:11}{count['rows']:>6}{count['accepted before']:>17}{count['prevented']:>11}"
                  f"{count['lost']:>6}{count['false left']:>12}   {dict(reasons) or ''}")


if __name__ == "__main__":
    main()
