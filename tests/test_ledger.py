"""The ledger of incidents (intel/osint/ledger.py), what is settled and counted from it, the owner's marks as lessons, and the numbers behind SHADOW.md. Every incident here is invented (tests/golden/incidents.jsonl)."""
import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import forecast, mind, room, run
from intel.osint import gate, incidents, ledger, patterns, runner, store
from intel.osint.config import PriorityGeo
from intel.osint.signal import Provenance, digest

ROWS = [json.loads(x) for x in (Path(__file__).parent / "golden" / "incidents.jsonl").read_text("utf8").splitlines()]
NOW = datetime(2027, 2, 20, 12, tzinfo=timezone.utc)
ME, EE = "Middle East", "Eastern Europe"
MONTHS = [("ucdp", f"2026-{m:02d}") for m in range(6, 12)]
BY = {r["id"]: r for r in ROWS}


class Folder(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.path = self.dir / "incidents.jsonl"


class Writing(Folder):
    def test_there_and_back_and_only_once(self):
        new, refused = ledger.add(ROWS, NOW, self.path, MONTHS)
        self.assertEqual((new, refused), (ROWS, {}))
        before = self.path.read_bytes()
        self.assertEqual(ledger.load(self.path), (ROWS, [{"source": "ucdp", "month": m, "read_at": NOW.isoformat()} for _, m in MONTHS]))
        changed = [r | {"type": "blockade"} for r in ROWS]
        self.assertEqual(ledger.add(changed, NOW, self.path, MONTHS), ([], {}))
        self.assertEqual(self.path.read_bytes(), before, "a row that is there is never written again")
        self.assertEqual(len(ledger.load(self.path)[1]), len(MONTHS))

    def test_what_is_refused(self):
        good = BY["me-1"]
        src = good["sources"][0]
        for change, want in (({"sources": []}, "sources is missing"), ({"sources": [{"source": "ucdp", "verified": True}]}, "safe address"), ({"sources": [src | {"url": "http://example.org/x"}]}, "safe address"),
                             ({"date": None}, "date is missing"), ({"date": "soon"}, "no day"), ({"date": "2027-03-01"}, "future"), ({"settled_at": "2027-01-10T12:00:00"}, "no day"),
                             ({"actors": ["us", "Invented Person"]}, "actor"), ({"actors": ["Forces of Invented Person"]}, "actor"), ({"actors": None}, "actor"), ({"by": "iraq"}, "actor"), ({"commander": "x"}, "no place here"),
                             ({"type": "scandal"}, "unknown"), ({"region": "Atlantis"}, "unknown"), ({"verification": "sure"}, "unknown"), ({"sources": [src | {"verified": False}]}, "no verified source"),
                             ({"sources": [src | {"source": "war.gov-news"}]}, "claim"), ({"location_geo": "a house in an invented street"}, "place"), ({"location_geo": [26.5, 560]}, "position"),
                             ({"location_geo": [26.5, 56.2], "date": "2027-01-08"}, "too new"), ({"notes": "seen from USS Invented"}, "ship"), ({"first_signal_ts": "yesterday"}, "first signal"),
                             ({"sources": [src | {"ids": [{"mmsi": 1}]}]}, "no place here"), ({"location_geo": {"lat": 1}}, "place"), ({"region": ["Europe"]}, "unknown")):
            with self.assertRaisesRegex(ValueError, want, msg=change) as e:
                ledger.verify_incident(good | change)
            self.assertNotIn("Invented", str(e.exception), "the log is public")
        for r in ROWS:
            self.assertEqual(ledger.verify_incident(r), r)

    def test_what_is_refused_costs_nothing_else(self):
        new, refused = ledger.add([BY["me-1"], BY["me-2"] | {"actors": ["somebody"]}], NOW, self.path)
        self.assertEqual(([r["id"] for r in new], sum(refused.values())), (["me-1"], 1))

    def test_the_first_signal(self):
        u = lambda at, r=ME, **k: {"r": r, "at": at} | k
        lines = [{"unusual": [u("2026-07-02T10:00+00:00"), u("2026-07-01T09:00+00:00", d=True), u("2026-07-01T08:00+00:00", EE), u("2026-06-01T08:00+00:00"), u("2026-07-01T20:00+00:00"), u("2026-07-04T00:00+00:00")]}]
        self.assertEqual(ledger.first_signal(ME, "2026-07-03", lines), "2026-07-01T20:00+00:00")
        self.assertIsNone(ledger.first_signal(ME, "2026-07-03", []))


class Uppsala(Folder):
    PROOF = Provenance("https://ucdpapi.pcr.uu.se/api/gedevents/26.0.11?page=1", NOW, "conflict_reports", "1.0", digest(b"x"), 1)
    EVENT = {"id": 1, "type_of_violence": 1, "code_status": "Clear", "side_a": "Government of Iran", "side_b": "Government of United States of America", "source_headline": "US missiles hit a base", "where_prec": 1, "latitude": 32.0,
             "longitude": 53.0, "country": "Iran", "event_clarity": 1, "date_prec": 1, "date_start": "2026-11-03", "deaths_a": 4, "deaths_b": 0, "deaths_civilians": 0, "best": 4}

    def rows(self, **change):
        return ledger.recorded([self.EVENT | change], self.PROOF, PriorityGeo())

    def test_the_rows_of_a_run_are_sound_and_name_nobody(self):
        r = runner.run(["conflict_reports"], dry=True)
        self.assertTrue(r.incidents and r.covered)
        self.assertEqual({x["type"] for x in r.incidents}, {"air_strike", "force_not_specified"})
        new, refused = ledger.add(r.incidents, NOW, self.path, r.covered)
        self.assertEqual((len(new), refused), (3, {}))
        self.assertNotIn("INVENTED", self.path.read_text("utf8"), "neither a person nor the title of a newspaper")
        self.assertEqual({x["verification"] for x in new if x["date"] == "2026-11-05"}, {"likely"}, "the programme itself still checks this one")

    def test_who_struck_is_taken_from_who_died(self):
        self.assertEqual([(r["by"], r["actors"], r["location_geo"], r["region"], r["type"], r["verification"]) for r in self.rows()], [("us", ["iran", "us"], "iran", ME, "air_strike", "confirmed")])
        self.assertNotIn("by", self.rows(deaths_b=1)[0])
        self.assertNotIn("by", self.rows(deaths_a=0)[0])
        self.assertEqual(self.rows(side_a="Forces of Invented Person")[0]["actors"], ["us"])

    def test_what_has_no_day_or_place_is_left_out(self):
        for change in ({"date_prec": 4}, {"where_prec": 6}, {"date_start": None}, {"country": "Nowhere", "latitude": -60.0, "longitude": 0.0}):
            self.assertEqual(self.rows(**change), [], change)
        self.assertEqual(self.rows(date_prec=2)[0]["verification"], "likely")
        self.assertEqual(self.rows(country="Yemen (North Yemen)", latitude=15.3, longitude=44.2)[0]["region"], ME, "where the forecasts about it look")

    def test_kinds(self):
        self.assertEqual([incidents.recorded(*x) for x in ((3, "", 30), (3, "", 3), (1, "Drones hit a cargo ship", 1), (1, "", 9))], ["mass_killing", "force_not_specified", "naval_incident", "force_not_specified"])


class BaseRates(Folder):
    def setUp(self):
        super().setUp()
        ledger.add(ROWS, NOW, self.path, MONTHS)
        self.known = ledger.load(self.path)

    def test_incidents_by_opportunities(self):
        """Six months are twelve halves. Two strikes in one half are one; a bombing that is likely counts, an unconfirmed strike does not, nor does one in a month that was not read."""
        self.assertEqual(ledger.base_rate(self.known, ["air_strike", "bombing"], ME), {"rate": .17, "yes": 2, "of": 12})
        self.assertEqual(ledger.base_rate(self.known, ["ground_fighting"], EE), {"rate": 0, "yes": 0, "of": 12})

    def test_unknown_is_not_zero(self):
        self.assertEqual(ledger.base_rate(([], []), ["air_strike"], ME), "unknown")
        self.assertEqual(ledger.base_rate((self.known[0], self.known[1][:5]), ["air_strike"], ME), "unknown")
        self.assertEqual(ledger.base_rate(self.known, ["air_strike"], ME, NOW - timedelta(days=1)), "unknown", "the months were not read yet")

    def test_patterns_carry_it(self):
        got = {p["id"]: p["base_rate"] for p in patterns.load(known=self.known)}
        self.assertEqual(got["gulf-strike-or-pressure"], {ME: {"rate": .17, "yes": 2, "of": 12}})
        self.assertEqual(got["washington-crisis-staff"], {"Washington DC": "unknown"})
        self.assertEqual({x for p in patterns.load(known=([], [])) for x in p["base_rate"].values()}, {"unknown"})
        p = patterns.load()[0]
        self.assertTrue([x for x in patterns.faults([p | {"incidents": ["scandal"]}]) if "kind of incident" in x])

    def test_the_past_does_not_see_what_was_taken_up_later(self):
        for at, ids, months in ((NOW, 8, 6), (NOW - timedelta(days=10), 6, 0), (datetime(2027, 1, 2, tzinfo=timezone.utc), 0, 0)):
            w = mind.World(at, osint=self.dir)
            self.assertEqual((len(w.ledger[0]), len(w.ledger[1])), (ids, months), at)
        self.assertNotIn("me-6", {r["id"] for r in mind.World(datetime(2027, 1, 20, tzinfo=timezone.utc), osint=self.dir).ledger[0]})


class Settling(Folder):
    ASKED, LAST = datetime(2027, 1, 1, 9, tzinfo=timezone.utc), datetime(2027, 1, 14, 23, 59, tzinfo=timezone.utc)
    AFTER = LAST + timedelta(days=1)

    def one(self, known=(), now=None, kind="strike", said=None, **more):
        book = {"q": {"kind": kind, "country": "iran", "p": .3, "by": self.LAST.isoformat(), "asked": self.ASKED.isoformat(), "text": "x", "outcome": None} | more}
        self.done = forecast.settle(book, [], {"flights": {}}, now or self.AFTER, known, said)
        return book["q"]

    def test_a_sure_match_settles_by_itself(self):
        f = self.one([BY["me-6"]])
        self.assertEqual((f["outcome"], f["settled"], self.done), (True, "2027-01-05T12:00+00:00", ["q"]))
        self.assertIn("me-6", f["how"])
        self.assertEqual(self.one([BY["me-6"] | {"by": "iran"}], kind="back")["outcome"], True)

    def test_what_may_be_it_waits_for_the_owner(self):
        r = BY["me-6"]
        for unsure in ({"verification": "likely"}, {"location_geo": "iraq"}, {"date": "2027-01-01"}):
            f = self.one([r | unsure])
            self.assertEqual((f["outcome"], f.get("void"), f["waits"]["for"], self.done), (None, None, ["me-6"], []), unsure)
        self.assertIn("waits", self.one([{k: v for k, v in r.items() if k != "by"}]), "nobody knows who struck")

    def test_what_is_no_match(self):
        """Another state, another time, another region, the other way round, and what nobody has verified: without readings the question is void, as before, and never a yes."""
        r = BY["me-6"]
        for other in ({"actors": ["israel", "iran"], "by": "israel"}, {"date": "2026-12-20"}, {"date": "2027-01-20"}, {"region": EE}, {"by": "iran"}, {"verification": "unconfirmed"}, {"type": "blockade"}):
            f = self.one([r | other])
            self.assertEqual((f["outcome"], f.get("void"), "waits" in f), (None, "too few readings", False), other)

    def test_before_its_last_day_nothing_waits(self):
        self.assertNotIn("waits", self.one([BY["me-6"] | {"verification": "likely"}], self.ASKED + timedelta(days=6)))

    def test_the_owners_answer(self):
        unsure, wait = [BY["me-6"] | {"verification": "likely"}], {"waits": {"since": self.AFTER.isoformat(), "for": ["me-6"]}}
        self.assertEqual([self.one(unsure, said={"q": a}, **wait)["outcome"] for a in ("yes", "no", "nobody can say")], [True, False, None])
        self.assertTrue(self.one(unsure, said={"q": "nobody can say"}, **wait)["void"])
        self.assertNotIn("void", self.one(unsure, self.AFTER + timedelta(days=13), **wait))
        self.assertTrue(self.one(unsure, self.AFTER + timedelta(days=15), **wait)["void"], "silence is no answer")

    def test_it_is_asked_for_once_and_answered_in_fixed_words(self):
        (self.dir / "data").mkdir()
        book = {"q": {"kind": "strike", "country": "iran", "p": .3, "by": "2027-01-14T23:59+00:00", "asked": self.ASKED.isoformat(), "text": "A US strike on Iran", "outcome": None}}
        with mock.patch.multiple(forecast, FILE=self.dir / "data" / "forecasts.json", ANSWERS=self.dir / "data" / "forecast_answers.jsonl", learn=lambda *a: False, plan=lambda *a: {}), mock.patch.object(run, "tell") as tell, \
                mock.patch.object(run.analyse, "load", return_value=[]), mock.patch.object(run.watch, "load", return_value={"flights": {}}), mock.patch.object(run.watch, "old", return_value=False), mock.patch.object(run.watch, "save"), \
                mock.patch.object(run.arms, "load", return_value={"looked": f"{self.AFTER:%Y-%m-%d}"}), mock.patch.object(run.arms, "update", return_value=[]), mock.patch.object(run.arms, "save"), \
                mock.patch.object(run.ledger, "load", return_value=([BY["me-6"] | {"verification": "likely"}], [])):
            forecast.save(book)
            with self.assertRaises(LookupError):
                room.settle("q", "yes", NOW, self.dir)
            said = run.upkeep(self.AFTER)
            run.upkeep(self.AFTER + timedelta(hours=1))
            self.assertEqual(tell.call_count, 1)
            self.assertIn("1 waiting for your answer", " ".join(said))
            for name, word in (("q", "maybe"), ("zz", "yes")):
                with self.assertRaises((ValueError, LookupError)):
                    room.settle(name, word, NOW, self.dir)
            room.settle("q", "no", NOW, self.dir)
            run.upkeep(self.AFTER + timedelta(hours=2))
            self.assertEqual((forecast.load()["q"]["outcome"], forecast.waiting(forecast.load())), (False, []))


class Feedback(Folder):
    """A mark of the owner: into the file, into the lessons of the next Frame there, and into the history of the gate."""

    def setUp(self):
        super().setUp()
        self.mind = self.dir / "data" / "mind"
        self.mind.mkdir(parents=True)
        t = lambda i, region: {"id": i, "at": "2027-01-20T13:00+00:00", "question": "q", "region": region, "state": "leads", "leader": "H1", "answer": f"Answer {i}.", "expects": []}
        (self.mind / "thoughts.jsonl").write_text("".join(json.dumps(x) + "\n" for x in (t("a", ME), t("b", EE))), "utf8")
        (self.mind / "briefs.jsonl").write_text("".join(json.dumps({"id": i, "at": "2027-01-20T13:00+00:00"} | more) + "\n" for i, more in (("a", {}), ("b", {}), ("h", {"held": ["an identity"]}))), "utf8")

    def test_the_whole_way(self):
        at = datetime(2027, 1, 21, 9, tzinfo=timezone.utc)
        room.mark("a", "wrong", at, self.dir, room.WHY[0])
        f = self.mind / "thoughts.jsonl"
        told = mind.reflect(f, ME)["owner"]
        self.assertEqual(told, ['2027-01-20: the owner marked the answer "Answer a." as wrong: it mixes up who did what.'])
        self.assertEqual((mind.reflect(f, EE)["owner"], mind.reflect(f, ME, at - timedelta(hours=1))["owner"]), ([], []), "another region, and a time when it was not said yet")
        asked = []
        mind.think("q", lambda step, messages: asked.append(json.loads(messages[1]["content"])), mind.World(at, file=f, osint=self.dir), region=ME)
        self.assertEqual(asked[0]["lessons"], told)
        self.assertEqual([(x["id"], x["by"], x["rules"]) for x in gate.history(self.mind)], [("h", "gate", ["an identity"]), ("a", "owner", [room.WHY[0]])])
        self.assertEqual(mind.reflect(f)["shadow"]["gate_failures"], {"gate": 1, "owner": 1})
        room.mark("a", "useful", at + timedelta(hours=1), self.dir)
        self.assertEqual(([x["id"] for x in gate.history(self.mind)], mind.reflect(f)["owner"]), (["h"], []), "a mark taken back takes both back")

    def test_a_reason_is_one_of_the_fixed_ones(self):
        for word, why in (("wrong", "free text about somebody"), ("useful", room.WHY[0])):
            with self.assertRaises(ValueError):
                room.mark("a", word, NOW, self.dir, why)
        self.assertFalse((self.mind / "marks.jsonl").exists())


class Shadow(Folder):
    """SHADOW.md is a rule for the owner. The code gives its numbers and never says that it is met."""

    def test_an_expectation_is_scored_against_what_usually_happens(self):
        w = object.__new__(mind.World)
        w.now, w.rules = NOW, {"tanker_aircraft": {"floor": 1.0}}
        hours = [(NOW - timedelta(hours=3 * i), 9.0 if NOW - timedelta(hours=3 * i) > NOW - timedelta(days=30) else 2.0) for i in range(8 * 50)]
        w.series = lambda see: hours
        see = f"signal:tanker_aircraft:{ME}"
        self.assertEqual(w.usual(see, "down", 1), .02)
        self.assertGreater(w.usual(see, "up", 1), .02)
        w.series = lambda see: hours[:8 * 10]
        self.assertIsNone(w.usual(see, "up", 1), "ten days say nothing")

    def test_the_numbers(self):
        e = lambda h, outcome, **k: {"h": h, "see": "news:us>iran", "way": "up", "days": 1, "p": .8, "base": .5, "outcome": outcome} | k
        rows = [{"id": "a", "at": NOW.isoformat(), "question": "q", "state": "leads", "leader": "H1", "answer": "x", "expects": [e("H1", True), e("H1", False), e("H1", True, base=None), e("H1", "void"), e("H2", True)]},
                {"id": "b", "at": NOW.isoformat(), "question": "q", "state": "not enough evidence", "leader": "H0", "answer": "", "missing": "frame", "expects": []}]
        f = self.dir / "thoughts.jsonl"
        f.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf8")
        self.assertEqual(mind.reflect(f)["shadow"], {"cycles": 1, "scored": 2, "brier": .34, "brier_of_base_rate": .25, "gate_failures": {}})

    def test_the_rule_is_written_and_nothing_else_reads_the_mind(self):
        text = (store.ROOT / "SHADOW.md").read_text("utf8")
        for word in ("at least 30", "Brier", "zero gate failures", "in writing"):
            self.assertIn(word, text)
        for p in (store.ROOT / "intel").rglob("*.py"):
            if p.name not in ("mind.py", "labels.py", "llm.py", "room.py", "gate.py", "briefs.py", "ledger.py"):
                self.assertNotRegex(p.read_text("utf8"), r"import[^\n]*\bmind\b|thoughts\.jsonl|briefs\.jsonl", p.name)


if __name__ == "__main__":
    unittest.main()
