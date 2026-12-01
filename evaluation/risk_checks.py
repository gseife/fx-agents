"""Offline checks for the risks in docs/risks.md: the real FrameX engine and rules, scripted model replies.

Each check builds a fresh temporary memory and tries to reproduce one risk. CONFIRMED means the risk is
present in the code as it is now. After a fix, the check for that risk should report NOT CONFIRMED, so the
same run gives a before/after comparison. Nothing calls a model provider and nothing is written to the
repository or to ~/.framex-agents.

    uv run python evaluation/risk_checks.py                 # every check (V1 and V2 take about a minute each)
    uv run python evaluation/risk_checks.py W1 F3 --quick   # some checks; --quick skips V1 and V2
    uv run python evaluation/risk_checks.py --binary PATH   # another FrameX engine than .venv/bin/framex

Unless a check says otherwise, the memory is the DreamRAG profile that bin/startagent.sh sets up: open people,
the slots of profiles/dreamrag/dreamrag.json (places, employers and partners are links to things), sensitive
health and therapist, and the rules age.fx and graph.fx.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
import traceback
import uuid
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src")]

from framex_agents import memory, dreamrag, dreamrag_pipeline, memory_actions, memory_rules  # noqa: E402

PROFILE_DIR = REPO / "src/framex_agents/profiles/dreamrag"
BINARY = REPO / ".venv/bin/framex"  # set by main()
SLOW = {"V1", "V2"}


class FakeModel:
    """Scripted replies for the model boxes (extraction, interpretation, answer), in order."""
    replies, seen = [], []

    def __init__(self, provider):
        pass

    def complete(self, prompt, context, schema=None):
        FakeModel.seen.append((prompt, context))
        return type("Reply", (), {"proposal": FakeModel.replies.pop(0), "tokens": {"input": 1, "output": 1}})()


def startagent_schema():
    stored = json.loads((PROFILE_DIR / "dreamrag.json").read_text())
    rules = "\n".join((PROFILE_DIR / name).read_text() for name in ("age.fx", "graph.fx"))
    return stored | {"kind": "dreamrag", "extension": rules}


class Memory:
    """A fresh SQLite memory with one DreamRAG profile."""

    def __init__(self, schema=None, profile="dreamrag"):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.profile = profile
        self.db = sqlite3.connect(self.root / "state.sqlite", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        memory.tables(self.db)
        memory.initialize(self.db, profile, schema or startagent_schema(), BINARY)

    def binding(self):
        return memory.bind(self.db, self.profile, None, BINARY)

    def say(self, goal, *proposals):
        """One agent request (the goal is the message, speaker me, dated now) and the model's remember proposals."""
        task = {"id": "task_" + uuid.uuid4().hex, "goal": goal}
        results = []
        for n, p in enumerate(proposals):
            about, key, value, quote = p[:4]
            basis = p[4] if len(p) > 4 else "stated"
            result, _ = memory.remember(self.db, task, f"call{n}", self.binding(),
                                        {"key": key, "value": value, "quote": quote}, BINARY, about=about, basis=basis)
            results.append(result)
        return task, results

    def message(self, text, speaker, date, *rows):
        """A message with speaker and date, as the memory panel's 'New message' (POST /v1/memory/P/message)."""
        FakeModel.replies.append({"rows": list(rows)})
        return dreamrag_pipeline.remember_message(self.db, self.profile, text, BINARY, {"model": "scripted"},
                                                  speaker=speaker, said=date)

    def ask(self, question, interpretation, *more, request=None):
        FakeModel.replies.append({"kind": "open", "person": "", "slot": "", "value": "", "procedure": ""} | interpretation)
        FakeModel.replies.extend(more)
        return dreamrag_pipeline.answer(self.db, self.profile, question, BINARY, {"model": "scripted"}, request=request)

    def view(self, request=None):
        return memory.project(self.db, self.binding(), BINARY, request)

    def people(self, request=None):
        return self.view(request)[0]["people"]

    def close(self):
        self.db.close()
        self.tmp.cleanup()


def row(subject, slot, value, quote):
    return {"subject": subject, "slot": slot, "value": value, "quote": quote}


CHECKS = []


def check(identifier, title):
    def register(function):
        CHECKS.append((identifier, title, function))
        return function
    return register


# ---------------------------------------------------------------- W · false facts get stored
@check("W1", "A one-character or unrelated quote satisfies the 'verbatim quote' invariant")
def w1():
    m = Memory()
    _, [a] = m.say("Can you summarise notes.txt?", ("me", "lives_in", "paris", "s"))
    _, [b] = m.say("I have two daughters: Mia and Lina.", ("me", "lives_in", "bern", "Mia"))  # as tests/test_dreamrag.py does
    people = m.people()
    m.close()
    ok = a["accepted"] and b["accepted"] and people.get("me", {}).get("lives_in") == ["bern"]
    return ok, (f"quote 's' for lives_in=paris accepted={a['accepted']}; quote 'Mia' for lives_in=bern "
                f"accepted={b['accepted']}; current view me={people.get('me')}")


@check("W2", "Negations, 'no longer' and 'might' are stored as facts")
def w2():
    m = Memory()
    _, [neg] = m.say("I can't stand olives.", ("me", "likes", "olives", "I can"))
    _, [old] = m.say("I no longer live in Zurich.", ("me", "lives_in", "zurich", "live in Zurich"))
    _, [maybe] = m.say("I might move to Geneva next year.", ("me", "lives_in", "geneva", "move to Geneva"))
    me = m.people().get("me", {})
    m.close()
    ok = neg["accepted"] and old["accepted"] and maybe["accepted"] and me.get("likes") == ["olives"] \
        and me.get("lives_in") == ["geneva"]
    return ok, f"accepted={[neg['accepted'], old['accepted'], maybe['accepted']]}; view me={me}"


@check("W3", "A question becomes a stored fact")
def w3():
    m = Memory()
    _, [r] = m.say("Is it true that Bob lives in Basel?", ("bob", "lives_in", "basel", "Bob lives in Basel"))
    bob = m.people().get("bob")
    m.close()
    return r["accepted"] and bob == {"lives_in": ["basel"]}, f"accepted={r['accepted']}; view bob={bob}"


@check("W4", "Open people: one person splits into several identities without a conflict")
def w4():
    m = Memory()
    m.say("Alice lives in Bern.", ("alice", "lives_in", "bern", "Alice lives in Bern"))
    m.say("Alice Meier moved to Basel.", ("alice_meier", "lives_in", "basel", "Alice Meier moved to Basel"))
    view, _ = m.view()
    focus = dreamrag.mentioned("How is Alice doing?", sorted(view["people"]))
    m.close()
    ok = view["people"].get("alice") == {"lives_in": ["bern"]} \
        and view["people"].get("alice_meier") == {"lives_in": ["basel"]} and not view["clarify"]
    return ok, f"people={view['people']}; clarify={view['clarify']}; in focus for 'How is Alice doing?': {focus}"


@check("W5", "Panel/CLI messages lose corrections: the extraction prompt asks for 'the words used', link slots refuse them")
def w5():
    stored = startagent_schema()
    prompt = dreamrag_pipeline.extract_prompt(list(stored["keys"]), ["(none yet)"])
    m = Memory()
    m.say("I live in Zurich.", ("me", "lives_in", "zurich", "I live in Zurich"))  # the agent's prompt asks for identifiers
    moved = m.message("I moved to Bern.", "me", None, row("me", "lives_in", "Bern", "I moved to Bern"))  # as the prompt asks
    me = m.people().get("me")
    m.close()
    [decision] = moved["rows"]
    contradiction = '"dislikes"' in prompt and "Propose nothing for plans, wishes, dislikes" in prompt
    ok = "Values: the words used." in prompt and not decision["accepted"] and me == {"lives_in": ["zurich"]}
    return ok, (f"prompt says 'Values: the words used.': {'Values: the words used.' in prompt}; prompt offers the slot "
                f"dislikes and forbids dislikes: {contradiction}; 'Bern' accepted={decision['accepted']} "
                f"({decision['reason']}); view me afterwards={me}")


@check("W6", "A birthday stored in words silently disables every derived age")
def w6():
    good, bad = Memory(), Memory()
    for m, birthday in ((good, "10-14"), (bad, "14 October")):
        m.message("My birthday is 14 October and I am 30.", "me", "2026-09-01",
                  row("me", "birthday", birthday, "birthday is 14 October"), row("me", "age_said", "30", "I am 30"))
    g, b = good.people().get("me", {}), bad.people().get("me", {})
    good.close()
    bad.close()
    derived = ("born_year", "age_now", "age_now_range")
    ok = any(k in g for k in derived) and not any(k in b for k in derived)
    return ok, (f"birthday '10-14' derives {({k: g[k] for k in derived if k in g})}; "
                f"birthday '14 October' derives {({k: b[k] for k in derived if k in b})}")


# ---------------------------------------------------------------- U · the current view goes wrong
@check("U1", "A rumour or an 'assumption' replaces the person's own statement")
def u1():
    m = Memory()
    m.message("New address: I live in Locarno now.", "bob", "2026-08-28",
              row("bob", "lives_in", "locarno", "I live in Locarno now"))
    m.message("I heard Bob moved to Frauenfeld.", "emil", "2026-11-09",
              row("bob", "lives_in", "frauenfeld", "Bob moved to Frauenfeld"))
    after_rumour = m.people().get("bob")
    _, [guess] = m.say("I think Bob moved to Chur, not sure.", ("bob", "lives_in", "chur", "Bob moved to Chur", "assumption"))
    after_guess = m.people().get("bob")
    m.close()
    ok = after_rumour == {"lives_in": ["frauenfeld"]} and guess["accepted"] and after_guess == {"lives_in": ["chur"]}
    return ok, f"after Emil's rumour bob={after_rumour}; after an owner's 'assumption' bob={after_guess}"


@check("U2", "Dates are compared as text: a future date pins a value, time zones are ignored")
def u2():
    m = Memory()
    m.message("Alice lives in Basel.", "bob", "2099-01-01", row("alice", "lives_in", "basel", "Alice lives in Basel"))
    m.message("I moved to Bern.", "alice", "2026-12-01", row("alice", "lives_in", "bern", "I moved to Bern"))
    m.say("Alice told me she moved to Lucerne.", ("alice", "lives_in", "lucerne", "she moved to Lucerne"))
    pinned = m.people().get("alice")
    m.close()
    z = Memory()
    z.message("I live in Basel.", "alice", "2026-12-02T01:00:00+00:00", row("alice", "lives_in", "basel", "I live in Basel"))
    z.message("I moved to Bern.", "alice", "2026-12-01T23:30:00-05:00", row("alice", "lives_in", "bern", "I moved to Bern"))
    zoned = z.people().get("alice")  # 23:30 at -05:00 is 04:30 UTC on 2 December, after 01:00 UTC
    z.close()
    ok = pinned == {"lives_in": ["basel"]} and zoned == {"lives_in": ["basel"]}
    return ok, (f"after a message dated 2099 and two later corrections alice={pinned}; with 'Bern' said 3.5 hours "
                f"after 'Basel' in another time zone alice={zoned}")


@check("U3", "Order is the message date, not the time the sentence talks about")
def u3():
    m = Memory()
    m.message("I moved to Lucerne.", "alice", "2026-09-12", row("alice", "lives_in", "lucerne", "I moved to Lucerne"))
    m.message("Last year I lived in Basel.", "alice", "2026-09-13", row("alice", "lives_in", "basel", "I lived in Basel"))
    alice = m.people().get("alice")
    m.close()
    return alice == {"lives_in": ["basel"]}, f"alice={alice}"


@check("U4", "List slots only grow: a retraction adds a contradiction instead of removing the like")
def u4():
    m = Memory()
    m.say("I like tea.", ("me", "likes", "tea", "I like tea"))
    m.say("I don't like tea anymore.", ("me", "dislikes", "tea", "don't like tea"))
    me = m.people().get("me")
    m.close()
    return me == {"likes": ["tea"], "dislikes": ["tea"]}, f"view me={me}"


# ---------------------------------------------------------------- F · forgotten facts still answer
@check("F1", "Forgetting a value leaves a paraphrased copy of the same fact")
def f1():
    m = Memory()
    m.say("I love hiking.", ("me", "likes", "hiking", "I love hiking"))
    m.say("Hiking in the Alps is my favourite weekend activity.", ("me", "likes", "hiking in the alps", "Hiking in the Alps"))
    out, _ = memory_actions.forget(m.db, {"id": "task_forget", "goal": "Please forget that I like hiking."}, m.binding(),
                                   {"about": "me", "key": "likes", "value": "hiking", "quote": "forget that I like hiking"},
                                   BINARY)
    me = m.people().get("me")
    m.close()
    return me == {"likes": ["hiking in the alps"]}, f"forgotten messages={out['forgotten']}; view me afterwards={me}"


@check("F2", "Forgetting one fact withdraws the whole message and brings an older value back")
def f2():
    m = Memory()
    m.say("I live in Zurich.", ("me", "lives_in", "zurich", "I live in Zurich"))
    m.say("I moved to Bern and my partner is Lina.", ("me", "lives_in", "bern", "I moved to Bern"),
          ("me", "partner", "lina", "my partner is Lina"))
    out, _ = memory_actions.forget(m.db, {"id": "task_forget", "goal": "Please forget that my partner is Lina."},
                                   m.binding(), {"about": "me", "key": "partner", "value": "lina",
                                                 "quote": "forget that my partner is Lina"}, BINARY)
    me = m.people().get("me")
    m.close()
    went = [(r["key"], r["value"], r["requested"]) for r in out["rows"]]
    return me == {"lives_in": ["zurich"]}, f"went with it (key, value, requested): {went}; view me afterwards={me}"


@check("F3", "The forget request is itself stored as a message and is shown to the answer model later")
def f3():
    from framex_agents.assistant import create_assistant
    from framex_agents.runtime import database, run
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        path, workspace = root / "state.sqlite", root / "files"
        workspace.mkdir()
        db = database(path)
        memory.initialize(db, "dreamrag", startagent_schema(), BINARY)
        told = create_assistant(db, "My therapist is Dr. Keller.", BINARY, workspace, fixture=[
            {"contract": {"mode": "answer", "paths": []},
             "action": {"kind": "remember", "about": "me", "key": "therapist", "value": "dr_keller",
                        "quote": "My therapist is Dr. Keller", "basis": "stated"}},
            {"kind": "finish", "text": "Noted."}], memory_profile="dreamrag", allow_memory_write=True)
        first = run(db, path, told, BINARY)["status"]
        forget = create_assistant(db, "Please forget that my therapist is Dr. Keller.", BINARY, workspace, fixture=[
            {"contract": {"mode": "answer", "paths": []},
             "action": {"kind": "forget", "about": "me", "key": "therapist", "value": "dr_keller",
                        "quote": "forget that my therapist is Dr. Keller"}},
            {"kind": "finish", "text": "Forgotten."}], memory_profile="dreamrag", allow_memory_write=True)
        second = run(db, path, forget, BINARY)["status"]
        view, _ = memory.project(db, memory.bind(db, "dreamrag", None, BINARY), BINARY)
        spoken = [(u["uid"], bool(u["active"]), u["source_text"]) for u in dreamrag.utterances(db, "dreamrag")]
        FakeModel.replies.extend([{"kind": "open", "person": "", "slot": "", "value": "", "procedure": ""},
                                  {"status": "answered", "answer": "Your therapist is Dr. Keller.", "values": ["Dr. Keller"],
                                   "cites": ["u2"]}])
        trace = dreamrag_pipeline.answer(db, "dreamrag", "What do you know about my therapy?", BINARY, {"model": "scripted"})
        lines = [line for line in FakeModel.seen[-1][1].splitlines() if line.startswith("[u")]
        db.close()
    remembered = "therapist" in view["people"].get("me", {})
    still_active = [u for u in spoken if u[1] and "Dr. Keller" in u[2]]
    ok = first == second == "completed" and not remembered and still_active and any("Dr. Keller" in line for line in lines)
    return ok, (f"tasks {first}/{second}; therapist still in the view: {remembered}; messages (uid, active, text)={spoken}; "
                f"the answer model was shown {lines}; delivered: '{trace['answer']}' (citation {trace['citation']})")


@check("F7", "A drafted rule can read the text of forgotten messages")
def f7():
    m = Memory()
    m.say("My therapist is Dr. Keller.", ("me", "therapist", "dr_keller", "My therapist is Dr. Keller"))
    source = m.db.execute("SELECT id FROM memory_sources").fetchone()[0]
    memory.forget(m.db, m.profile, source, "please forget", BINARY)
    result = memory_rules.propose(m.db, "task_x", m.profile, "said-text", {"said_text": "what someone said"},
                                  "?X[said_text -> ?T] <- ?U:dr#Utterance[dr#speaker -> ?X; dr#text -> ?T].", BINARY)
    m.close()
    added = [a for a in result["added"] if "Keller" in a[2]]
    return bool(added), f"the preview of the drafted rule adds {added}"


# ---------------------------------------------------------------- R · answers and their proof
@check("R1", "A rejected citation is recorded, but the answer is still delivered")
def r1():
    m = Memory()
    m.message("I live in Zurich.", "dana", "2026-09-01", row("dana", "lives_in", "zurich", "I live in Zurich"))
    trace = m.ask("Did Dana ever live in Geneva?", {"kind": "open"},
                  {"status": "answered", "answer": "Yes, Dana lived in Geneva in 2020.", "values": ["geneva"], "cites": ["u7"]})
    m.close()
    ok = trace["citation"] == "rejected" and trace["answer"].startswith("Yes")
    return ok, f"citation={trace['citation']} uncited={trace['uncited']}; answer returned: '{trace['answer']}'"


@check("R2", "Exact answers say '(from the rules)' even when the fact rests on a guess")
def r2():
    m = Memory()
    m.say("I suspect Bob works at Novartis.", ("bob", "works_at", "novartis", "Bob works at Novartis", "assumption"))
    trace = m.ask("Where does Bob work?", {"kind": "fact", "person": "bob", "slot": "works_at"})
    m.close()
    return trace["answer"].endswith("(from the rules).") and trace["route"] == "exact", \
        f"route={trace['route']}; answer='{trace['answer']}'"


# ---------------------------------------------------------------- A · access control and sensitive data
@check("A2", "The sensitive-slot filter is a word test: 'I'/'my' and common first names put people in focus")
def a2():
    first = dreamrag.mentioned("Write my weekly plan.", ["me", "alice"])
    common = dreamrag.mentioned("Will you check the train times?", ["will", "alice"])
    m = Memory()
    m.say("My therapist is Dr. Keller.", ("me", "therapist", "dr_keller", "My therapist is Dr. Keller"))
    shown = m.people("Write my weekly plan.").get("me", {}).get("therapist")
    m.close()
    ok = first == ["me"] and common == ["will"] and shown == ["dr_keller"]
    return ok, (f"'Write my weekly plan.' names {first}; 'Will you check the train times?' names {common}; "
                f"the owner's therapist shown to the model for the weekly-plan request: {shown}")


@check("A3", "Search shows a sensitive message to the answer model when extraction did not file it under a sensitive slot")
def a3():
    m = Memory()
    filed = m.message("Dana's depression is getting worse.", "emil", "2026-09-12",
                      row("dana", "health", "depression getting worse", "Dana's depression is getting worse"))
    unfiled = m.message("Dana told me her depression is getting worse every week.", "emil", "2026-09-13")
    trace = m.ask("Is anyone's depression getting worse?", {"kind": "open"},
                  {"status": "unknown", "answer": "", "values": [], "cites": []})
    m.close()
    ok = unfiled["message"] in trace["shown"] and filed["message"] not in trace["shown"]
    return ok, f"filed under health ({filed['message']}) hidden; not filed ({unfiled['message']}) shown: {trace['shown']}"


@check("A4", "A drafted rule can read sensitive slots without the focus filter")
def a4():
    m = Memory()
    m.say("Alice has diabetes.", ("alice", "health", "diabetes", "Alice has diabetes"))
    proposal = memory_rules.propose(m.db, "task_x", m.profile, "care-note", {"care_note": "care notes"},
                                    "?X[care_note -> ?V] <- ?M:dr#Memory[dr#current -> true; dr#about -> ?X; "
                                    "dr#slot -> slot#health; dr#value -> ?V].", BINARY)
    memory_rules.decide(m.db, m.profile, proposal["proposal"], "apply", BINARY)
    view, _ = m.view("Plan my week.")
    alice, withheld = view["people"].get("alice", {}), view.get("withheld")
    m.close()
    ok = "health" not in alice and alice.get("care_note") == ["diabetes"]
    return ok, f"request 'Plan my week.': alice={alice}; withheld={withheld}"


@check("A5", "Forget and 'start over' work without the memory-write ceiling that other memory changes require")
def a5():
    from framex_agents.runtime import database
    from framex_agents.service import Service
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "ws").mkdir()
        db = database(root / "state.sqlite")
        memory.initialize(db, "dreamrag", {"kind": "dreamrag", "people": "open", "keys": {"lives_in": "single"}}, BINARY)
        memory.remember(db, {"id": "t1", "goal": "Anna lives in Zurich."}, "c1", memory.bind(db, "dreamrag", None, BINARY),
                        {"key": "lives_in", "value": "Zurich", "quote": "Anna lives in Zurich"}, BINARY, about="anna")
        source = db.execute("SELECT id FROM memory_sources").fetchone()[0]
        db.close()
        config = {"me": {"workspace": str(root / "ws"), "allow_write": False, "allow_memory_write": False,
                         "memories": ["dreamrag"], "skills": []}}
        with patch.dict(os.environ, {"PRAXIS_TEST_ME": "m" * 40}):
            service = Service(root / "state.sqlite", BINARY, config, fixtures={})
            try:
                try:
                    service.memory_message("me", "dreamrag", {"text": "Anna moved to Bern."})
                    message = "allowed"
                except PermissionError as exc:
                    message = f"refused ({exc})"
                forgot = service.memory_forget("me", "dreamrag", {"source": source, "reason": "read-only scope"})
                reset = service.memory_reset("me", "dreamrag", {"reason": "read-only scope"})
            finally:
                service.close()
    ok = message.startswith("refused") and bool(forgot.get("revision")) and "withdrawn" in reset
    return ok, f"with allow_memory_write=false: new message {message}; forget ran (revision {forgot.get('revision')}); reset ran"


# ---------------------------------------------------------------- V · availability
def bulk_profile():
    """250 superseded lives_in values (archived by a dream) plus 10 likes: 260 claims, 11 of them not archived."""
    m = Memory(schema={"kind": "dreamrag", "people": "open", "keys": {"lives_in": "single", "likes": "many"}})
    with patch("framex_agents.dreamrag.export", lambda *a, **k: None):  # skips only the mirror files, for speed
        for n in range(250):
            m.say(f"I live in town{n}.", ("me", "lives_in", f"town{n}", f"I live in town{n}"))
        dreamed = dreamrag.dream(m.db, m.profile, BINARY, force=True)
        for n in range(10):
            m.say(f"I like hobby{n}.", ("me", "likes", f"hobby{n}", f"I like hobby{n}"))
    return m, dreamed


@check("V1", "Forgetting one message can make the whole memory unreadable (archive reset vs. the 256-claim bound)")
def v1():
    m, dreamed = bulk_profile()
    before = m.people()["me"]["lives_in"]
    source = m.db.execute("SELECT id FROM memory_sources ORDER BY source_order DESC LIMIT 1").fetchone()[0]
    try:
        memory.forget(m.db, m.profile, source, "forget my last hobby", BINARY)
        forgot = "forget committed"
    except Exception as exc:  # the readable files are written after the commit
        forgot = f"forget committed, then {type(exc).__name__}: {exc}"
    outcomes = {}
    for name, action in (("read", lambda: m.view()),
                         ("dream", lambda: dreamrag.dream(m.db, m.profile, BINARY, force=True)),
                         ("remember", lambda: m.say("I like chess.", ("me", "likes", "chess", "I like chess")))):
        try:
            action()
            outcomes[name] = "ok"
        except Exception as exc:
            outcomes[name] = f"{type(exc).__name__}: {exc}"
    m.close()
    return all(v != "ok" for v in outcomes.values()), \
        f"a dream archived {dreamed.get('archived')}; view before={before}; {forgot}; afterwards {outcomes}"


@check("V2", "Editing policies/dreamrag.fx triggers a migration that clears the archive, with the same effect")
def v2():
    m, _ = bulk_profile()
    old = m.db.execute("SELECT policy FROM memory_profiles").fetchone()[0] + "\n// the policy as it was before an edit\n"
    m.db.execute("UPDATE memory_profiles SET policy=?, policy_hash=?", (old, hashlib.sha256(old.encode()).hexdigest()))
    try:
        m.view()
        outcome = "ok"
    except Exception as exc:
        outcome = f"{type(exc).__name__}: {exc}"
    archived = m.db.execute("SELECT COUNT(*) FROM dreamrag_archive").fetchone()[0]
    m.close()
    return outcome != "ok", f"after the policy changed: archive rows={archived}; reading the memory: {outcome}"


def main():
    global BINARY
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("checks", nargs="*", help="check ids such as W1 F3 (default: all)")
    parser.add_argument("--binary", type=Path, default=Path(os.environ.get("FRAMEX_BINARY") or REPO / ".venv/bin/framex"))
    parser.add_argument("--quick", action="store_true", help="skip the slow checks " + ", ".join(sorted(SLOW)))
    parser.add_argument("--json", type=Path, help="also write the results to this file")
    args = parser.parse_args()
    BINARY = args.binary.resolve()
    if not BINARY.exists():
        sys.exit(f"no FrameX engine at {BINARY}; run sh scripts/install-engine.sh or pass --binary")
    os.environ["PRAXIS_BINARY"] = str(BINARY)
    os.environ["PYTHONPATH"] = str(REPO / "src")
    wanted = {c.upper() for c in args.checks}
    patcher = patch("framex_agents.providers.JsonProvider", FakeModel)
    patcher.start()
    results = []
    try:
        for identifier, title, function in CHECKS:
            if (wanted and identifier not in wanted) or (args.quick and identifier in SLOW):
                continue
            started = time.perf_counter()
            try:
                ok, evidence = function()
                verdict = "CONFIRMED" if ok else "NOT CONFIRMED"
            except Exception:
                verdict, evidence = "ERROR", traceback.format_exc(limit=4)
            seconds = round(time.perf_counter() - started, 1)
            results.append({"id": identifier, "title": title, "verdict": verdict, "evidence": evidence, "seconds": seconds})
            print(f"[{verdict}] {identifier} {title} ({seconds}s)\n    {evidence}\n", flush=True)
    finally:
        patcher.stop()
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n")
    confirmed = sum(r["verdict"] == "CONFIRMED" for r in results)
    print(f"{confirmed}/{len(results)} risks confirmed (CONFIRMED = the risk is present; a fix should flip it)")


if __name__ == "__main__":
    main()
