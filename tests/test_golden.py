"""The small parts around the mind, held to labels that were written by hand: python -m pytest tests/test_golden.py   No network, no language model.

What is tested of each: it can take the rank of evidence away and never give it, set no confidence, and pass nothing by the gate."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import brain, collect, mind, room
from intel.osint import gate, labels
from tests.test_redteam import AIR, NET, Chain, sig
from tests.test_unit import story

NOW = datetime(2027, 1, 20, 13, tzinfo=timezone.utc)
SAID = json.loads((collect.ROOT / "tests" / "golden" / "said.json").read_text("utf8"))
TOLD = "Trump said US intelligence shows that Cuba has missiles that can reach Florida."


def read(text):
    """The one article behind a lead, taken apart as the robot does it."""
    lead = brain.lead([{"country": "cuba", "n": 6, "us": True, "first": NOW.isoformat(), "key": "k", "items": [story("US intelligence on Cuba", site="www.independent.co.uk")]}])
    with mock.patch.object(brain, "article", return_value=(text, "2027-01-20", "The Independent")):
        return brain.reported(lead, NOW)


class Relayed(unittest.TestCase):
    def test_every_labelled_sentence(self):
        for k, want in (("claims", True), ("evidence", False)):
            for s in SAID[k]:
                self.assertEqual(brain.relayed(s), want, s)

    def test_a_finding_that_only_a_politician_vouches_for_is_a_claim(self):
        self.assertEqual([x["kind"] for x in read([TOLD])], ["claim"])
        with mock.patch.object(brain, "relayed", return_value=False):  # without the guard it was intelligence: this is the fault it closes
            self.assertEqual([x["kind"] for x in read([TOLD])], ["intelligence"])

    def test_a_finding_of_the_services_stays_evidence(self):
        self.assertEqual([x["kind"] for x in read(["The CIA found that Cuban drones could not reach the mainland, three people familiar with the matter told Reuters."])], ["intelligence"])

    def test_it_only_ever_takes_rank_away(self):
        """Whatever it answers, no sentence that the first rule calls a claim becomes evidence, and no sentence appears that was not there."""
        for s in [*SAID["claims"], *SAID["evidence"], "The drones in Cuba were a direct threat to the homeland, Trump said on Monday in Washington."]:
            kinds = {}
            for says in (False, True):
                with mock.patch.object(brain, "relayed", return_value=says):
                    kinds[says] = [x["kind"] for x in read([s])]
            self.assertEqual(kinds[True], ["claim"] * len(kinds[False]), s)
            if kinds[False] == ["claim"]:
                self.assertEqual([x["kind"] for x in read([s])], ["claim"], s)

    def test_the_first_rule_still_stands(self):
        s = "Trump, beside the generals in Florida on Monday, described the drones in Cuba as a direct threat to the homeland."
        self.assertFalse(brain.relayed(s))  # the guard does not know this form, so only the rule before it can catch it
        self.assertEqual([x["kind"] for x in read([s])], ["claim"])

    def test_a_judgement_cannot_rest_on_it(self):
        got = [x | {"id": f"{brain.LETTER[x['kind']]}{n}"} for n, x in enumerate(read([TOLD, "According to Trump, the CIA believes that Cuba will have a nuclear warhead by 2028."]), 1)]
        self.assertEqual((len(got), brain.sources(got)), (2, set()))
        self.assertEqual(brain.confidence({"ids": [x["id"] for x in got], "why": []}, got)[0], "low")
        w = mind.World.item(None, got[0]["kind"], got[0]["by"], got[0]["day"], got[0]["text"])
        self.assertEqual((w["weight"], gate.solid(w)), (0, False))


class Pentagon(unittest.TestCase):
    """What the Pentagon says is a claim, and the robot works out who in it is speaking (owner, 2 January 2027)."""

    def test_every_labelled_sentence(self):
        for s, who in SAID["pentagon"]:
            self.assertEqual(brain.pentagon(s), who, s)
        self.assertEqual([s for s in SAID["evidence"] if brain.pentagon(s)], [])

    def test_it_is_a_claim_that_names_the_office(self):
        said = "The Pentagon said on Friday that 40 ballistic missiles in Cuba had been destroyed."
        (x,) = read([said])
        self.assertEqual((x["kind"], x["who"], x["by"]), ("claim", "the Pentagon", "The Independent"))
        with mock.patch.object(brain, "pentagon", return_value=""):  # what it was before
            self.assertEqual([x["kind"] for x in read([said])], ["intelligence"])

    def test_who_speaks_decides(self):
        for s, kind in (("Two Pentagon officials said 40 ballistic missiles in Cuba were still intact.", "claim"), ("Two Pentagon officials, speaking on condition of anonymity, said 40 ballistic missiles in Cuba were still intact.", "intelligence"),
                        ("A leaked Pentagon assessment found that 40 ballistic missiles in Cuba were still intact.", "intelligence")):
            got = read([s])
            self.assertEqual([(x["kind"], "who" in x) for x in got], [(kind, kind == "claim")], s)

    def test_it_only_ever_takes_rank_away(self):
        for s, _ in SAID["pentagon"]:
            s = s.replace("Iran", "Cuba")
            with mock.patch.object(brain, "pentagon", return_value=""):
                before = [x["kind"] for x in read([s])]
            after = [x["kind"] for x in read([s])]
            self.assertEqual(len(before), len(after), s)
            self.assertNotIn(("claim", "intelligence"), list(zip(before, after)), s)


class Labels(Chain):
    def titles(self, *ts):
        return [{"at": (NOW - timedelta(hours=1)).isoformat(), "signals": {"leads": {"status": "ok", "data": {"until": NOW.isoformat(), "files": 2, "deeds": {}, "stories": [story(t) for t in ts]}}}}]

    def think(self, *titles):
        """One thought through the real chain, with a model that only calls the first title telling."""
        recs, now = self.titles(*titles), [sig(*AIR, 30.0), sig(*NET, 30.0)]
        self.link(*now)

        def door(step, messages, seconds):
            g = json.loads(messages[1]["content"])
            return json.dumps({"frame": {"hypotheses": [{"text": "The US attacks a state in the region."}, {"text": "An exercise and an outage fall on one day."}]}, "look": {"looks": []}, "doubt": {"wrong": []},
                               "weigh": {"fits": [{"h": "H1", "e": "L1", "fit": "for"}], "expects": []}}[step])
        patches = [mock.patch.object(mind.store, "load", return_value=[*now]), mock.patch.object(mind.analyse, "load", return_value=recs), mock.patch.object(mind.watch, "load", return_value={"travel": {}, "flights": {}, "fleet": {}}),
                   mock.patch.object(mind.brain, "known", return_value=[]), mock.patch.object(mind.World, "busy", return_value=["iran"])]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        mind.cycle(door, 4, NOW + timedelta(minutes=10, seconds=40), self.folder, self.osint)
        return self.folder / "thoughts.jsonl"

    TITLES = "US strikes nuclear sites in Iran, Pentagon says", "Spy agency in Iran investigates a former minister"

    def test_a_trace_finds_its_texts_again_and_stores_none(self):
        file = self.think(*self.TITLES)
        self.assertNotIn("nuclear sites", file.read_text("utf8"))
        got = {x["text"].split(": ", 1)[1]: x["used"] for x in labels.pairs(file) if x["kind"] == "lead"}
        self.assertEqual(got, {self.TITLES[0]: True, self.TITLES[1]: False})

    def test_a_text_that_changed_since_is_no_label(self):
        file = self.think(*self.TITLES)
        with mock.patch.object(mind.analyse, "load", return_value=self.titles("US strikes missile sites in Iran, Pentagon says", self.TITLES[1])):
            self.assertEqual([x["used"] for x in labels.pairs(file) if x["kind"] == "lead"], [False])

    def test_too_little_is_said_and_not_trained_on(self):
        have, missing = labels.enough(labels.pairs(self.think(*self.TITLES)), {}, {"a": {"outcome": True}, "b": {"outcome": None}})
        self.assertEqual(have, {"thoughts": 1, "of each sort": 1, "marks": 0, "settled forecasts": 1})
        self.assertEqual(len(missing), 4)


class Marks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / "data" / "mind").mkdir(parents=True)
        (self.root / "data" / "mind" / "briefs.jsonl").write_text('{"id": "a", "state": "leads"}\n{"id": "h", "at": "2027-01-20T13:00+00:00", "held": ["an identity"]}\n', "utf8")
        self.file = self.root / "data" / "mind" / "marks.jsonl"

    def test_the_last_word_counts_and_nothing_typed_in_is_stored(self):
        for word in ("useful", "wrong"):
            room.mark("a", word, NOW, self.root)
        self.assertEqual(labels.marks(self.file), {"a": "wrong"})
        before = self.file.read_bytes()
        for thought, word in (("a", "great"), ("nobody", "useful"), ("h", "useful"), ("a\n{}", "wrong")):
            with self.assertRaises((ValueError, LookupError)):
                room.mark(thought, word, NOW, self.root)
        self.assertEqual(self.file.read_bytes(), before)

    def test_page_and_robot_know_the_same_marks(self):
        js = (collect.ROOT / "desk" / "situation.js").read_text("utf8")
        self.assertIn(f"MARKS = {json.dumps(list(room.MARKS))}", js)

        self.assertIn(f"WRONG = {json.dumps(list(room.WHY))}", js)
        self.assertIn(f"WHY = {json.dumps(list(room.WHY))}", (collect.ROOT / "desk" / "situation.html").read_text("utf8"))

    def test_a_mark_changes_no_weight_and_no_answer(self):
        """A mark is told to the next Frame as a lesson (owner, 2 January 2027) and goes nowhere else: gate.py alone opens the file, and what the mind counts is the same with it and without it. Praise is not even told."""
        for p in ("mind.py", "llm.py", "brain.py", "osint/briefs.py"):
            self.assertNotIn("marks.jsonl", (collect.ROOT / "intel" / p).read_text("utf8"), p)
        t = {"id": "a", "at": NOW.isoformat(), "question": "q", "region": "Middle East", "state": "leads", "leader": "H1", "answer": "x", "expects": [{"h": "H1", "see": "news:us>iran", "way": "up", "days": 1, "p": .5, "base": .5, "outcome": False}]}
        thoughts = self.file.with_name("thoughts.jsonl")
        thoughts.write_text(json.dumps(t) + "\n", "utf8")
        counted = lambda: {k: v for k, v in mind.reflect(thoughts).items() if k not in ("owner", "shadow")}
        before = counted()
        for word, told in (("useful", 0), ("not useful", 1), ("wrong", 1)):
            room.mark("a", word, NOW, self.root)
            self.assertEqual((counted(), len(mind.reflect(thoughts)["owner"])), (before, told), word)


if __name__ == "__main__":
    unittest.main()
