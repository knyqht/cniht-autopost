"""Reports of armed violence and what was built around them: counts per region with a full proof and nobody's name, copies counted once, all press in one kind of evidence, readings that come late or cannot stand,
sources that break, earlier episodes, and the words for confidence and chance. Everything is read from invented files."""
import io
import json
import tempfile
import unittest
import zipfile
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import brain, forecast, mind
from intel.osint import briefs, episodes, gate, incidents, reliability, runner, store, verify
from intel.osint.collectors.reports import ConflictReports, articles, fit, stories
from intel.osint.config import PriorityGeo, Registry
from intel.osint.correlate import CorrelationWindow
from intel.osint.net import FetchError
from intel.osint.signal import IDENTITIES, Geo, Provenance, Signal, _keys, digest

NOW = datetime(2027, 1, 20, 13, tzinfo=timezone.utc)
GEO, REG = PriorityGeo(), Registry(env={})
SRC, RULES = {s["id"]: s for s in REG.sources}, REG.baselines
PLACE = "Middle East"


def sig(source="gdelt", kind="conflict_reports", family="report", value=9.0, at=NOW, region=PLACE, raw=None, **k):
    raw = raw or f"{source}{kind}{value}{at}{region}".encode() * 3
    return Signal(source=source, signal_type=kind, family=family, geo=Geo(region), timestamp=at, observed_value=value, confidence=k.pop("confidence", .8), unit="",
                  provenance=k.pop("provenance", (Provenance(f"https://{source}.example/x", at, "c", "1", digest(raw), len(raw)),)), **k)


def odd(*a, **k):
    return replace(sig(*a, **k), baseline_value=1.0, z_score=8.0, direction="up")


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = runner.run(["conflict_reports"], dry=True).signals
        cls.by = {(s.source, s.geo.region): s for s in cls.got}

    def test_only_counts_per_region_with_a_full_proof(self):
        self.assertEqual({s.source for s in self.got}, {"gdelt", "gdelt-translated", "ucdp"})
        for s in self.got:
            self.assertIn(s.geo.region, GEO.regions)
            self.assertEqual(s.geo, GEO.region(s.geo.region), "the middle of the region, never the place of a report")
            self.assertEqual(s.observed_value, int(s.observed_value))
            self.assertTrue(s.provenance)
            for p in s.provenance:
                self.assertTrue(p.url.startswith("https://") and p.fetched_at.tzinfo and p.collector == "conflict_reports" and p.version and p.size)
                self.assertRegex(p.payload_sha256, r"^[0-9a-f]{64}$")

    def test_who_did_it_is_never_taken_over(self):
        """The invented files name an actor in every row. It must not come out, neither in a signal nor in the line that is stored."""
        r = runner.run(["conflict_reports"], dry=True)
        said = json.dumps(store.pack(r), default=str)
        self.assertNotIn("INVENTED", said)
        self.assertNotIn("actor", said.lower())
        for s in self.got:
            self.assertFalse(_keys(s.attributes) & IDENTITIES)
            self.assertLessEqual(set(s.attributes), {"sites", "kinds", "links", "original_language", "month", "events", "months_known", "middle_month"})

    def test_copies_of_one_text_are_one_story(self):
        s = self.by["gdelt", PLACE]  # five articles: three sites with one agency's text, a tanker, a bomb in Baghdad
        self.assertEqual((s.observed_value, s.attributes["sites"], s.attributes["kinds"]), (3, 5, {"air_strike": 1, "naval_incident": 1, "bombing": 1}))
        self.assertEqual(s.flags, ())

    def test_what_is_left_out(self):
        """A quarrel on a market, a place in the US, something a year old, no place. And Washington has no count at all, because 0 would be wrong."""
        links = " ".join(x for s in self.got for x in s.attributes.get("links", []))
        for word in ("quarrel", "washington", "last-year", "no-place"):
            self.assertNotIn(word, links)
        self.assertNotIn(("gdelt", "Washington DC"), self.by)

    def test_a_crime_is_no_armed_force_and_its_link_is_never_shown(self):
        self.assertIsNone(incidents.kind("190", "police constable charged with murder of attorney", True))
        self.assertIsNone(incidents.kind("192", "weird wicked worthy facts southchurch hall", True))
        self.assertEqual(incidents.kind("190", "army repels attack on border town", True), "force_not_specified")
        self.assertFalse(fit("https://a.example/police-constable-charged-after-attack", "air_strike", False))
        self.assertFalse(fit("https://a.example/uss-invented-hit-by-missile-strike", "air_strike", False))
        self.assertFalse(fit("https://a.example/forte12-drone-strike-on-port", "air_strike", False))
        self.assertTrue(fit("https://a.example/drone-strike-on-port", "air_strike", False))
        self.assertFalse(fit("https://a.example/ataka-na-gorod", "force_not_specified", True))

    def test_translated_reports_keep_their_doubt(self):
        s = self.by["gdelt-translated", PLACE]
        self.assertEqual((s.attributes["original_language"], set(s.flags)), ("not English", {"machine_translated", "few_separate_reports", "at_least"}))
        loud = odd("gdelt-translated", value=99.0, flags=("machine_translated",))
        self.assertFalse(CorrelationWindow(GEO, RULES).counts(loud))

    def test_deaths_are_a_long_view_and_never_an_event(self):
        s = self.by["ucdp", "Eastern Europe"]
        self.assertEqual((s.observed_value, s.attributes["events"]), (320, 2))
        self.assertNotIn("conflict_deaths", RULES)

    def test_a_link_without_words_is_matched_by_place_and_kind(self):
        found = {f"https://{x}.example/{n}": ("air_strike", "IR", (1.0, 2.0)) for n, x in enumerate("abc", 100000)}
        g, = stories(found)
        self.assertEqual((len(g["sites"]), g["unread"]), (3, True))

    def test_actor_columns_are_not_read(self):
        raw = (Path(verify.__file__).parent / "fixtures" / "gdelt_events.zip").read_bytes()
        self.assertIn(b"INVENTED ACTOR", zipfile.ZipFile(io.BytesIO(raw)).read("gdelt_events.CSV"))
        self.assertNotIn("INVENTED ACTOR", repr(articles(raw)))
        self.assertFalse([x for x in articles(raw) if "washington-strikes" in x], "a place in the US is mostly where somebody spoke")


class Kinds(unittest.TestCase):
    def test_rules(self):
        for code, words, want in (("195", "", "air_strike"), ("190", "missiles hit a depot", "air_strike"), ("190", "oil tanker shelled in strait", "naval_incident"), ("194", "artillery duel", "ground_fighting"), ("1831", "", "bombing"),
                                  ("191", "", "blockade"), ("192", "", "occupation"), ("196", "", "ceasefire_broken"), ("190", "", "force_not_specified"), ("203", "", "mass_killing"), ("2042", "", "weapon_of_mass_destruction"),
                                  ("182", "man beaten", None), ("186", "", None), ("193", "", None), ("043", "", None)):
            self.assertEqual(incidents.kind(code, words), want, (code, words))


class OneRoot(unittest.TestCase):
    """However many press-derived sources report one strike, it is one kind of evidence."""
    events = staticmethod(lambda *s, **k: CorrelationWindow(GEO, RULES, **k).events(list(s)))

    def test_press_sources_never_confirm_each_other(self):
        e, = self.events(odd("gdelt"), odd("another-press-list"))
        self.assertEqual((e.escalate, set(e.strongest)), (False, {"report"}))

    def test_a_sensor_beside_them_does(self):
        e, = self.events(odd("gdelt"), odd("adsb.lol", "tanker_aircraft", "air"))
        self.assertEqual((e.escalate, set(e.strongest)), (True, {"report", "air"}))

    def test_every_press_source_of_the_registry_is_of_that_kind(self):
        for s in runner.run(["conflict_reports"], dry=True).signals:
            self.assertEqual((s.family, s.is_evidence), ("report", True))

    def test_reports_are_a_lead_for_the_mind_and_nothing_for_a_piece(self):
        w = object.__new__(mind.World)
        w.now, w.geo, w.rules, w.signals = NOW, GEO, RULES, [sig(at=NOW - timedelta(hours=1)), sig("adsb.lol", "tanker_aircraft", "air", at=NOW - timedelta(hours=1))]
        w.engine = mind.BaselineEngine([], RULES)
        got = {x["by"]: x for x in w.readings(PLACE)}
        self.assertEqual(got["News reports (GDELT Project)"]["kind"], "lead")
        self.assertFalse(gate.solid(got["News reports (GDELT Project)"] | {"weight": 1}))
        r = {"source": "gdelt", "signal_type": "conflict_reports", "family": "report", "z_score": 9, "counted": True, "at": NOW.isoformat(), "signals": [{"observed_value": 9, "unit": "", "place": PLACE}]}
        self.assertEqual(brain.measured({"readings": [r]}, PLACE), [])
        self.assertEqual(len(brain.measured({"readings": [r | {"source": "adsb.lol", "signal_type": "tanker_aircraft", "family": "air"}]}, PLACE)), 1)


class Verifying(unittest.TestCase):
    def why(self, *signals, now=NOW):
        got, why = verify.check(list(signals), REG, GEO, now)
        self.assertEqual(len(got), len(signals), "nothing is ever dropped")
        for s in got:
            self.assertEqual(bool(why.get(s.source)), verify.FLAG in s.flags)
        return " ".join(x for v in why.values() for x in v)

    def test_a_sound_signal_passes(self):
        self.assertEqual(self.why(sig("firms", "thermal_cluster", "thermal")), "")

    def test_what_cannot_stand(self):
        firms = lambda **k: sig("firms", "thermal_cluster", "thermal", **k)
        self.assertIn("not in the registry", self.why(sig("nobody")))
        self.assertIn("future", self.why(firms(at=NOW + timedelta(hours=2))))
        self.assertIn("older", self.why(firms(at=NOW - timedelta(days=9))))
        self.assertIn("no safe address", self.why(firms(provenance=(Provenance("http://x.example", NOW, "c", "1", digest(b"y"), 1),))))
        self.assertIn("place", self.why(replace(firms(), geo=Geo(PLACE, 0, 0))))
        self.assertIn("place", self.why(replace(firms(), geo=Geo(PLACE, 60, 10))))
        self.assertIn("two values", self.why(firms(value=1.0), firms(value=2.0)))

    def test_the_same_bytes_are_not_two_kinds(self):
        raw = b"z" * 200
        self.assertIn("same bytes", self.why(sig("firms", "thermal_cluster", "thermal", raw=raw), sig("ioda", "internet_outage", "cyber", raw=raw)))
        self.assertEqual(self.why(sig("firms", "thermal_cluster", "thermal", raw=b"[]"), sig("ioda", "internet_outage", "cyber", raw=b"[]")), "", "an empty answer looks the same everywhere")

    def test_what_fails_is_shown_and_not_counted(self):
        window = CorrelationWindow(GEO, RULES)
        good, bad = odd("firms", "thermal_cluster", "thermal"), odd("firms", "thermal_cluster", "thermal", flags=("unverified",))
        self.assertEqual((window.counts(good), window.counts(bad)), (True, False))
        e, = window.events([odd("adsb.lol", "tanker_aircraft", "air"), bad])
        self.assertFalse(e.escalate)


class Sources(unittest.TestCase):
    def test_every_source_that_is_on_has_read_terms_and_a_credit(self):
        for s in REG.sources:
            if s["enabled"]:
                self.assertNotRegex(s["terms"], "NOT READ|NOT ALLOWED", s["id"])
                self.assertTrue(s.get("attribution"), s["id"])
        for i, s in SRC.items():
            if s["collector"] == "conflict_reports":
                self.assertTrue(s["attribution"] and (not s["enabled"] or REG.entry(s)["terms_note"]), i)

    def test_refusals_are_written_down_and_none_has_a_source(self):
        self.assertLessEqual({"liveuamap", "acled", "adsb-fi"}, set(REG.refused))
        self.assertFalse(set(REG.refused) & set(SRC))

    def test_ucdp_waits_for_its_token_without_an_alarm(self):
        self.assertEqual((SRC["ucdp"]["secrets"], REG.state(SRC["ucdp"])), (["UCDP_TOKEN"], "no key: UCDP_TOKEN"))
        with tempfile.TemporaryDirectory() as d:
            d, later = Path(d), lambda h, **s: runner.Report(NOW + timedelta(hours=h), False, [], {"c": s})
            for h in (0, 30):
                store.beat(later(h, ucdp="no key: UCDP_TOKEN", firms="ok: 0 signals"), d)
            self.assertEqual(store.health(NOW + timedelta(hours=30), {"ucdp", "firms"}, d), {})
            store.beat(later(31, ucdp="ok: 0 signals"), d)
            store.beat(later(60, ucdp="no key: UCDP_TOKEN", firms="ok: 0 signals"), d)
            self.assertIn("ucdp", store.health(NOW + timedelta(hours=60), {"ucdp", "firms"}, d), "a key that was lost is a fault")

    def test_a_month_is_read_once_and_page_by_page(self):
        asked = []
        event = {"latitude": 33.3, "longitude": 44.4, "best": 2, "side_a": "INVENTED ACTOR"}

        class Api:
            def get(self, url, params, head):
                asked.append((url.rsplit("/", 1)[1], params["page"]))
                if not url.endswith("26.0.11"):
                    raise FetchError("HTTP 404")
                raw = json.dumps({"TotalPages": 2, "Result": [event]}).encode()
                return mock.Mock(json=lambda: json.loads(raw), provenance=Provenance(url, NOW, "conflict_reports", "1.0", digest(raw), len(raw)))

        with tempfile.TemporaryDirectory() as d:
            c = object.__new__(ConflictReports)
            c.ctx = mock.Mock(now=NOW, geo=GEO, registry=Registry(env={"UCDP_TOKEN": "x"}), fetch=Api(), state=store.State(Path(d) / "a", Path(d) / "b.json"))
            first = {s.geo.region: s for s in c.ucdp(SRC["ucdp"])}
            self.assertEqual((first[PLACE].observed_value, first[PLACE].attributes["month"]), (4, "2026-11"))
            self.assertEqual([x for x in asked if x[0] == "26.0.11"], [("26.0.11", 1), ("26.0.11", 2)], "the pages are counted from 1")
            self.assertEqual(list(c.ucdp(SRC["ucdp"])), [], "nothing new is no fault")
            self.assertEqual(len([x for x in asked if x[0] == "26.0.11"]), 2)

    def test_a_source_that_breaks_counts_less_and_recovers(self):
        line = lambda d, ok, bad=(): {"at": (NOW - timedelta(days=d)).isoformat(), "ok": list(ok), "bad": {x: "no reading: KeyError" for x in bad}}
        broken = [line(d, ["firms"], ["ioda"]) for d in range(1, 21)]
        t = reliability.trust(broken, REG, NOW)
        self.assertEqual(t, {"ioda": .2})
        self.assertGreater(reliability.trust(broken[:5] + [line(d, ["ioda"]) for d in range(6, 29)], REG, NOW)["ioda"], .8)
        self.assertEqual(reliability.trust([line(1, [], []) | {"bad": {"ioda": "no reading: HTTP 503"}}], REG, NOW), {}, "a site that was down says nothing about its readings")
        s = odd("ioda", "internet_outage", "cyber")
        self.assertEqual([CorrelationWindow(GEO, RULES, trust=x).counts(s) for x in ({}, {"ioda": .9}, t)], [True, True, False])
        pair = [s, odd("adsb.lol", "tanker_aircraft", "air")]
        full, less = (CorrelationWindow(GEO, RULES, trust=x).events(pair)[0].score for x in ({}, {"ioda": .9}))
        self.assertLess(less, full)


class Late(unittest.TestCase):
    def test_a_late_reading_belongs_to_the_time_it_is_about(self):
        """A satellite picture read two days later must meet the flights of that day, not today's."""
        then, window = NOW - timedelta(days=2), CorrelationWindow(GEO, RULES)
        picture, flights, today = odd("firms", "thermal_cluster", "thermal", at=then), odd("adsb.lol", "tanker_aircraft", "air", at=then - timedelta(hours=2)), odd("ioda", "internet_outage", "cyber", at=NOW)
        self.assertGreaterEqual(window.back([picture], NOW), NOW - flights.timestamp)
        self.assertEqual(window.back([today], NOW), timedelta(hours=18))
        self.assertEqual(window.back([odd("firms", "thermal_cluster", "thermal", at=NOW - timedelta(days=300))], NOW), timedelta(days=10), "never without end")
        linked = [e for e in window.events([picture, flights, today]) if e.escalate]
        self.assertTrue(linked and all(set(e.strongest) == {"thermal", "air"} and e.start <= then < e.end for e in linked))


class Episodes(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def test_rows_hold_states_and_kinds_only_and_come_once(self):
        d = NOW - timedelta(days=1)
        seen = [sig(at=d, attributes={"kinds": {"air_strike": 4}}), sig(at=d - timedelta(hours=1), attributes={"kinds": {"air_strike": 6}}),
                sig("gdelt-translated", at=d, flags=("machine_translated",), attributes={"kinds": {"bombing": 9}})]
        recs = [{"at": d.isoformat(), "signals": {"leads": {"status": "ok", "data": {"deeds": {"us>iran": 12, "iran>us": 1}}}}}]
        lines = [{"at": d.isoformat(), "events": [{"r": PLACE, "from": d.isoformat(), "f": {"air": "adsb.lol", "cyber": "ioda"}}, {"r": "South Asia", "from": d.isoformat(), "f": {"air": "x", "claim": "y"}}]}]
        new = episodes.update(self.dir, seen, recs, lines, NOW)
        self.assertEqual([(r["kind"], r["actor"], r["target"], r.get("stories"), r.get("sites")) for r in new],
                         [("air_strike", "", "", 6, None), ("strike_in_titles", "us", "iran", None, 12), ("linked_readings", "", "", None, None)])
        self.assertEqual(episodes.update(self.dir, seen, recs, lines, NOW), [])
        for r in episodes.load(self.dir):
            self.assertLessEqual(set(r), {"day", "region", "kind", "actor", "target", "source", "stories", "sites", "families"})
            self.assertFalse(set(r) & IDENTITIES)
            self.assertTrue(all(x in {"", "us", *mind.leads.STATES} for x in (r["actor"], r["target"])))

    def test_the_link_fades_and_the_future_is_not_seen(self):
        row = lambda days, kind: {"day": (NOW.date() - timedelta(days=days)).isoformat(), "region": PLACE, "kind": kind, "actor": "", "target": ""}
        table = [row(14, "bombing"), row(28, "air_strike"), row(0, "blockade"), row(-3, "occupation")]
        got = episodes.prior(table, PLACE, NOW)
        self.assertEqual([(x["kind"], x["link"]) for x in got], [("bombing", .5), ("air_strike", .25)])

    def test_the_mind_can_ask_and_learns_nothing_it_could_count_as_evidence(self):
        d = (NOW.date() - timedelta(days=2)).isoformat()
        (self.dir / "episodes.jsonl").write_text(json.dumps({"day": d, "region": PLACE, "kind": "strike_in_titles", "actor": "us", "target": "iran"}) + "\n", "utf8")
        w = mind.World(NOW, osint=self.dir)
        x = w.use("episodes", PLACE)[0]
        self.assertEqual((x["kind"], x["weight"], gate.solid(x)), ("memory", 0, False))
        self.assertIn("the US against Iran", x["text"])
        self.assertEqual(w.use("episodes", "iran"), [], "it takes a region")


class Words(unittest.TestCase):
    EV = [{"id": f"S{i}", "kind": k, "by": b, "root": b, "day": "2027-01-20", "text": "Refuelling planes in view.", "weight": .8} for i, (k, b) in enumerate((("sensor", "adsb.lol"), ("sensor", "NASA FIRMS"), ("record", "FAA")), 1)]

    def brief(self, **k):
        t = {"id": "t", "at": NOW.isoformat(), "question": f"What explains the unusual readings around {PLACE}?", "state": "leads", "leader": "H1", "level": "moderate", "answer": "The US moves planes to the region.",
             "hypotheses": [mind.NULL, {"id": "H1", "text": "The US moves planes to the region."}], "fits": [("H1", x["id"], "for") for x in self.EV], "evidence": self.EV,
             "expects": [{"h": "H1", "see": f"signal:tanker_aircraft:{PLACE}", "way": "up", "by": NOW.isoformat(), "p": .7}]}
        return briefs.build(t, {}) | k

    def test_the_reason_and_the_words_for_a_chance(self):
        b = self.brief()
        self.assertEqual(b["basis"], "Moderate confidence: 3 separate sources of 2 kinds (record, sensor). The sources are sound, but too few agree for more.")
        self.assertEqual(b["expects"][0]["word"], "likely")
        self.assertEqual(gate.problems(b, self.EV, {}), [])

    def test_the_gate_refuses_what_is_not_so(self):
        for change, want in (({"basis": "High confidence, trust us."}, "reason for the confidence"), ({"expects": [{"see": "x", "way": "up", "by": "", "p": .7, "word": "almost certain"}]}, "word for a chance"),
                             ({"judgement": "With high confidence the US is likely to move planes to the region."}, "one sentence")):
            self.assertTrue([x for x in gate.problems(self.brief(**change), self.EV, {}) if want in x], change)

    def test_the_words_are_those_of_the_directive(self):
        self.assertEqual([forecast.scale(p)[0] for p in (.03, .1, .3, .5, .7, .9, .97)], ["almost no chance", "very unlikely", "unlikely", "roughly even", "likely", "very likely", "almost certain"])


class Learning(unittest.TestCase):
    def test_a_correction_needs_twenty_cases_and_only_scales(self):
        self.assertEqual(mind.corrected(.6, None), .6)
        self.assertEqual(mind.corrected(.6, {"true": 0, "of": 19, "said": 11.4}), .6)
        self.assertAlmostEqual(mind.corrected(.6, {"true": 6, "of": 20, "said": 12.0}), .6 * (7 / 22) / .6)
        self.assertLessEqual(mind.corrected(.9, {"true": 20, "of": 20, "said": 2.0}), .95)
        self.assertGreaterEqual(mind.corrected(.1, {"true": 0, "of": 50, "said": 45.0}), .05)

    def test_buckets_count_from_the_chance_before_any_correction(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.jsonl"
            see = f"signal:tanker_aircraft:{PLACE}"
            t = {"id": "a", "at": NOW.isoformat(), "question": "q", "answer": "", "state": "leads", "leader": "H1", "region": PLACE, "expects": [{"h": "H1", "see": see, "way": "up", "days": 1, "p_raw": .6, "p": .3}]}
            f.write_text(json.dumps(t) + "\n" + json.dumps({"at": NOW.isoformat(), "settled": "a", "n": 0, "outcome": True}) + "\n", "utf8")
            self.assertEqual(mind.reflect(f)["buckets"], {see: {"true": 1, "of": 1, "said": .6}})


if __name__ == "__main__":
    unittest.main()
