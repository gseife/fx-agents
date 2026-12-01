"""DreamRAG recall budgets and usage-based capacity through the regular entry points."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import test_dreamrag as regression

from configs.memory import MemoryConfig, load_memory_config
from pydantic import ValidationError

from framex_agents import dreamrag, dreamrag_capacity, dreamrag_pipeline, dreamrag_recall, memory

BINARY = regression.BINARY


class RecallTests(unittest.TestCase):
    def test_configuration(self):
        self.assertEqual(load_memory_config().max_full_view_bytes, 16384)
        for bad in ({"top_k": True}, {"top_k": 0}, {"max_full_view_bytes": 4095}, {"unknown": 10}):
            with self.assertRaises(ValidationError):
                MemoryConfig.model_validate({"top_k": 4, "max_full_view_bytes": 4096} | bad)

    def test_exact_utf8_boundary_and_try_next_group(self):
        view = dict(version=memory.VERSION, kind="dreamrag", profile="family", revision=1,
                    policy_sha256="0" * 64, schema={"likes": "many"}, states={"likes": "known"},
                    needs_clarification=False, scope="memory", clarify=[], conflicts=[], claims=[],
                    people={"alice": {"likes": ["é" * 2500]}, "bob": {"likes": ["tea"]}})
        view["conflicts"].append({"id": "old", "about": "alice", "key": "likes", "value": "x" * 5000})
        ranked = dreamrag_recall.rank(view, "Alice likes tea", {})
        self.assertEqual(ranked[0][0].group, "fact:alice:likes")
        size = len(memory.encode(view | {"snapshot": "ref"}).encode())
        full, _, _ = dreamrag_recall.select(view, ranked, "ref", size, 1)
        self.assertIs(full, view)
        cropped, _, force_clarification = dreamrag_recall.select(view, ranked, "ref", 4096, 1)
        self.assertFalse(force_clarification)
        self.assertEqual(cropped["conflicts"], [])
        self.assertEqual(cropped["people"], {"bob": {"likes": ["tea"]}})
        self.assertEqual(cropped["recall"], {"partial": True, "included": 1, "omitted": 1})
        tied = dreamrag_recall.rank(view, "unrelated", {})
        self.assertEqual([entry.group for entry, _ in tied], ["fact:alice:likes", "fact:bob:likes"])

    def test_older_relevant_fact_and_complete_procedure_outrank_newer_entries(self):
        view = dict(people={"lin": {"residence": ["Bern"]}, "nora": {"residence": ["Luzern"]}},
                    claims=[dict(about="lin", key="residence", quote="Lin lives in Bern", source_order=1),
                            dict(about="nora", key="residence", quote="Nora lives in Luzern", source_order=99)],
                    procedures={"parking_permit": {"steps": [{"text": "submit the form"}, {"text": "pay the fee"}]}})
        fact, _ = dreamrag_recall.rank(view, "Where does Lin live?", {})[0]
        procedure, _ = dreamrag_recall.rank(view, "How do I renew the parking permit?", {})[0]
        self.assertEqual(fact.group, "fact:lin:residence")
        self.assertEqual(procedure.group, "procedure:parking_permit")
        target = {}
        procedure.add_to(target, view)
        self.assertEqual(target["procedures"], view["procedures"])


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        memory.tables(self.db)
        memory.initialize(self.db, "family", regression.SCHEMA, BINARY)
        self.binding = memory.bind(self.db, "family", None, BINARY)
        self.db.execute("CREATE TABLE tasks(id TEXT PRIMARY KEY, goal TEXT)")
        self.calls = 0

    def add(self, person, value, *, quote=None):
        self.calls += 1
        task = {"id": f"fact_{self.calls}", "goal": f"{person} likes {value}"}
        return memory.remember(self.db, task, "remember", self.binding,
                               {"key": "likes", "value": value, "quote": quote or task["goal"]},
                               BINARY, about=person)[0]

    def recall(self, task, goal):
        self.db.execute("INSERT OR IGNORE INTO tasks VALUES (?, ?)", (task, goal))
        return memory.recall(self.db, task, "recall", self.binding | {"recall": {
            "max_full_view_bytes": 4096, "top_k": 1}}, BINARY)[0]

    def test_archive_usage_dedup_rejection_and_withdrawal(self):
        with patch.object(dreamrag, "MAX_CLAIMS", 2):
            alice = self.add("alice", "jazz")
            self.add("bob", "tennis")
            self.recall("one", "Does Bob like tennis?")
            self.add("me", "apples")
            self.assertEqual(set(dreamrag_capacity.archived(self.db, "family")), {"fact:alice:likes"})

            receipt = self.recall("two", "Does Alice like jazz?")
            self.recall("two", "Does Alice like jazz?")
            self.recall("three", "What music does Alice like?")
            archived = dreamrag_capacity.describe(self.db, "family")["archive"]
            self.assertEqual(archived[0]["usage_count"], 2)
            view = json.loads(self.db.execute("SELECT view FROM memory_views WHERE id=?", (receipt["snapshot"],)).fetchone()[0])
            self.assertEqual(view["people"]["alice"]["likes"], ["jazz"])

            self.add("me", "pears", quote="invented quote")
            self.assertEqual(set(dreamrag_capacity.archived(self.db, "family")), {"fact:alice:likes"})
            memory.forget(self.db, "family", alice["source"], "withdrawn", BINARY)
            view, _ = memory.project(self.db, self.binding, BINARY)
            self.assertNotIn("alice", view["people"])

    def test_confident_archive_group_competes_on_next_write(self):
        with patch.object(dreamrag, "MAX_CLAIMS", 2):
            self.add("alice", "jazz")
            self.add("bob", "hiking")
            self.add("me", "apples")
            self.assertEqual(set(dreamrag_capacity.archived(self.db, "family")), {"fact:alice:likes"})
            self.recall("task-alice", "Alice jazz")
            # A new functional group weighs one row, leaving one slot for Alice.
            memory.remember(self.db, {"id": "new-home", "goal": "Bob lives in Bern"}, "remember", self.binding,
                            {"key": "lives_in", "value": "Bern", "quote": "Bob lives in Bern"}, BINARY, about="bob")
            change = json.loads(self.db.execute("SELECT payload FROM memory_changes ORDER BY revision DESC LIMIT 1").fetchone()[0])
            self.assertEqual(change["capacity"]["restored"], ["fact:alice:likes"])

    def test_procedure_moves_whole_and_failure_rolls_back_addition(self):
        def step(task, procedure, number, text):
            return memory.remember_step(self.db, {"id": task, "goal": "form and pay"}, f"step{number}", self.binding,
                                        {"procedure": procedure, "step": str(number), "text": text, "quote": text}, BINARY)
        with patch.object(dreamrag, "MAX_STEPS", 2):
            step("permit", "parking_permit", 1, "form")
            step("permit", "parking_permit", 2, "pay")
            step("room", "book_room", 1, "form")
            self.assertEqual(set(dreamrag_capacity.archived(self.db, "family")), {"procedure:parking_permit"})
            view, _ = memory.project(self.db, self.binding, BINARY)
            self.assertEqual(len(view["procedures"]["parking_permit"]["steps"]), 2)
            self.recall("renew-permit", "How do I renew the parking permit?")
            entry = dreamrag_capacity.describe(self.db, "family")["archive"][0]
            self.assertEqual(entry["usage_count"], 1)
            self.assertEqual(len(entry["members"]), 2)
            rebalance = dreamrag_capacity.rebalance

            def fail_after_rebalance(*args):
                rebalance(*args)
                raise RuntimeError("transaction interrupted")

            with patch.object(dreamrag_capacity, "rebalance", side_effect=fail_after_rebalance):
                with self.assertRaisesRegex(RuntimeError, "transaction interrupted"):
                    step("bus", "book_bus", 1, "form")
            self.assertEqual(len(dreamrag.steps(self.db, "family")), 3)
            self.assertEqual(set(dreamrag_capacity.archived(self.db, "family")), {"procedure:parking_permit"})

    def test_exact_answer_records_cited_use_once(self):
        self.add("alice", "jazz")
        self.add("bob", "tea")

        def call(stage, *_):
            self.assertEqual(stage, "interpret")
            return {"kind": "fact", "person": "alice", "slot": "likes", "value": "jazz"}, {}

        for _ in range(2):
            result = dreamrag_pipeline.answer(self.db, "family", "Does Alice like jazz?", BINARY, None,
                                              task="same-task", call=call)
            self.assertEqual(result["citation"], "accepted")
        self.assertEqual(dreamrag_capacity.describe(self.db, "family")["usage_counts"], {"fact:alice:likes": 1})
        self.db.execute("BEGIN")
        dreamrag_pipeline.answer(self.db, "family", "Does Alice like jazz?", BINARY, None,
                                 task="rolled-back", call=call)
        self.db.rollback()
        self.assertEqual(dreamrag_capacity.describe(self.db, "family")["usage_counts"], {"fact:alice:likes": 1})


class AgentBudgetTests(unittest.TestCase):
    def test_large_view_can_be_written_exported_and_recalled(self):
        with tempfile.TemporaryDirectory() as root:
            db = regression.database(Path(root) / "state.sqlite")
            self.addCleanup(db.close)
            memory.initialize(db, "family", {"kind": "dreamrag", "people": "open",
                                            "keys": {"likes": "many"}}, BINARY)
            binding = memory.bind(db, "family", None, BINARY)
            for index in range(dreamrag.MAX_CLAIMS):
                person = f"person{index}"
                value = f"{person} " + "é" * 230
                source, _ = memory._source(db, "family", person, value, index + 1)
                db.execute("INSERT INTO memory_claims VALUES(?,?,?,?,?,?,?,1)",
                           (f"claim_{index}", source, person, "seed", "likes", value, value))
                db.execute("INSERT INTO dreamrag_claims(id, about) VALUES(?,?)", (f"claim_{index}", person))
            db.execute("UPDATE memory_profiles SET revision=? WHERE name='family'", (dreamrag.MAX_CLAIMS,))
            db.commit()
            full, _ = memory.project(db, binding, BINARY)
            self.assertGreater(len(memory.encode(full).encode()), 64 * 1024)
            added, _ = memory.remember(db, {"id": "new", "goal": "Alice likes hiking"}, "remember", binding,
                                       {"key": "likes", "value": "hiking", "quote": "Alice likes hiking"},
                                       BINARY, about="alice")
            self.assertTrue(added["accepted"])
            exported = json.loads((Path(root) / "memory" / "family" / "view.json").read_text())
            self.assertEqual(len(exported["view"]["claims"]), dreamrag.MAX_CLAIMS + 1)
            self.assertEqual(len(exported["capacity"]["archive"]), 1)
            task = regression.create_assistant(db, "Does Alice like hiking?", BINARY, root,
                                               fixture=[{"kind": "finish", "text": "Yes"}],
                                               memory_profile="family")
            config = json.loads(db.execute("SELECT config FROM assistant_tasks WHERE task=?", (task,)).fetchone()[0])
            self.assertEqual(config["memory"]["recall"], load_memory_config().model_dump())
            with patch("configs.memory.load_memory_config", side_effect=AssertionError("settings must be pinned")):
                receipt, _ = memory.recall(db, task, "test-recall", config["memory"], BINARY)
            row = db.execute("SELECT * FROM memory_views WHERE id=?", (receipt["snapshot"],)).fetchone()
            recalled = json.loads(row["view"])
            self.assertTrue(recalled["recall"]["partial"])
            self.assertIn("alice", recalled["people"])
            self.assertLessEqual(len(memory.encode(recalled | {"snapshot": row["id"]}).encode()), 16384)

    def test_large_conflicts_request_clarification_before_model_dispatch(self):
        for writable in (False, True):
            with self.subTest(writable=writable), tempfile.TemporaryDirectory() as root:
                path = Path(root) / "state.sqlite"
                db = regression.database(path)
                try:
                    memory.initialize(db, "family", regression.SCHEMA, BINARY)
                    binding = memory.bind(db, "family", None, BINARY)
                    values = [chr(65 + n) * 500 for n in range(6)]
                    task_row = {"id": "conflicting-source", "goal": " ".join(values)}
                    with patch.object(dreamrag, "export"):
                        for index, value in enumerate(values):
                            memory.remember(db, task_row, str(index), binding, {"key": "lives_in", "value": value,
                                            "quote": value}, BINARY, about="alice")
                    settings = MemoryConfig(max_full_view_bytes=4096, top_k=4)
                    with patch("configs.memory.load_memory_config", return_value=settings):
                        task = regression.create_assistant(db, "Where does Alice live?", BINARY, root,
                                                           fixture=[{"kind": "finish", "text": "unexpected"}],
                                                           memory_profile="family", allow_memory_write=writable)
                    with patch.dict(regression.os.environ, {"PYTHONPATH": str(regression.ROOT / "src")}):
                        result = regression.run(db, path, task, BINARY)
                    self.assertEqual(result["status"], "awaiting_user", result)
                    view = db.execute("SELECT * FROM memory_views WHERE task=?", (task,)).fetchone()
                    self.assertIn(view["id"], result["answer"])
                    self.assertLessEqual(len(memory.encode(json.loads(view["view"]) | {"snapshot": view["id"]}).encode()), 4096)
                    self.assertEqual(len(json.loads(view["evidence"])["full_view"]["conflicts"]), 6)
                    self.assertFalse(db.execute("SELECT 1 FROM events WHERE kind='model_context' AND task=?", (task,)).fetchone())
                finally:
                    db.close()
