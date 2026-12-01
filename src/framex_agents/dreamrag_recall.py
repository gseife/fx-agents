"""Rank the rule-approved memory view and keep the model's recall within budget."""
from copy import deepcopy
from dataclasses import dataclass
import re

from .dreamrag_retrieval import cosine, hash_embed, tokens


def fact_group(person, slot):
    return f"fact:{person}:{slot}"


def procedure_group(name):
    return f"procedure:{name}"


def words(text):
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text.replace("_", " ")


@dataclass(frozen=True)
class Entry:
    group: str
    kind: str
    location: tuple
    text: str
    newest: int
    claims: tuple = ()

    def add_to(self, target, view):
        if self.kind == "fact":
            person, slot = self.location
            target["people"].setdefault(person, {})[slot] = view["people"][person][slot]
            target["claims"].extend(self.claims)
            target["states"].setdefault(slot, "known")
        elif self.kind == "procedure":
            (procedure,) = self.location
            target.setdefault("procedures", {})[procedure] = view["procedures"][procedure]
        else:
            (index,) = self.location
            target.setdefault("episodes", []).append(view["episodes"][index])


def entries(view, step_orders):
    claims = {}
    for claim in view["claims"]:
        claims.setdefault((claim["about"], claim["key"]), []).append(claim)
    for person, slots in view["people"].items():
        for slot, values in slots.items():
            rows = tuple(claims.get((person, slot), ()))
            text = " ".join([person, slot, *values, *(row["quote"] for row in rows)])
            yield Entry(fact_group(person, slot), "fact", (person, slot), text,
                        max((row["source_order"] for row in rows), default=0), rows)
    for name, procedure in view.get("procedures", {}).items():
        text = " ".join([name, *(step["text"] for step in procedure["steps"])])
        yield Entry(procedure_group(name), "procedure", (name,), text, step_orders.get(name, 0))
    for index, episode in enumerate(view.get("episodes", ())):
        text = " ".join(episode[key] for key in ("about", "topic", "detail", "quote"))
        newest = episode["source"].removeprefix("u")
        yield Entry(f"episode:{index:06}", "episode", (index,), text, int(newest) if newest.isdigit() else 0)


def rank(view, request, step_orders):
    query = words(request)
    query_vector = hash_embed(query)
    query_terms = set(tokens(query))
    ranked = []
    for entry in entries(view, step_orders):
        text = words(entry.text)
        overlap = not query_terms.isdisjoint(tokens(text))
        score = max(0, cosine(query_vector, hash_embed(text))) if overlap else 0
        ranked.append((entry, score))
    return sorted(ranked, key=lambda item: (-item[1], -item[0].newest, item[0].group))


def select(view, ranked, snapshot, byte_limit, top_k, *, superseded=()):
    from .memory import encode

    def size(candidate):
        return len(encode(candidate | {"snapshot": snapshot}).encode("utf-8"))

    full = size(view) <= byte_limit
    if full:
        return view, [entry.group for entry, score in ranked[:top_k] if score > 0], False

    result = {key: view[key] for key in ("version", "kind", "profile", "revision", "policy_sha256",
                                         "schema", "needs_clarification", "scope")}
    unresolved = {(item["about"], item["slot"]) for item in view["clarify"]}
    superseded = set(superseded)
    conflicts = [row for row in view["conflicts"]
                 if (row["about"], row["key"]) in unresolved and row["id"] not in superseded]
    result.update(people={}, claims=[], states={}, clarify=view["clarify"], conflicts=conflicts,
                  recall={"partial": True, "included": 0, "omitted": len(ranked)})
    for conflict in view["clarify"]:
        result["states"][conflict["slot"]] = "conflict"
    if size(result) > byte_limit:
        result.update(clarify=[], conflicts=[], states={})
        result["recall"]["conflict_details_omitted"] = True
        return result, [], True

    used = []
    included = 0
    for entry, score in ranked:
        if included == top_k:
            break
        candidate = deepcopy(result)
        entry.add_to(candidate, view)
        candidate["recall"].update(included=included + 1, omitted=len(ranked) - included - 1)
        if size(candidate) > byte_limit:
            continue
        result = candidate
        included += 1
        if score > 0:
            used.append(entry.group)
    return result, used, False


def gate(policy):
    ready = "?S[readyForModel -> true] <- ?S[memoryConflict -> true] AND memoryMode[writable -> true]."
    gated = """?S[readyForModel -> true] <- ?S[memoryConflict -> true] AND memoryMode[writable -> true]
    AND ?R[tool#arg1 -> ?S; tool#name -> "_praxis_recall"; tool#status -> "succeeded";
           result("conflictDetailsOmitted") -> false].
outcome[verdict -> "awaiting_user"; answer -> ?Question] <- memoryMode[writable -> true]
    AND ?R[tool#name -> "_praxis_recall"; tool#status -> "succeeded"; result("conflictDetailsOmitted") -> true;
           result("question") -> ?Question]."""
    if policy.count(ready) != 1:
        raise ValueError("DreamRAG recall requires the assistant's memory conflict rule")
    return policy.replace(ready, gated)
