"""Offline evidence coverage, prompt bytes and latency for automatic DreamRAG recall."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter

import datamemory
from framex.tools import decode
from framex_agents.dreamrag_recall import rank, select
from framex_agents.memory import encode
from grade import grade

CANDIDATES = (4, 8, 12, 16, 24, 32, 64, 96, 128, 256)
BYTE_LIMIT = 16 * 1024
SNAPSHOT = "view_" + "0" * 32


def size(view):
    return len(encode(view | {"snapshot": SNAPSHOT}).encode("utf-8"))


def percentile(samples, fraction):
    return sorted(samples)[math.ceil(len(samples) * fraction) - 1]


def blank_view():
    return dict(version="praxis-memory-1", kind="dreamrag", profile="benchmark", revision=1,
                policy_sha256="0" * 64, schema={}, people={}, claims=[], states={}, clarify=[], conflicts=[],
                needs_clarification=False, procedures={}, scope="Selected profile and slots only.")


def dataset_view(folder, binary):
    started = perf_counter()
    utterances, questions, _ = datamemory.load_dataset(folder)
    extraction = datamemory.extraction(utterances, "gold")
    view = blank_view()
    slots = ("livesIn", "worksAt", "birthday", "likes", "giftIdea")
    view["schema"] = {slot: "many" if slot in ("likes", "giftIdea") else "single" for slot in slots}
    step_orders = {}
    with datamemory.Memory(folder, extraction, binary=binary, max_matches=20_000_000) as memory:
        def bindings(query):
            result, _ = memory.query(query)
            return [{key: decode(value) for key, value in row.items()} for row in result.get("bindings", [])]

        for slot in slots:
            for row in bindings(f"?Person:dr#Person[{slot} -> ?Value]"):
                view["people"].setdefault(row["Person"], {}).setdefault(slot, []).append(str(row["Value"]))
        for person in view["people"].values():
            for values in person.values():
                values.sort()
        current = {row["M"] for row in bindings("?M[dr#current -> true]")}
        conflicted = {row["M"] for row in bindings("?M[dr#conflicted -> true]")}
        superseded = {row["M"] for row in bindings("?M[dr#superseded -> true]")}
        view["clarify"] = sorted(({"about": row["X"], "slot": row["S"].removeprefix("slot#")} for row in
                                   bindings("?X[dr#needsClarification -> ?S]")), key=lambda row: (row["about"], row["slot"]))
        view["needs_clarification"] = bool(view["clarify"])
        for order, utterance in enumerate(utterances, 1):
            claims, _ = datamemory.proposals(utterance, extraction[utterance["uid"]])
            for claim in claims:
                packed = {key: claim[key] for key in ("id", "source", "about", "key", "value", "quote")}
                packed.update(source_order=order, basis="stated", status="accepted under the memory policy",
                              source_sha256=sha256(utterance["text"].encode()).hexdigest())
                if claim["id"] in current:
                    view["claims"].append(packed)
                if claim["id"] in conflicted:
                    view["conflicts"].append(packed)
        for row in bindings("?R[dr#name -> ?Name; dr#currentStep -> ?S] AND "
                            "?S[dr#stepNo -> ?Number; dr#stepText -> ?Text; dr#fromUtterance -> ?Source]"):
            name = row["Name"]
            proc = view["procedures"].setdefault(name, {"steps": [], "unclear": False, "missing": []})
            proc["steps"].append({"step": int(row["Number"]), "text": row["Text"]})
            step_orders[name] = max(step_orders.get(name, 0), int(row["Source"][1:]))
        for row in bindings("?R[dr#name -> ?Name; dr#procedureUnclear -> true]"):
            view["procedures"][row["Name"]]["unclear"] = True
        for row in bindings("?R[dr#name -> ?Name; dr#missingStep -> ?Missing]"):
            view["procedures"][row["Name"]]["missing"].append(int(row["Missing"]))
        for proc in view["procedures"].values():
            proc["steps"].sort(key=lambda step: (step["step"], step["text"]))
    return view, step_orders, questions, superseded, (perf_counter() - started) * 1000


def evidence(question, view, superseded):
    structured = question["structured"]
    if question["type"] in ("current", "rumour", "list", "gift", "conflict"):
        person, slot = structured["person"], structured["slot"]
        if question["type"] == "conflict":
            if {"about": person, "slot": slot} not in view["clarify"]:
                return None
            return sorted(row["id"] for row in view["conflicts"]
                          if (row["about"], row["key"]) == (person, slot) and row["id"] not in superseded)
        values = view["people"].get(person, {}).get(slot, [])
        if values and grade(question, {"status": "answered", "values": values})[0] == "correct":
            return values
    elif question["type"] == "procedure":
        proc = view.get("procedures", {}).get(structured["procedure"])
        if proc and not proc["unclear"]:
            values = [step["text"] for step in proc["steps"]]
            if grade(question, {"status": "answered", "values": values})[0] == "correct":
                return proc
    return None


def fixture():
    view = blank_view()
    view["schema"] = {"residence": "single"}
    for index in range(180):
        name = "lin" if index == 0 else f"traveller{index}"
        value = "Bern" if index == 0 else f"Zurich district {index}"
        view["people"][name] = {"residence": [value]}
        view["claims"].append(dict(id=f"f{index}", source=f"s{index}", source_order=index, about=name,
                                   key="residence", value=value, quote=f"{name} lives in {value}",
                                   source_sha256="0" * 64, basis="stated", status="accepted"))
    view["procedures"] = {"renew permit": {"steps": [{"step": 1, "text": "form P2"}, {"step": 2, "text": "fee"}],
                                          "unclear": False, "missing": []}}
    view["needs_clarification"] = True
    view["clarify"] = [{"about": "kai", "slot": "residence"}]
    view["conflicts"] = [{"about": "kai", "key": "residence", "id": "kai1", "value": "Basel"},
                         {"about": "kai", "key": "residence", "id": "kai2", "value": "Geneva"}]
    questions = [
        dict(type="current", text="Where does Lin live?", structured={"person": "lin", "slot": "residence"},
             gold={"value": "Bern"}),
        dict(type="procedure", text="How do I renew my permit?", structured={"procedure": "renew permit"},
             gold={"steps": ["form P2", "fee"]}),
        dict(type="conflict", text="Where does Kai live?", structured={"person": "kai", "slot": "residence"},
             gold={}),
    ]
    return view, {"renew permit": 100}, questions


def sweep(binary):
    covered = {k: Counter() for k in CANDIDATES}
    bytes_by_k = {k: [] for k in CANDIDATES}
    baseline, eligible, ranks, framex = [], Counter(), [], {}
    skipped = Counter()

    def measure(view, orders, questions, superseded=()):
        for question in questions:
            kind = question["type"]
            expected = evidence(question, view, superseded)
            if expected is None:
                skipped[kind] += 1
                continue
            eligible[kind] += 1
            baseline.append(size(view))
            started = perf_counter()
            ranked = rank(view, question["text"], orders)
            ranks.append((perf_counter() - started) * 1000)
            for k in CANDIDATES:
                recalled, _, _ = select(view, ranked, SNAPSHOT, BYTE_LIMIT, k, superseded=superseded)
                encoded = size(recalled)
                assert encoded <= BYTE_LIMIT
                bytes_by_k[k].append(encoded)
                covered[k][kind] += evidence(question, recalled, superseded) == expected

    for label in ("S", "M", "L"):
        view, orders, questions, superseded, framex[label] = dataset_view(datamemory.HERE / "datasets" / label, binary)
        measure(view, orders, questions, superseded)
    measure(*fixture())
    chosen = min(CANDIDATES, key=lambda k: (-sum(covered[k].values()), k))
    return {"top_k": chosen, "eligible": eligible, "skipped": skipped,
            "full_median_bytes": median(baseline), "full_p95_bytes": percentile(baseline, .95),
            "framex_projection_ms": {label: round(value, 2) for label, value in framex.items()},
            "framex_projection_p95_ms": round(percentile(list(framex.values()), .95), 2),
            "ranking_p95_ms": round(percentile(ranks, .95), 2),
            "sweep": {k: {"covered": sum(covered[k].values()), "by_type": covered[k],
                          "median_bytes": median(bytes_by_k[k]), "p95_bytes": percentile(bytes_by_k[k], .95)}
                      for k in CANDIDATES}}


if __name__ == "__main__":
    binary = datamemory.ROOT / ".venv/bin/framex"
    print(json.dumps(sweep(Path(binary)), indent=2, sort_keys=True))
