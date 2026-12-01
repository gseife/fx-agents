"""The quote states the fact (Hackathon 3 fix, docs/improvement-quote-check.md): quote_check measures, the DreamRAG
rules decide. Offline: plain measurements, then the real FrameX rules on a temporary memory."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from framex_agents import dreamrag, memory, quote_check  # noqa: E402

BINARY = ROOT / ".venv/bin/framex"


def flags(text, quote, value, identifier=False):
    return quote_check.measure(text, quote, value, identifier=identifier)


class MeasureTests(unittest.TestCase):
    """What Python measures; the rules decide what follows from it."""

    def test_the_quote_must_hold_the_value(self):
        self.assertEqual(flags("Can you summarise notes.txt?", "s", "paris")["valueInQuote"], False)
        self.assertEqual(flags("Can you summarise notes.txt?", "s", "paris")["wholeWords"], False)
        self.assertEqual(flags("I have two daughters: Mia and Lina.", "Mia", "bern")["valueInQuote"], False)
        self.assertEqual(flags("I have two daughters: Mia and Lina.", "I", "bern")["valueInQuote"], False)

    def test_a_quote_of_just_i_points_at_its_clause(self):
        self.assertTrue(flags("I'm based in Sion these days.", "I", "sion")["valueInQuote"])
        self.assertFalse(flags("I like jazz, and Bob lives in Basel.", "I", "basel")["valueInQuote"])
        self.assertTrue(flags("I'm planning a trip to Tbilisi.", "I", "tbilisi")["hedged"])

    def test_spelling_case_accents_and_endings_still_match(self):
        for text, quote, value in (("I live in Baden.", "I live in Baden", "baden"),
                                   ("Ich wohne in Zürich.", "Ich wohne in Zürich", "zurich"),
                                   ("Ich wohne in Zürich.", "Ich wohne in Zürich", "zuerich"),
                                   ("I love hiking.", "I love hiking", "hike"),
                                   ("I live in St. Gallen.", "I live in St. Gallen", "stgallen"),
                                   ("Hiking in the Alps is my favourite.", "Hiking in the Alps", "hiking in the alps")):
            self.assertEqual(flags(text, quote, value)["valueInQuote"], True, (text, value))

    def test_identifiers_of_things_match_their_words(self):
        self.assertTrue(flags("My therapist is Dr. Keller.", "My therapist is Dr. Keller", "dr_keller", True)["valueInQuote"])
        self.assertTrue(flags("I work at ACME Laboratory.", "I work at ACME Laboratory", "acme_lab", True)["valueInQuote"])
        self.assertFalse(flags("I work at ACME Laboratory.", "I work at ACME Laboratory", "acme_lab")["valueInQuote"])
        self.assertTrue(flags("I am in the Quantum Data Science group.", "Quantum Data Science group", "qds", True)["valueInQuote"])
        self.assertTrue(flags("Lina is my partner.", "Lina is my partner", "me", True)["valueInQuote"])
        self.assertTrue(flags("Ich bin an der Uni Beispielstadt.", "Uni Beispielstadt", "uni_bsp", True)["valueInQuote"])

    def test_a_note_in_brackets_is_not_part_of_the_value(self):
        text = "Die Ärztin sagt, Lina braucht Therapie."
        self.assertTrue(flags(text, "Die Ärztin sagt, Lina braucht Therapie", "braucht Therapie (laut Ärztin)")["valueInQuote"])

    def test_a_value_with_digits_is_not_measured(self):
        for value in ("05-03", "2026-10-14", "30", "1995"):
            self.assertIsNone(flags("Bob's birthday is 3 May or 5 May, I forget.", "3 May", value)["valueInQuote"])

    def test_a_quote_that_cuts_a_word(self):
        self.assertEqual(flags("I can't stand olives.", "I can", "olives")["wholeWords"], False)
        self.assertEqual(flags("I can't stand olives.", "can't stand olives", "olives")["wholeWords"], True)
        self.assertEqual(flags("Dana's health is poor.", "Dana's health is poor", "poor")["wholeWords"], True)

    def test_questions(self):
        self.assertTrue(flags("Is it true that Bob lives in Basel?", "Bob lives in Basel", "basel")["question"])
        self.assertTrue(flags("Bob lives in Basel, right?", "Bob lives in Basel", "basel")["question"])
        for text, quote, value in (("Can you remember that my sister Anna lives in Bern?", "Anna lives in Bern", "bern"),
                                   ("I live in Zurich, do you know a good dentist there?", "I live in Zurich", "zurich"),
                                   ("My sister Anna lives in Bern. Which train goes to Bern?", "Anna lives in Bern", "bern")):
            self.assertFalse(flags(text, quote, value)["question"], text)

    def test_negations_in_the_clause_of_the_value(self):
        for text, quote, value in (("I no longer live in Zurich.", "live in Zurich", "zurich"),
                                   ("I can't stand olives.", "stand olives", "olives"),
                                   ("I really don't like karaoke.", "like karaoke", "karaoke"),
                                   ("Ich wohne nicht mehr in Bern.", "wohne nicht mehr in Bern", "bern")):
            self.assertTrue(flags(text, quote, value)["negated"], text)
        for text, quote, value in (("I live in Zurich, not Bern.", "I live in Zurich", "zurich"),
                                   ("No, I live in Bern.", "I live in Bern", "bern"),
                                   ("I don't like tea, but I love coffee.", "I love coffee", "coffee")):
            self.assertFalse(flags(text, quote, value)["negated"], text)

    def test_hedges_plans_and_conditions(self):
        for text, quote, value in (("I might move to Geneva next year.", "move to Geneva", "geneva"),
                                   ("Maybe one day I'll live in Bern.", "live in Bern", "bern"),
                                   ("I think Bob moved to Chur.", "Bob moved to Chur", "chur"),
                                   ("Bob moved to Chur, I think.", "Bob moved to Chur", "chur"),
                                   ("I'm going to move to Basel.", "move to Basel", "basel"),
                                   ("If I get the job, I move to Zurich.", "I move to Zurich", "zurich"),
                                   ("Vielleicht ziehe ich nach Basel.", "ziehe ich nach Basel", "basel")):
            self.assertTrue(flags(text, quote, value)["hedged"], text)
        for text, quote, value in (("I live in Zurich but might move to Geneva.", "I live in Zurich", "zurich"),
                                   ("I want to tell you that Bob lives in Basel.", "Bob lives in Basel", "basel"),
                                   ("Could you remember that Bob lives in Basel?", "Bob lives in Basel", "basel"),
                                   ("Remember: Alice moved to Bern and likes jazz.", "Alice moved to Bern", "bern"),
                                   ("Will lives in Bern.", "Will lives in Bern", "bern")):
            self.assertFalse(flags(text, quote, value)["hedged"], text)

    def test_nothing_is_measured_without_the_quote(self):
        self.assertEqual(set(flags("I live in Bern.", "I live in Basel", "basel").values()), {None})
        self.assertEqual(set(flags("I live in Bern.", "", "bern").values()), {None})


class RuleTests(unittest.TestCase):
    """The DreamRAG rules decide on the measurements (real engine, temporary memory)."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sqlite3.connect(Path(self.temp.name) / "state.sqlite", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        memory.tables(self.db)
        memory.initialize(self.db, "group", {"kind": "dreamrag", "people": "open",
                                             "keys": {"lives_in": "single", "likes": "many", "dislikes": "many",
                                                      "birthday": "single", "relation": "single"}}, BINARY)
        self.tasks = 0

    def say(self, goal, about, key, value, quote, basis="stated"):
        self.tasks += 1
        result, _ = memory.remember(self.db, {"id": f"task{self.tasks}", "goal": goal}, "call",
                                    memory.bind(self.db, "group", None, BINARY),
                                    {"key": key, "value": value, "quote": quote}, BINARY, about=about, basis=basis)
        return result

    def people(self):
        return memory.project(self.db, memory.bind(self.db, "group", None, BINARY), BINARY)[0]["people"]

    def test_false_facts_are_rejected_with_their_reason(self):
        cases = [("Please summarise notes.txt.", "me", "lives_in", "paris", "s",
                  {"the quote cuts a word", "value not in the quote"}),
                 ("I no longer live in Zurich.", "me", "lives_in", "zurich", "live in Zurich", {"the message negates it"}),
                 ("I might move to Geneva next year.", "me", "lives_in", "geneva", "move to Geneva",
                  {"hedged, a plan or a condition (maybe, might, I think, if): only as an assumption"}),
                 ("Is it true that Bob lives in Basel?", "bob", "lives_in", "basel", "Bob lives in Basel",
                  {"a question, not a statement"})]
        for goal, about, key, value, quote, reasons in cases:
            result = self.say(goal, about, key, value, quote)
            self.assertFalse(result["accepted"], goal)
            self.assertEqual(set(result["reason"].split("; ")), reasons, goal)
        self.assertEqual(self.people(), {})

    def test_statements_still_count(self):
        for goal, about, key, value, quote in (("I live in Zurich, not Bern.", "me", "lives_in", "zurich", "I live in Zurich"),
                                               ("I don't like tea anymore.", "me", "dislikes", "tea", "don't like tea"),
                                               ("Bob's birthday is 3 May.", "bob", "birthday", "05-03", "birthday is 3 May"),
                                               ("I love hiking.", "me", "likes", "hiking", "I love hiking")):
            self.assertTrue(self.say(goal, about, key, value, quote)["accepted"], goal)
        self.assertEqual(self.people(), {"me": {"lives_in": ["zurich"], "dislikes": ["tea"], "likes": ["hiking"]},
                                         "bob": {"birthday": ["05-03"]}})

    def test_a_negation_blocks_a_like_but_not_a_dislike(self):
        self.assertFalse(self.say("I don't like tea.", "me", "likes", "tea", "like tea")["accepted"])
        self.assertTrue(self.say("I don't like tea.", "me", "dislikes", "tea", "don't like tea")["accepted"])

    def test_a_hedge_counts_only_as_an_assumption(self):
        self.assertFalse(self.say("I think Bob works in Basel.", "bob", "lives_in", "basel", "Bob works in Basel")["accepted"])
        self.assertTrue(self.say("I think Bob works in Basel.", "bob", "lives_in", "basel", "Bob works in Basel",
                                 basis="assumption")["accepted"])

    def test_a_describing_slot_keeps_its_words(self):
        # "Partnerin" describes "mit Sara zusammen"; such slots (dreamrag.ABSTRACTIVE) are not compared with the quote.
        self.assertTrue(self.say("Ich bin mit Sara zusammen.", "sara", "relation", "Partnerin", "bin mit Sara zusammen")["accepted"])
        self.assertFalse(self.say("Ist Mia meine Tochter?", "mia", "relation", "Tochter", "Mia meine Tochter")["accepted"])

    def test_a_misquoted_newer_statement_leaves_the_older_value_in_doubt(self):
        self.assertTrue(self.say("I live in Zurich.", "me", "lives_in", "zurich", "I live in Zurich")["accepted"])
        self.assertFalse(self.say("I might move to Geneva.", "me", "lives_in", "geneva", "move to Geneva")["accepted"])
        self.assertEqual(self.people(), {"me": {"lives_in": ["zurich"]}})  # a plan raises no doubt
        self.assertFalse(self.say("I moved to Aarau last week.", "me", "lives_in", "aaru", "I moved to Aarau last week")["accepted"])
        self.assertEqual(self.people(), {})  # unknown instead of the stale zurich
        self.assertTrue(self.say("I live in Aarau now.", "me", "lives_in", "aarau", "I live in Aarau now")["accepted"])
        self.assertEqual(self.people(), {"me": {"lives_in": ["aarau"]}})

    def test_the_journal_states_what_python_measured(self):
        self.say("Please summarise notes.txt.", "me", "lives_in", "paris", "s")
        self.say("Bob's birthday is 3 May.", "bob", "birthday", "05-03", "birthday is 3 May")
        journal = memory.project(self.db, memory.bind(self.db, "group", None, BINARY), BINARY)[1]["files"]["journal.fx"]
        self.assertIn("dr#wholeWords -> false; dr#valueInQuote -> false; dr#question -> false", journal)
        birthday = next(line for line in journal.splitlines() if '"05-03"' in line)
        self.assertNotIn("dr#valueInQuote", birthday)  # not measured: the rules decide as before
        profile = dreamrag.profile_source(dreamrag.schema("open", {"likes": "many", "dislikes": "many"}))
        self.assertIn("slot#dislikes[dr#negative -> true].", profile)
        self.assertNotIn("slot#likes[dr#negative", profile)


if __name__ == "__main__":
    unittest.main()
