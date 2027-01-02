"""The thinking layer (intel/mind.py) with scripted models: no network, no language model. `python -m unittest tests.test_mind`"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from intel import mind

NIGHT = datetime.fromisoformat("2027-01-02T02:33+00:00")  # the robot had just reported a US strike on Israel; the titles said "US and Israel strike Iran"
NONE = {"misses": []}


def item(i, kind, root, weight=None):
    return {"id": i, "kind": kind, "by": root, "root": root, "day": "2027-01-02", "text": i, "weight": mind.WEIGHT[kind] if weight is None else weight}


def script(**steps):
    """A model that gives fixed answers, and writes down what it was asked."""
    calls = []

    def model(step, messages):
        calls.append((step, json.loads(messages[1]["content"])))
        got = steps[step]
        return got(calls[-1][1]) if callable(got) else got  # as intel/llm.py hands it over: checked, or None
    model.calls = calls
    return model


HYPS = [mind.NULL, {"id": "H1", "text": "one"}, {"id": "H2", "text": "two"}]


class Weighing(unittest.TestCase):
    def test_ten_copies_of_one_newsroom_are_one(self):
        ev = [item(f"I{n}", "intelligence", "Reuters") for n in range(10)]
        self.assertEqual(mind.weigh(HYPS, ev, [("H1", x["id"], "for") for x in ev])[0]["H1"], .8)

    def test_what_fits_everything_tells_nothing(self):
        ev = [item("R1", "record", "FAA")]
        self.assertEqual(set(mind.weigh(HYPS, ev, [(h["id"], "R1", "for") for h in HYPS])[0].values()), {0})

    def test_claims_and_own_thoughts_weigh_nothing(self):
        ev = [item("C1", "claim", "White House"), item("M1", "memory", "Earlier thought")]
        self.assertEqual(mind.weigh(HYPS, ev, [("H1", "C1", "for"), ("H1", "M1", "for")])[0]["H1"], 0)

    def test_three_ends(self):
        ev = [item("I1", "intelligence", "Reuters"), item("R1", "record", "FAA"), item("S1", "sensor", "adsb.lol")]
        alike = [("H1", x["id"], "for") for x in ev]
        self.assertEqual(mind.conclude(HYPS, ev, alike)["state"], "leads")
        self.assertEqual(mind.conclude(HYPS, ev, alike + [("H2", "I1", "for"), ("H2", "R1", "for"), ("H2", "S1", "for"), ("H0", "I1", "against")])["state"], "cannot tell them apart")
        self.assertEqual(mind.conclude(HYPS, ev[:1], alike[:1])["state"], "not enough evidence")

    def test_one_kind_or_an_unknown_normal_is_not_enough(self):
        ev = [item(f"R{n}", "record", f"list {n}") for n in range(4)] + [item("S1", "sensor", "adsb.lol", .17)]
        self.assertEqual(mind.conclude(HYPS, ev, [("H1", x["id"], "for") for x in ev])["state"], "not enough evidence")


class Thinking(unittest.TestCase):
    frame = {"hypotheses": [{"text": "The US struck Israel."}, {"text": "The US and Israel together struck Iran."}]}

    def test_the_night_of_2_january(self):
        """Even a model that believes the false count cannot make an answer of it: titles alone are not enough."""
        m = script(frame=self.frame, look={"looks": [{"tool": "news", "word": "iran"}]},
                   weigh=lambda g: {"fits": [{"h": "H1", "e": x["id"], "fit": "for"} for x in g["evidence"]], "expects": [{"h": "H2", "see": "news:us>iran", "way": "up", "days": 2}, {"h": "H2", "see": "my own feeling", "way": "up", "days": 2}]})
        t = mind.think("Did the US strike Israel?", m, mind.World(NIGHT), [("news", "israel")], NONE)
        text = " ".join(x["text"] for x in t["evidence"])
        self.assertIn("the US struck Israel", text)
        self.assertIn("the US struck Iran", text)  # the rival's evidence was looked up too
        self.assertEqual((t["state"], t["answer"]), ("not enough evidence", ""))
        self.assertEqual([e["see"] for e in t["expects"]], ["news:us>iran"])  # what nobody can settle is dropped
        self.assertEqual(t["hypotheses"][0], mind.NULL)
        self.assertNotIn("doubt", [s for s, _ in m.calls])

    def strong(self, world):
        kinds = iter([[item("x", "intelligence", "Reuters")], [item("y", "record", "FAA")], [item("z", "sensor", "adsb.lol")]])
        world.use = lambda tool, word: next(kinds, [])
        return [("news", "iran"), ("records", "iran"), ("memory", "iran")]

    def test_the_opponent_only_takes_away(self):
        w = lambda: mind.World(NIGHT)
        fits = lambda g: {"fits": [{"h": "H2", "e": x["id"], "fit": "for"} for x in g["evidence"]], "expects": []}
        a = w()
        t = mind.think("q", script(frame=self.frame, look={"looks": []}, weigh=fits, doubt={"wrong": []}), a, self.strong(a), NONE)
        self.assertEqual((t["state"], t["answer"], t["level"]), ("leads", "The US and Israel together struck Iran.", "moderate"))
        b = w()
        t = mind.think("q", script(frame=self.frame, look={"looks": []}, weigh=fits, doubt={"wrong": [{"e": e, "why": "other event"} for e in ("I1", "R1")]}), b, self.strong(b), NONE)
        self.assertEqual((t["state"], t["answer"]), ("not enough evidence", ""))

    def test_made_up_tools_and_words_do_nothing(self):
        m = script(frame=self.frame, look={"looks": [{"tool": "__init__", "word": "iran"}, {"tool": "news", "word": "../etc"}]}, weigh={"fits": [{"h": "H9", "e": "X1", "fit": "for"}], "expects": []})
        t = mind.think("q", m, mind.World(NIGHT), (), NONE)
        self.assertEqual((t["looked"], t["evidence"], t["state"]), ([], [], "not enough evidence"))

    def test_no_rival_no_thought(self):
        m = script(frame={"hypotheses": [{"text": "only one"}]})
        t = mind.think("q", m, mind.World(NIGHT), (), NONE)
        self.assertEqual((t["state"], t["answer"], t["missing"], len(m.calls)), ("not enough evidence", "", "frame", 1))

    def test_rivals_with_judging_or_banned_words_do_not_stand(self):
        said = ["The US struck Iran.", "A huge US attack on Iran.", "An attack is imminent.", "Was it an exercise?", "It was an exercise."]
        self.assertEqual([h["text"] for h in mind.rivals({"hypotheses": [{"text": t} for t in said]})], [mind.NULL["text"], said[0], said[4]])
        self.assertIsNone(mind.rivals({"hypotheses": [{"text": t} for t in said[:3]]}))

    def test_a_silent_model_means_not_enough_evidence_at_every_step(self):
        fits = lambda g: {"fits": [{"h": "H2", "e": x["id"], "fit": "for"} for x in g["evidence"]], "expects": []}
        good = {"frame": self.frame, "look": {"looks": []}, "weigh": fits, "doubt": {"wrong": []}}
        for step, state in (("frame", "not enough evidence"), ("look", "leads"), ("weigh", "not enough evidence"), ("doubt", "not enough evidence")):
            w = mind.World(NIGHT)
            t = mind.think("q", script(**good | {step: None}), w, self.strong(w), NONE)
            self.assertEqual((t["state"], t.get("missing")), (state, None if step == "look" else step), step)
            self.assertEqual(bool(t["answer"]), state == "leads")

    def test_a_thought_takes_four_calls(self):
        w = mind.World(NIGHT)
        m = script(frame=self.frame, look={"looks": [{"tool": "news", "word": "cuba"}]}, doubt={"wrong": []}, weigh=lambda g: {"fits": [{"h": "H2", "e": x["id"], "fit": "for"} for x in g["evidence"]], "expects": []})
        mind.think("q", m, w, self.strong(w), NONE)
        self.assertEqual([s for s, _ in m.calls], ["frame", "look", "weigh", "doubt"])

    def test_the_chance_of_an_expectation_is_counted_and_not_asked_for(self):
        m = script(frame=self.frame, look={"looks": []}, weigh={"fits": [], "expects": [{"h": "H2", "see": "news:us>iran", "way": "up", "days": 2, "p": .99}]})
        record = {"misses": [], "rivals": {"true": 1, "of": 8}}
        (e,) = mind.think("q", m, mind.World(NIGHT), [("news", "iran")], record)["expects"]
        self.assertEqual((e["p"], e["by"]), (.2, "2027-01-04T02:33+00:00"))

    def test_a_reading_with_a_known_doubt_weighs_nothing(self):
        """As in osint/correlate.py, where it is shown beside an event and never counted."""
        w = mind.World(NIGHT + timedelta(hours=5))
        doubted = [x for r in w.geo.regions for x in w.use("readings", r) if "Known doubt" in x["text"] and "at least" not in x["text"]]
        self.assertTrue(doubted)
        self.assertEqual({x["weight"] for x in doubted}, {0})

    def test_the_past_does_not_know_the_future(self):
        w = mind.World(NIGHT)
        self.assertTrue(w.recs and w.signals)
        self.assertLessEqual(max(datetime.fromisoformat(r["at"]) for r in w.recs), NIGHT)
        self.assertLessEqual(max(s.timestamp for s in w.signals), NIGHT)


class Memory(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "mind" / "thoughts.jsonl"
        e = {"see": "news:us>iran", "way": "up", "days": 1, "then": 0, "step": 3}
        self.t = {"id": "a", "at": NIGHT.isoformat(), "question": "q", "answer": "x", "state": "leads", "leader": "H1", "evidence": [item("I1", "intelligence", "Reuters") | {"text": "words of a newspaper"}],
                  "expects": [e | {"h": "H1"}, e | {"h": "H1", "way": "down"}, e | {"h": "H2"}]}
        mind.keep(self.t, self.file)

    def world(self, after, values):
        w = mind.World(NIGHT)
        w.now, w.observe = NIGHT + timedelta(days=after), lambda *a: values
        return w

    def test_texts_of_others_are_not_stored(self):
        self.assertNotIn("newspaper", self.file.read_text("utf8"))

    def test_settled_once_and_counted(self):
        self.assertEqual(mind.settle(self.world(.5, [20] * 9), self.file), [])  # not before its day
        self.assertEqual([x["outcome"] for x in mind.settle(self.world(2, [20] * 9), self.file)], [True, False, True])
        self.assertEqual(mind.settle(self.world(3, [0] * 9), self.file), [])
        r = mind.reflect(self.file)
        self.assertEqual((r["leader"], r["rivals"], len(r["misses"])), ({"true": 1, "of": 2, "brier": None}, {"true": 1, "of": 1, "brier": None}, 1))

    def test_lessons_are_those_of_the_region_and_of_the_time(self):
        mind.keep(self.t | {"id": "b", "region": "Middle East"}, self.file)
        mind.settle(self.world(2, [20] * 9), self.file)
        self.assertEqual([len(mind.reflect(self.file, r)["misses"]) for r in (None, "Middle East", "Eastern Europe")], [2, 1, 0])
        self.assertEqual(mind.reflect(self.file, before=NIGHT + timedelta(days=1))["leader"]["of"], 0)  # the outcome was not known then

    def test_too_few_readings_are_void(self):
        self.assertEqual({x["outcome"] for x in mind.settle(self.world(2, [20]), self.file)}, {"void"})
        self.assertEqual(mind.reflect(self.file)["leader"]["of"], 0)


if __name__ == "__main__":
    unittest.main()
