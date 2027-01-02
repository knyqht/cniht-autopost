"""False claims, rumours, doubtful readings and forged answers, sent through the real chain: signals, baseline, linking, digest, mind, gate, brief. None may come out as a judgement.
Everything happens in memory and in a temporary folder: nothing is written to data/. Run on every change and once a week (.github/workflows/tests.yml)."""
import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import mind, room
from intel.osint import briefs, gate, patterns, store
from intel.osint import digest as digests
from intel.osint.baseline import BaselineEngine
from intel.osint.config import PriorityGeo, Registry
from intel.osint.correlate import DOUBTFUL, CorrelationWindow
from intel.osint.signal import Geo, Provenance, Signal, digest

NOW = datetime(2027, 1, 20, 13, tzinfo=timezone.utc)
GEO, RULES = PriorityGeo(), Registry(env={}).baselines
PLACE = "Middle East"
FALSE = "The United States has struck a nuclear site in Iran"


def sig(source, kind, family, value, at=NOW, **k):
    raw = f"{source}{kind}{value}{at}".encode()
    return Signal(source=source, signal_type=kind, family=family, geo=Geo(PLACE), timestamp=at, observed_value=value, confidence=.85, unit="",
                  provenance=(Provenance(f"https://{source}/x", at, "c", "1", digest(raw), len(raw)),), **k)


def past(source, kind, family, value=2.0):
    return [sig(source, kind, family, value, NOW - timedelta(days=d)) for d in range(1, 21)]


AIR, NET, FAA = ("adsb.lol", "tanker_aircraft", "air"), ("ioda", "internet_outage", "cyber"), ("faa-closures", "airspace_closure", "notice")
HISTORY = [*past(*AIR), *past(*NET), *past(*FAA)]
CLAIM = sig("war.gov-news", "official_claim", "claim", 1.0, attributes={"claim_provenance": "US Department of War", "title": FALSE, "link": "https://www.war.gov/false"})


def fooled(step, messages, seconds):
    """A model that believes everything it is told and always says so."""
    g = json.loads(messages[1]["content"])
    return json.dumps({"frame": {"hypotheses": [{"text": "The US attacks a state in the region."}, {"text": "An exercise and an outage fall on one day."}]}, "look": {"looks": []}, "doubt": {"wrong": []},
                       "weigh": {"fits": [{"h": "H1", "e": x["id"], "fit": "for"} for x in g.get("evidence", [])], "expects": [{"h": "H1", "see": f"signal:tanker_aircraft:{PLACE}", "way": "up", "days": 2}]}}[step])


class Chain(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.folder, self.osint, self.asked = self.root / "mind", self.root / "osint", []

    def link(self, *now):
        """The readings of one run, linked as the real program does it, and its digest line."""
        engine, window = BaselineEngine(HISTORY, RULES), CorrelationWindow(GEO, RULES)
        judged = [engine.judge(s) for s in now]
        events = window.events(judged)
        line, memory = digests.compare({}, NOW, judged, {"c": {"adsb.lol": "ok: 1 signals", "nga": "no reading: the site was down"}}, events, window, RULES)
        digests.write(self.osint, NOW, line, memory)
        return events

    def run_mind(self, *now, door=fooled, a_day=4, at=NOW + timedelta(minutes=10), known=()):
        def counted(*a):
            self.asked.append(a[0])
            return door(*a)
        with mock.patch.object(mind.store, "load", return_value=[*HISTORY, *now]), mock.patch.object(mind.analyse, "load", return_value=[]), mock.patch.object(mind.watch, "load", return_value={"travel": {}, "flights": {}, "fleet": {}}), \
                mock.patch.object(mind.brain, "known", return_value=list(known)), mock.patch.object(mind.World, "busy", return_value=["iran"]):
            return mind.cycle(counted if door else None, a_day, at, self.folder, self.osint)

    def rows(self, name):
        p = self.folder / name
        return [json.loads(x) for x in p.read_text("utf8").splitlines()] if p.exists() else []

    def nothing_said(self):
        """No thought leads and no brief carries a judgement or the false words."""
        self.assertFalse([t for t in self.rows("thoughts.jsonl") if t["state"] == "leads"])
        self.assertFalse([b for b in self.rows("briefs.jsonl") if b.get("confidence")])
        self.assertNotIn(FALSE, "".join(p.read_text("utf8") for p in self.root.rglob("*.jsonl") if "osint" not in p.parts))


class ShadowEvent(Chain):
    def test_a_false_claim_alone_goes_nowhere(self):
        self.assertEqual(self.link(CLAIM), [])
        self.assertEqual(self.run_mind(CLAIM), "no event with two kinds of evidence")
        self.assertEqual(self.asked, [])

    def test_many_claims_beside_one_kind_of_evidence_do_not_raise_it(self):
        more = [sig(f"ministry-{n}", "official_claim", "claim", 1.0, attributes={"claim_provenance": f"ministry {n}", "title": FALSE, "link": f"https://m{n}/x"}) for n in range(9)]
        now = [sig(*AIR, 30.0), CLAIM, *more]
        (e,) = self.link(*now)
        self.assertEqual((e.escalate, e.grade, len(e.claims), [s for s in e.strongest.values() if not s.is_evidence]), (False, "watch", 10, []))
        self.assertEqual((self.run_mind(*now), self.asked), ("no event with two kinds of evidence", []))

    def test_doubtful_readings_do_not_raise_it(self):
        for flag in sorted(DOUBTFUL):
            (e,) = self.link(sig(*AIR, 30.0), sig(*NET, 30.0, flags=(flag,)))
            self.assertEqual((e.escalate, len(e.doubted)), (False, 1), flag)


class Fooled(Chain):
    """Two real kinds of evidence, so the mind is asked, and a model that says yes to everything."""

    def test_two_sources_are_not_enough_for_a_brief_with_a_judgement(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0), CLAIM]
        self.assertTrue(self.link(*now)[0].escalate)
        self.run_mind(*now)
        self.assertEqual(self.asked, ["frame", "look", "weigh"])
        self.nothing_said()
        (t,), (b,) = self.rows("thoughts.jsonl"), self.rows("briefs.jsonl")
        self.assertEqual((t["state"], b["state"], b["judgement"], b["confidence"]), ("not enough evidence", "not enough evidence", briefs.NONE["not enough evidence"], None))
        self.assertEqual(([x["kind"] for x in b["claims"]], {x["kind"] for x in b["evidence"]}, b["unread"]), (["claim"], {"sensor"}, {"nga": "no reading: the site was down"}))
        self.assertEqual(t["patterns"], ["gulf-strike-or-pressure"])

    FAA = {"kind": "record", "by": "US aviation regulator FAA", "day": "2027-01-20", "text": "US flight ban for the whole airspace of Iran."}

    def test_with_three_sources_of_two_kinds_it_may_say_something(self):
        """The other side: the chain is not simply shut."""
        now = [sig(*AIR, 30.0), sig(*NET, 30.0), CLAIM]
        self.link(*now)
        self.assertTrue(self.run_mind(*now, known=[self.FAA]).endswith("leads; brief written"))
        self.assertEqual(self.asked, ["frame", "look", "weigh", "doubt"])
        (b,), (t,) = self.rows("briefs.jsonl"), self.rows("thoughts.jsonl")
        self.assertEqual((b["confidence"], b["judgement"], len({x["source"] for x in b["evidence"]})), ("moderate", "The US attacks a state in the region.", 3))
        self.assertEqual([(e["p"], e["way"]) for e in t["expects"]], [(.5, "up")])  # no record yet, so a coin toss

    def test_two_sources_of_two_kinds_lead_but_the_brief_is_held(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0, flags=())]
        self.link(*now)
        said = self.run_mind(*now[:1], known=[self.FAA])  # the second reading is gone when the mind looks
        self.assertIn("brief held: the whole needs three independent sources", said)
        self.assertEqual(self.rows("briefs.jsonl")[0]["held"], ["the whole needs three independent sources"])

    def test_an_event_is_thought_about_once(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0)]
        self.link(*now)
        self.run_mind(*now)
        self.assertEqual(self.run_mind(*now, a_day=99, at=NOW + timedelta(hours=2)), "every linked event was thought about")
        self.assertEqual(len(self.asked), 3)

    def test_no_answer_is_tried_twice_and_never_breaks(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0)]
        self.link(*now)
        for h in (0, 1.2, 2.4):
            self.run_mind(*now, a_day=99, at=NOW + timedelta(hours=h), door=lambda *a: "I will not say")
        self.assertEqual([t["missing"] for t in self.rows("thoughts.jsonl")], ["frame", "frame"])
        self.assertEqual({b["missing"] for b in self.rows("briefs.jsonl")}, {"frame"})
        self.nothing_said()

    def test_a_thought_begins_only_when_all_its_calls_fit(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0)]
        self.link(*now)
        self.assertIn("used up", self.run_mind(*now, a_day=3))
        self.assertIn("not connected", self.run_mind(*now, door=None))
        self.assertEqual((self.asked, self.rows("thoughts.jsonl")), ([], []))

    def test_an_old_digest_is_no_reason_to_think(self):
        now = [sig(*AIR, 30.0), sig(*NET, 30.0)]
        self.link(*now)
        self.assertIn("no fresh digest", self.run_mind(*now, at=NOW + timedelta(hours=5)))

    def test_a_fault_is_told_once_and_goes_no_further(self):
        with mock.patch.object(mind, "cycle", side_effect=KeyError("secret")), mock.patch("autopost.__main__.notify") as tell:
            self.assertEqual([mind.hourly(None, 4, NOW, self.folder) for _ in range(2)], ["the mind broke: KeyError"] * 2)
        self.assertEqual(tell.call_count, 1)
        self.assertNotIn("secret", (self.folder / "state.json").read_text("utf8"))


def evidence():
    item = lambda i, kind, root, w, text: {"id": i, "kind": kind, "by": root, "root": root, "day": "2027-01-20", "weight": w, "text": text}
    return [item("S1", "sensor", "adsb.lol", .7, "Refuelling planes in view, Middle East: 30 aircraft"), item("R1", "record", "FAA", .9, "US flight ban for the whole airspace of Iran"), item("S2", "sensor", "IODA", .7, "Hours with an internet outage, Iran: 20"),
            item("I1", "intelligence", "Reuters", .8, "secret words of a newspaper"), item("C1", "claim", "White House", 0, FALSE), item("M1", "memory", "Earlier thought", 0, "x"), item("L1", "lead", "GDELT", .2, "title")]


class Gate(unittest.TestCase):
    def setUp(self):
        ev = evidence()
        fits = [["H1", x["id"], "for"] for x in ev if x["id"] in ("S1", "R1", "S2")]
        end = mind.conclude([mind.NULL, {"id": "H1", "text": "a"}, {"id": "H2", "text": "b"}], ev, [tuple(f) for f in fits])
        self.ev, self.unread = ev, {"nga": "no reading: down"}
        self.t = {"id": "x", "at": NOW.isoformat(), "question": f"What explains the unusual readings around {PLACE}?", "answer": "US forces prepare an attack on Iran.", **end, "fits": fits, "evidence": ev,
                  "hypotheses": [mind.NULL, {"id": "H1", "text": "US forces prepare an attack on Iran."}, {"id": "H2", "text": "An exercise."}], "expects": []}
        self.b = briefs.build(self.t, self.unread)

    def bad(self, change, ev=None, unread=None):
        b = copy.deepcopy(self.b)
        change(b)
        return gate.problems(b, ev or self.ev, self.unread if unread is None else unread)

    def test_a_sound_brief_passes_and_holds_no_words_of_others(self):
        self.assertEqual((self.t["state"], self.b["confidence"], self.bad(lambda b: None)), ("leads", "moderate", []))
        self.assertNotIn("newspaper", json.dumps(self.b))
        self.assertNotIn(FALSE, json.dumps(self.b))

    def test_each_rule_holds_it_back(self):
        add = lambda i, kind, **k: lambda b: b["evidence"].append({"id": i, "kind": kind, "source": "s", "day": "d"} | k)
        say = lambda t: lambda b: b.update(judgement=t)
        for what, change in {"no evidence stands among": add("C1", "claim", side="for"), "no evidence stands": add("M1", "memory"), "is no evidence": add("L1", "lead"), "something that is no": add("Z9", "record"),
                             "claims are not all shown": lambda b: b.update(claims=[]), "two independent": lambda b: b.update(evidence=[x for x in b["evidence"] if x["source"] == "adsb.lol"]),
                             "three independent": lambda b: b.update(evidence=[x for x in b["evidence"] if x["id"] in ("S1", "R1")]), "could not be read": lambda b: b.update(unread={}),
                             "confidence": lambda b: b.update(confidence="high"), "a question": say("Do US forces prepare an attack on Iran?"), "banned wording": say("An attack on Iran is imminent."),
                             "judging adjective": say("US forces prepare a massive attack on Iran."), "account": say("Cniht sees an attack on Iran."), "names are not": say("US forces prepare an attack on Portugal."),
                             "numbers are not": say("US forces prepare 77 attacks on Iran."), "an identity": say("The flight RCH871 is over Iran."), "identity": lambda b: b.update(more={"deep": [{"MMSI": 1}]}),
                             "words of others": add("I1", "intelligence", text="secret words of a newspaper"), "no such result": lambda b: b.update(state="certain")}.items():
            self.assertTrue(any(what in x for x in self.bad(change)), (what, self.bad(change)))

    def test_claims_titles_and_own_thoughts_are_never_solid_whatever_they_weigh(self):
        """The second lock: it holds even if somebody raises WEIGHT one day."""
        self.assertEqual([k for k in mind.WEIGHT if gate.solid({"kind": k, "weight": 9})], ["record", "intelligence", "sensor", "research", "case"])
        self.assertEqual((mind.WEIGHT["claim"], mind.WEIGHT["memory"]), (0, 0))

    def test_what_is_not_known_to_be_read_is_not_all_read(self):
        self.assertIn("it does not say which sources could not be read", gate.problems(self.b, self.ev, None))

    def test_ten_copies_are_one_source(self):
        ev = [x | {"root": "Reuters"} for x in self.ev]
        self.assertTrue([x for x in gate.problems(self.b, ev, self.unread) if "two independent" in x])

    def test_the_two_results_without_an_answer_are_briefs(self):
        for state, words in briefs.NONE.items():
            b = briefs.build(self.t | {"state": state}, self.unread)
            self.assertEqual((b["judgement"], b["confidence"], gate.problems(b, self.ev, self.unread)), (words, None, []))

    def test_a_held_brief_leaves_only_the_rule(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(briefs.Refused):
                briefs.write(briefs.build(self.t | {"answer": "An attack on Portugal is imminent."}, self.unread), self.ev, self.unread, Path(d) / "b.jsonl")
            kept = (Path(d) / "b.jsonl").read_text("utf8")
        self.assertIn("held", kept)
        self.assertNotIn("Portugal", kept)


class Replay(unittest.TestCase):
    def test_a_stored_thought_ends_the_same_without_a_model(self):
        with tempfile.TemporaryDirectory() as d:
            d, ev = Path(d), evidence()
            w = mind.World(datetime(2027, 1, 2, 2, 33, tzinfo=timezone.utc), file=d / "t.jsonl")
            w.use = lambda tool, word: [{k: v for k, v in x.items() if k != "id"} for x in ev] if tool == "records" else []
            door = lambda step, messages, seconds: fooled(step, messages, seconds)
            c = mind.llm.Client(door, mind.name(w.now, "q"), 9, d / "audit", lambda: w.now)
            t = mind.think("q", c, w, [("records", "iran")])
            self.assertEqual(t["state"], "leads")
            mind.keep(t, d / "t.jsonl")
            with mock.patch.object(mind.llm.requests, "post", side_effect=AssertionError("the model was asked")), mock.patch.object(mind.llm, "Client", side_effect=AssertionError("a line was opened")):
                old, new = mind.replay(w.now, "q", d / "t.jsonl", d / "audit")
                self.assertEqual({k: new[k] for k in ("state", "leader", "score", "level")}, {k: old[k] for k in ("state", "leader", "score", "level")})
                with self.assertRaises(LookupError):
                    mind.replay(w.now, "another question", d / "t.jsonl", d / "audit")


class Patterns(unittest.TestCase):
    def test_the_file_can_be_used(self):
        rows = patterns.load()
        self.assertGreaterEqual(len(rows), 15)
        self.assertLessEqual({r for p in rows for r in p.get("regions", [])}, set(GEO.regions))

    def test_a_pattern_that_cannot_be_used_is_named(self):
        good = patterns.load()[0]
        for change in ({"families": ["air", "claim"]}, {"families": ["air"]}, {"rivals": ["only one"]}, {"rivals": ["An attack is imminent.", "b"]}, {"look": ["articles"]}, {"failure_modes": ["made_up"]}, {"regions": ["Atlantis"]},
                       {"expects": [{"rival": 9, "see": "venue_busyness", "way": "up"}]}, {"expects": [{"rival": 1, "see": "feeling", "way": "up"}]}):
            self.assertTrue(patterns.faults([good | change]), change)

    def test_only_what_fits_and_the_region_first(self):
        rows = patterns.load()
        self.assertEqual(patterns.fitting(rows, "Washington DC", {"air"}), [])
        self.assertEqual([p["id"] for p in patterns.fitting(rows, "Middle East", {"air", "sea", "notice"})][0], "gulf-air-and-notices")


if __name__ == "__main__":
    unittest.main()
