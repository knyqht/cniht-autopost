"""The sources and automations added on 2 January 2027. Run: python -m unittest tests.test_osint_more"""
import contextlib, io, json, tempfile, unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from intel.osint import __main__ as cli
from intel.osint import accounts, anomaly, contamination, digest, escalation, lead_time, precursors, reliability, runner, shadow, store
from intel.osint.baseline import BaselineEngine
from intel.osint.collectors import ALL
from intel.osint.collectors.base import Context, NoReading
from intel.osint.collectors.imagery import backscatter_change
from intel.osint.collectors.jamming import coarse
from intel.osint.config import HERE, PriorityGeo, Registry
from intel.osint.correlate import DOUBTFUL, CorrelationWindow
from intel.osint.net import FetchError, Fetcher, redact
from intel.osint.signal import FAMILIES, IDENTITIES, Geo
from tests.test_osint import NOW, RULES, proof, sig

NEW = {"firms", "sentinel-1", "rail-yards", "gfw-ships", "gfw-night-lights", "ioda", "eurepoc", "gpsjam", "unhcr", "ofac", "uk-sanctions", "eu-sanctions", "uk-contracts", "eu-contracts", "us-contracts", "gpr",
       "us-exercises", "uk-exercises", "nato-exercises", "eurocontrol-notams", "uk-notams", "india-notams", "japan-notams", "taiwan-notams", "eia-brent", "sovereign-cds", "telegram", "faa-launches"}
FEED = "<rss><channel></channel></rss>"
# a well-formed answer with nothing in it, per kind of source
EMPTY = {"firms_thermal": "latitude,longitude,acq_date,acq_time,confidence,frp,daynight\n", "stac_sar": '{"features":[]}', "gfw_ais": '{"entries":[]}', "gfw_viirs": '{"entries":[]}', "ioda_outage": '{"error":null,"data":[]}',
         "eurepoc": "start_date,initiator_country,receiver_country\n", "gpsjam": "hex,count_good_aircraft,count_bad_aircraft\n", "unhcr_flow": '{"data":[]}', "ofac_sanctions": "", "uk_sanctions": "Report Date: x\nUnique ID,Date Designated\n",
         "eu_sanctions": "Entity_LogicalId;Entity_DesignationDate\n", "ocds_awards": '{"releases":[]}', "ted_awards": '{"notices":[]}', "dod_awards": FEED, "gpr_index": "[]", "exercise_announcement": FEED, "notam_eurocontrol": "", "notam_caa": "",
         "notam_dgca": "", "notam_jcab": "", "notam_caa_tw": "", "notam_launch": "[]", "eia_spot": '{"response":{"data":[]}}', "sovereign_cds": "[]", "telegram_public": "[]"}


class Empty(Fetcher):
    def __init__(self, text): super().__init__("c", "1", now=NOW, dry=True); self.raw = text.encode()
    def fixture(self, url): return self.raw


def reader(src, text, dry=True):
    c = ALL[src["collector"]]()
    c.ctx = Context(NOW, dry, Registry(dry=True), PriorityGeo(), runner.Memory(), Empty(text))
    return lambda: list(getattr(c, c.kinds[src["kind"]])(src))


class Sources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r, cls.reg = runner.run(dry=True), Registry()
        cls.src = {s["id"]: s for s in cls.reg.sources}

    def one(self, source, kind=None, region=None):
        return next(s for s in self.r.signals if s.source == source and kind in (None, s.signal_type) and region in (None, s.geo.region))

    def test_each_new_source_is_registered_has_a_rule_and_says_something(self):
        for i in NEW:
            with self.subTest(i):
                kinds = {s.signal_type for s in self.r.signals if s.source == i}
                self.assertTrue(kinds and kinds <= set(RULES), kinds)
                self.assertTrue(all(s.provenance and s.is_fixture for s in self.r.signals if s.source == i))

    def test_an_answer_with_nothing_in_it_is_no_reading(self):
        """An empty list must never look like a quiet world."""
        for i in sorted(NEW - {"rail-yards"}):
            with self.subTest(i), self.assertRaises(NoReading):
                reader(self.src[i], EMPTY[self.src[i]["kind"]], dry=i == "gpr" or self.src[i]["kind"] not in ("ofac_sanctions",))()

    def test_a_changed_layout_is_told_and_stops_nothing(self):
        for i in sorted(NEW - {"rail-yards"}):
            with self.subTest(i), self.assertRaises(Exception):
                reader(self.src[i], '<html>{"new": "layout"}</html>')()

    def test_no_yard_without_a_clear_picture(self):
        self.assertEqual(reader(self.src["rail-yards"], '{"features":[]}')(), [])

    def test_claims_are_claims(self):
        for s in self.r.signals:
            if s.source in {"ofac", "uk-sanctions", "eu-sanctions", "uk-contracts", "eu-contracts", "us-contracts", "gpr", "us-exercises", "uk-exercises", "nato-exercises", "telegram"}:
                self.assertEqual((s.family, s.is_evidence), ("claim", False), s.source)

    def test_every_doubt_is_known(self):
        flags = {f for s in self.r.signals if s.source in NEW for f in s.flags}
        self.assertEqual(flags - DOUBTFUL, set())

    def test_no_name_or_number_of_anyone_is_given_out(self):
        out = json.dumps([s.to_dict() for s in self.r.signals if s.source in NEW], ensure_ascii=False)
        for word in ("9999993", "9999994", "302000000", "INVENTED 1", "Invented Works", "ساختگی"):
            self.assertNotIn(word, out)
        for k in ("designee", "supplier_name", "sender", "imo", "person", "vessel"):
            self.assertIn(k, IDENTITIES)
            with self.assertRaisesRegex(ValueError, "identities"):
                replace(self.one("ofac"), attributes={"claim_provenance": "x", "kinds": {k: 1}})

    def test_keys_of_the_new_sources_stay_out_of_the_log(self):
        url = redact("https://a.org/x?api_key=AAA&TELEGRAM_SESSION=BBB&api_hash=CCC&token=DDD&api_id=EEE&page=2")
        self.assertFalse([x for x in ("AAA", "BBB", "CCC", "DDD", "EEE") if x in url])
        self.assertIn("page=2", url)

    def test_heat(self):
        s = self.one("firms", region="Middle East")  # five points, two of them one place; a doubtful one and an old one are left out
        self.assertEqual((s.observed_value, s.attributes["points"], s.attributes["at_night"]), (4, 5, 5))

    def test_an_outage_lasts_as_long_as_two_ways_of_measuring_agree(self):
        s = self.one("ioda", region="Iran")
        self.assertEqual((s.observed_value, s.attributes["networks_hit"], s.flags), (4, 3, ()))
        self.assertEqual(self.one("ioda", region="Syria").flags, ("single_provider_outage_possible",))
        self.assertEqual(self.one("ioda", region="Iraq").observed_value, 0)

    def test_sanctions_are_counted_from_the_mark_of_last_week(self):
        self.assertEqual((self.one("ofac", region="Middle East").observed_value, self.one("ofac", region="Eastern Europe").attributes["kinds"]), (2, {"individual": 1, "ship": 1}))
        self.assertEqual(self.one("uk-sanctions", region="Eastern Europe").observed_value, 3)

    def test_the_first_look_at_a_list_without_dates_says_nothing(self):
        m = runner.Memory()
        m.notes.pop("marks-ofac")
        self.assertFalse([s for s in runner.run(["official_records"], dry=True, state=m).signals if s.source == "ofac"])
        self.assertEqual(m.notes["marks-ofac"], {"2027-01-01": 105})

    def test_people_on_the_move_per_day(self):
        self.assertEqual(self.one("unhcr", region="Borders of Sudan").observed_value, 2000)  # 14,000 more in seven days

    def test_cells_of_the_jamming_map(self):
        self.assertEqual(coarse("8400533ffffffff"), coarse("840053bffffffff"))  # two children of one cell
        self.assertEqual(self.one("gpsjam").geo.region, "Eastern Europe")

    def test_radar(self):
        a = [[100.0] * 10 for _ in range(10)]
        self.assertEqual(backscatter_change(a, a), 0)
        self.assertEqual(backscatter_change([[v * 1.3 for v in r] for r in a], a), 0)  # the whole picture brighter: the sensor, not the place
        a2 = [r[:] for r in a]
        a2[0] = [400.0] * 10
        self.assertAlmostEqual(backscatter_change(a2, a), .1)
        self.assertEqual(self.one("sentinel-1").attributes["compared_with"], "RADAR_12-18")  # not the one of another orbit

    def test_a_launch_is_mostly_called_a_hazard(self):
        rows = json.dumps([{"notam_id": "1", "state": "TX", "type": "HAZARDS", "description": "BROWNSVILLE, TX, Monday"}])
        got = {s.geo.region: s for s in reader(self.src["faa-launches"], rows)()}
        self.assertEqual((got["Starbase"].observed_value, got["Starbase"].attributes["called_a_hazard_only"], got["Kodiak"].observed_value), (1, 1, 0))

    def test_keys_are_named_in_the_registry_only(self):
        for p in (HERE / "collectors").glob("*.py"):
            t = p.read_text("utf8")
            self.assertNotRegex(t, r"os\.environ|getenv|requests\.(get|post|request)|\bprint\(", p.name)


def day(i, source, kind, family, value, region="Middle East", at=NOW, **k):
    return sig(family, source=source, signal_type=kind, geo=PriorityGeo().region(region), timestamp=at - timedelta(days=i), observed_value=float(value), **k)


class Judging(unittest.TestCase):
    def test_surges_of_three_new_types_stand_out(self):
        for source, kind, family, usual, now, sign in (("firms", "thermal_cluster", "thermal", 200, 900, "up"), ("unhcr", "refugee_flow", "ground", 2000, 300, "down"), ("gpsjam", "gps_jamming", "air", 4, 40, "up")):
            with self.subTest(kind):
                past = [day(i, source, kind, family, usual + i % 3) for i in range(1, 21)]
                s = BaselineEngine(past, RULES).judge(day(0, source, kind, family, now))
                self.assertEqual(s.direction, sign)
                self.assertGreater(abs(s.z_score), 3)
                self.assertIsNone(BaselineEngine(past[:10], RULES).judge(day(0, source, kind, family, now)).z_score)  # still learning

    def odd(self, family, kind, **k):
        return day(0, k.pop("source", kind), kind, family, 50, baseline_value=1.0, z_score=8.0, direction="up", **k)

    def events(self, *signals): return CorrelationWindow(PriorityGeo(), RULES).events(list(signals))

    def test_an_event_from_new_kinds_alone(self):
        e, = self.events(self.odd("cyber", "internet_outage"), self.odd("ground", "refugee_flow"))
        self.assertEqual((e.escalate, e.grade, set(e.strongest)), (True, "alert", {"cyber", "ground"}))

    def test_heat_and_radar_alone_never_escalate(self):
        """A burning field and wind on water look the same; they are shown beside an event and no more."""
        self.assertEqual(self.events(self.odd("thermal", "thermal_cluster", flags=("fire_or_flare_possible",)), self.odd("imagery", "sar_change", flags=("speckle_or_wind_possible",))), [])

    def test_a_hundred_claims_are_no_evidence(self):
        said = {"claim_provenance": "x"}
        many = [self.odd("claim", k, attributes=said) for k in ("sanction_designation", "gpr_shift", "telegram_mention", "procurement_award", "exercise_announcement")]
        self.assertFalse([e for e in self.events(*many) if e.escalate])
        e, = self.events(self.odd("air", "gps_jamming"), *many)
        self.assertEqual((e.escalate, e.grade), (False, "watch"))

    def test_the_ladder(self):
        far = lambda host: (replace(proof(), url=f"https://{host}/x"),)
        kinds = [("air", "gps_jamming"), ("cyber", "internet_outage"), ("ground", "refugee_flow"), ("notice", "airspace_closure")]
        s = [self.odd(f, k, provenance=far(k.replace("_", "-") + ".org")) for f, k in kinds]
        said = self.odd("claim", "official_claim", attributes={"claim_provenance": "x", "link": "https://a.org"})
        second = replace(self.odd("air", "tanker_aircraft", source="other"), provenance=far("other.org"))
        grade = lambda *x: self.events(*x)[0].grade
        self.assertEqual([grade(*s[:1]), grade(*s[:2]), grade(*s[:3]), grade(*s[:3], said), grade(*s[:2], said)], ["watch", "alert", "alert", "probable", "alert"])
        self.assertEqual([grade(*s, second), grade(*s, replace(second, flags=("source_anomaly",)))], ["confirmed", "alert"])
        with self.assertRaises(ValueError):
            escalation.grade({"claim": said}, [], [])
        self.assertTrue({"thermal", "cyber", "ground"} <= set(FAMILIES))


class Learning(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def go(self, at, *signals, status=None):
        r = runner.Report(at, False, list(signals), status or {"c": {s.source: f"ok: {len(signals)} signals" for s in signals}}, seconds=1.0)
        with mock.patch.object(cli, "run", lambda *a, **k: r), contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(["--save", "--quiet"], self.dir)
        self.assertNotIn("broke", out.getvalue())
        return out.getvalue()

    def test_a_crisis_from_first_reading_to_digest(self):
        """Forty quiet days through the real command, then a surge of two kinds while a third source falls silent."""
        for i in range(40, 0, -1):
            at = NOW - timedelta(days=i)
            self.go(at, *(day(0, a, b, c, n + i % 2, at=at) for a, b, c, n in (("ioda", "internet_outage", "cyber", 1), ("adsb.lol", "tanker_aircraft", "air", 3), ("digitraffic", "vessels_moving", "sea", 60))))
        out = self.go(NOW, day(0, "ioda", "internet_outage", "cyber", 20), day(0, "adsb.lol", "tanker_aircraft", "air", 30), status={"c": {"ioda": "ok: 1 signals", "adsb.lol": "ok: 1 signals", "digitraffic": "no reading: KeyError"}})
        self.assertIn("Middle East: alert", out)
        x = digest.read(self.dir, NOW, 0)[-1]
        self.assertEqual(({u["f"] for u in x["unusual"]}, x["events"][0]["grade"], x["events"][0]["up"], x["quiet"]), ({"air", "cyber"}, "alert", True, ["digitraffic"]))
        self.assertEqual({m[0].split("|")[1] for m in x["moved"]}, {"internet_outage", "tanker_aircraft"})
        gone, = [json.loads(v) for v in (self.dir / "missing_signals.jsonl").read_text("utf8").splitlines()]
        self.assertEqual((gone["source"], gone["why"]), ("digitraffic", "could not be read"))
        self.assertTrue((self.dir / "source_reliability.json").exists() and (self.dir / "lead_times_summary.json").exists())
        again = self.go(NOW + timedelta(hours=1), day(0, "ioda", "internet_outage", "cyber", 20, at=NOW + timedelta(hours=1)))
        self.assertNotIn("alert\n", again)  # the same grade is not news twice

    def test_a_fault_in_the_learning_never_costs_the_readings(self):
        r = runner.Report(NOW, False, [day(0, "ioda", "internet_outage", "cyber", 1)], {"c": {"ioda": "ok: 1 signals"}}, seconds=1.0)
        for broken in ("before", "after"):
            with mock.patch.object(cli, "run", lambda *a, **k: r), mock.patch(f"intel.osint.automations.{broken}", side_effect=KeyError("x")), contextlib.redirect_stdout(io.StringIO()) as out:
                cli.main(["--save", "--quiet"], self.dir)
            self.assertIn("broke", out.getvalue())
        self.assertEqual(len(store.load(self.dir)), 2)

    def test_a_dry_run_teaches_nothing(self):
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--dry-run", "--quiet"], self.dir)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_when_normal_itself_has_moved(self):
        past = [day(i, "ioda", "internet_outage", "cyber", 12 if i < 14 else 1) for i in range(1, 60)]
        new, standing = contamination.update(self.dir, past, RULES, NOW, [])
        self.assertEqual((new[0].signal_type, new[0].direction, new[0].attributes["last_14_days"], new[0].provenance), ("baseline_shift", "unknown", 12, past[0].provenance))
        self.assertEqual(contamination.update(self.dir, past, RULES, NOW, standing)[0], [])  # told once
        self.assertEqual(len((self.dir / "baseline_alerts.jsonl").read_text("utf8").splitlines()), 1)
        self.assertFalse(CorrelationWindow(PriorityGeo(), RULES).events(new))

    def test_two_sources_that_always_agree(self):
        u = lambda i, s: {"s": s, "f": "air", "r": "Middle East", "at": (NOW - timedelta(days=i)).isoformat()}
        both = [{"unusual": [u(i, "a"), u(i, "b")]} for i in range(12)]
        self.assertEqual(anomaly.suspects(both), {"a": "b", "b": "a"})
        self.assertEqual(anomaly.suspects([*both, {"unusual": [u(20, "a")]}]), {"b": "a"})  # a also speaks alone
        self.assertEqual(anomaly.suspects(both[:5]), {})

    def lines(self, bad=0):
        return [{"at": (NOW - timedelta(days=i)).isoformat(), **({"bad": {"firms": "no reading: KeyError"}} if i <= bad else {"ok": ["firms"]})} for i in range(25, 0, -1)]

    def test_trust_falls_with_a_broken_layout(self):
        reg = Registry()
        good, bad = (reliability.measure(self.lines(n), reg)["firms"] for n in (0, 10))
        self.assertEqual((good["why"], bad["breaks"]), ("keep", 10))
        self.assertLess(bad["recommended"], good["recommended"])
        self.assertIsNone(reliability.measure(self.lines()[:5], reg)["firms"]["recommended"])

    def test_how_long_before(self):
        e = {"event": "x", "class": "us_strike", "region": "Middle East", "at": NOW, "precision": "day", "signs": {"air": 48, "sea": 240}}
        u = lambda h, f: {"s": f, "t": f, "f": f, "r": "Middle East", "at": (NOW - timedelta(hours=h)).isoformat()}
        lines = [{"at": (NOW - timedelta(days=20)).isoformat(), "ok": ["a"]}, {"at": (NOW - timedelta(hours=30)).isoformat(), "ok": ["a"], "unusual": [u(30, "air"), {**u(40, "sea"), "d": True}]}]
        later = NOW + timedelta(days=2)
        got = lead_time.update(self.dir, [e], lines, later)
        self.assertEqual([(r["basis"], r["lead_hours"]) for r in got], [("press", {"air": 48, "sea": 240}), ("readings", {"air": 30})])
        self.assertEqual(lead_time.update(self.dir, [e], lines, later), [])  # never written twice
        row = next(x for x in precursors.signature(lead_time.records(self.dir)) if x["basis"] == "press")
        self.assertEqual((row["sequence"], row["median_gap_hours"], row["events"]), (["sea", "air"], {"sea > air": 192}, 1))

    def test_a_slow_source_is_not_called_silent(self):
        past = [day(i, "slow", "x", "air", 1) for i in range(1, 14)]
        self.assertEqual(shadow.missing("Middle East", past, NOW, {}, {"slow": 1440}, PriorityGeo()), [])
        self.assertEqual(shadow.missing("Middle East", past, NOW, {"slow": "ok: 0 signals"}, {"slow": 60}, PriorityGeo())[0]["why"], "was read and gave nothing")


class Accounts(unittest.TestCase):
    def entry(self, h="CENTCOM", **k):
        return {"handle": h, "entity": "x", "kind": "official", "why": "x", "regions": ["Middle East"], "added": "2027-01-02", "review_by": "2027-02-02"} | k

    def test_the_list_in_the_repository_is_sound(self): accounts.load()

    def test_what_is_wrong_is_said(self):
        self.assertEqual(accounts.faults([self.entry()]), [])
        for bad in (self.entry(handle="@x"), self.entry(kind="friend"), self.entry(regions=["Atlantis"]), self.entry(review_by="2028-01-01"), self.entry(why="")):
            self.assertEqual(len(accounts.faults([bad])), 1, bad)
        self.assertIn("listed 2 times", accounts.faults([self.entry(), self.entry("centcom")])[0])

    def test_everyone_gets_a_turn(self):
        many = [self.entry(f"a{i:02}") for i in range(50)]
        seen = {a["handle"] for d in range(5) for a in accounts.rotate(many, date(2027, 1, 3 + d))}
        self.assertEqual(len(seen), 50)
        self.assertEqual(accounts.rotate(many, date(2027, 3, 1)), [])  # nobody looked at them again

    def test_does_it_exist(self):
        f = mock.Mock()
        f.get.side_effect = [mock.Mock(text='<a href="https://twitter.com/CENTCOM">'), FetchError("publish.twitter.com: HTTP 404"), FetchError("publish.twitter.com: HTTP 500")]
        self.assertEqual(list(accounts.resolve([self.entry(h) for h in ("CENTCOM", "b", "c")], f).values()), ["exists", "gone", "not known: publish.twitter.com: HTTP 500"])


if __name__ == "__main__":
    unittest.main()
