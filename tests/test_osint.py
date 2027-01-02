import contextlib, io, json, tempfile, unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import requests

from intel.osint import __main__ as cli
from intel.osint import runner, stats, store
from intel.osint.baseline import BaselineEngine
from intel.osint.collectors import ALL
from intel.osint.collectors.ais import GAP, AisVessels
from intel.osint.collectors.base import Collector, Context, NoReading
from intel.osint.collectors.claims import take_apart
from intel.osint.collectors.defense import strength
from intel.osint.collectors.feeds import items
from intel.osint.collectors.imagery import change_share, tasking_request
from intel.osint.collectors.language import detect
from intel.osint.collectors.prediction import actors, imbalance, velocity, volume
from intel.osint.config import HERE, PriorityGeo, Registry
from intel.osint.correlate import CorrelationWindow
from intel.osint.net import FetchError, Fetcher, Limiter, redact
from intel.osint.signal import Geo, Provenance, Signal, digest

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
T = int(NOW.timestamp())


def proof(raw=b"x", fixture=False):
    return Provenance("https://a.org/x", NOW, "c", "1", digest(raw), len(raw), fixture)


def sig(family="air", **k):
    return Signal(**dict(source="s", signal_type="t", family=family, geo=Geo("Pentagon", 38.87, -77.05), timestamp=NOW, observed_value=1.0, confidence=.5, provenance=(proof(),)) | k)


class Schema(unittest.TestCase):
    def test_no_provenance_no_signal(self):
        with self.assertRaisesRegex(ValueError, "provenance"):
            sig(provenance=())

    def test_the_hash_is_that_of_the_payload(self):
        self.assertEqual(sig().provenance_hash, digest(b"x"))
        two = sig(provenance=(proof(b"a"), proof(b"b")))
        self.assertEqual(two.provenance_hash, sig(provenance=(proof(b"b"), proof(b"a"))).provenance_hash)
        with self.assertRaisesRegex(ValueError, "match"):
            sig(provenance_hash="0" * 64)

    def test_bad_values_are_refused(self):
        for k in ({"confidence": 1.2}, {"observed_value": float("nan")}, {"family": "gossip"}, {"z_score": 3.0}, {"direction": "up"}, {"timestamp": datetime(2027, 1, 1)}):
            with self.subTest(k), self.assertRaises(ValueError):
                sig(**k)

    def test_identities_are_refused_however_deep(self):
        for a in ({"mmsi": 1}, {"list": [{"Wallet": "0x"}]}, {"x": {"callsign": "A"}}):
            with self.subTest(a), self.assertRaisesRegex(ValueError, "identities"):
                sig(attributes=a)

    def test_a_claim_says_whose_it_is_and_is_no_evidence(self):
        with self.assertRaises(ValueError):
            sig("claim")
        self.assertFalse(sig("claim", attributes={"claim_provenance": "The White House"}).is_evidence)
        self.assertTrue(sig().is_evidence)

    def test_there_and_back(self):
        s = sig(baseline_value=1.0, z_score=0.0, direction="flat", flags=("a",), attributes={"k": [1]})
        self.assertEqual(Signal.from_dict(json.loads(json.dumps(s.to_dict()))), s)


class Stats(unittest.TestCase):
    def test_one_wild_reading_does_not_move_normal(self):
        calm = [10, 11, 9, 10, 12, 10, 9, 11] * 2
        self.assertGreater(stats.z(30, calm + [500], 1, 14)["z_score"], 10)  # mean and standard deviation would call 30 normal
        self.assertEqual(stats.z(10, calm + [500], 1, 14)["direction"], "flat")

    def test_too_short_a_history_says_nothing(self): self.assertEqual(stats.z(9, [1] * 5, 1, 14), {})
    def test_a_flat_history_uses_the_floor(self): self.assertEqual(stats.z(6, [5] * 20, 1, 14)["z_score"], 1.0)


def reply(code=200, raw=b"{}", **h): return NS(status_code=code, content=raw, headers=h)


class Net(unittest.TestCase):
    def fetcher(self, *answers, **k):
        self.sent, self.slept, todo = [], [], list(answers)

        def send(method, url, **kw):
            self.sent.append((url, kw))
            a = todo.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        return Fetcher("c", "1", Limiter(0), now=NOW, send=send, sleep=self.slept.append, **k)

    def test_a_passing_fault_is_tried_again_and_every_try_is_logged(self):
        f = self.fetcher(reply(503), requests.ConnectionError("x"), reply(raw=b"[1]"))
        r = f.get("https://a.org/x")
        self.assertEqual((r.json(), r.provenance.payload_sha256, [x["attempt"] for x in f.log]), ([1], digest(b"[1]"), [1, 2, 3]))

    def test_it_waits_as_long_as_the_site_asks(self):
        f = self.fetcher(reply(429, **{"Retry-After": "7"}), reply())
        f.get("https://a.org/x")
        self.assertEqual(self.slept, [7])

    def test_it_does_not_wait_for_an_hour(self):
        with self.assertRaises(FetchError):
            self.fetcher(reply(429, **{"Retry-After": "3600"}), reply()).get("https://a.org/x")
        self.assertEqual((len(self.sent), self.slept), (1, []))

    def test_a_refusal_is_final(self):
        with self.assertRaisesRegex(FetchError, "403"):
            self.fetcher(reply(403), reply()).get("https://a.org/x")
        self.assertEqual(len(self.sent), 1)

    def test_it_gives_up_after_three(self):
        with self.assertRaises(FetchError):
            self.fetcher(*[reply(500)] * 5).get("https://a.org/x")
        self.assertEqual(len(self.sent), 3)

    def test_a_key_is_never_logged_shown_or_sent_elsewhere(self):
        f = self.fetcher(*[requests.ConnectionError("https://a.org/?api_key_private=SESAME")] * 3)
        with self.assertRaises(FetchError) as e:
            f.ask("POST", "https://a.org/x", {"api_key_private": "SESAME", "venue_id": "v"})
        self.assertNotIn("SESAME", json.dumps(f.log) + str(e.exception))
        self.assertIsNone(e.exception.__cause__)
        self.assertFalse(self.sent[0][1]["allow_redirects"])
        self.assertNotIn("SESAME", redact("https://u:SESAME@a.org/x?token=SESAME"))

    def test_calls_to_one_host_are_spaced_and_others_are_not(self):
        slept = []
        lim = Limiter(1, clock=lambda: 0, sleep=slept.append)
        for h in ("a", "a", "b", "a"):
            lim.wait(h)
        self.assertEqual(slept, [1, 2])

    def test_a_dry_run_never_calls_out(self):
        f = self.fetcher(dry=True)
        self.assertTrue(f.get("https://api.adsb.lol/v2/mil").provenance.fixture)
        with self.assertRaises(FetchError):
            f.get("https://unknown.example/")
        self.assertEqual(self.sent, [])


class Settings(unittest.TestCase):
    def test_the_pentagon_counts_most(self):
        g = PriorityGeo()
        w = {p.id: g.weight(p.geo) for p in g.places.values()}
        self.assertEqual(max(w, key=w.get), "pentagon")
        self.assertGreater(min(w[k] for k in ("pentagon", "cia", "dia", "nsa", "white-house")), max(w["mi6"], w["mossad"], *(v for k, v in g.region_weight.items() if k != "Washington DC")))
        self.assertEqual(g.weight(Geo("somewhere", 38.872, -77.055)), w["pentagon"])
        self.assertEqual(g.weight(Geo("nowhere", 0.0, 0.0)), 1.0)

    def test_off_and_missing_keys(self):
        r = Registry(env={})
        s = next(s for s in r.sources if s["id"] == "besttime-pentagon")
        self.assertEqual(r.state(s), "off")
        self.assertEqual(r.state(s | {"enabled": True}), "no key: BESTTIME_KEY")
        self.assertEqual(Registry(env={"BESTTIME_KEY": "x"}).state(s | {"enabled": True}), "on")

    def test_a_source_whose_terms_were_not_read_is_off(self):
        self.assertEqual([s["id"] for s in Registry().sources if s["enabled"] and "NOT READ" in s["terms"]], [])

    def broken(self, **change):
        r = Registry()
        r.sources = [s | change if s["id"] == "besttime-pentagon" else s for s in r.sources]
        return "; ".join(r.faults())

    def test_what_must_not_be_switched_on_says_why(self):
        self.assertEqual(self.broken(), "")
        self.assertRegex(self.broken(enabled=True), "terms were not read.*placeholders")
        self.assertRegex(self.broken(enabled=True, terms="paid plan, read"), "placeholders")
        self.assertIn("without the credit", self.broken(enabled=True, terms="paid plan, read", venues=[{"id": "ven_51"}]))
        self.assertEqual(self.broken(enabled=True, terms="paid plan, read", attribution="BestTime", venues=[{"id": "ven_51"}]), "")
        self.assertRegex(self.broken(id="opensky", collector="x"), "2 sources share the id opensky; opensky: unknown collector")

    def test_the_list_explains_a_broken_file(self):
        for e in (ValueError("x: reliability or terms missing"), KeyError("baselines")):
            with mock.patch.object(cli, "Registry", side_effect=e), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(["--list"]), 1)
            self.assertIn("The settings are broken", out.getvalue())

    def test_prediction_markets_are_off(self):  # an earlier decision of the owner; switching them on is theirs
        self.assertFalse(any(s["enabled"] for s in Registry().of("prediction_markets")))

    def test_every_source_has_a_reader(self):
        for s in Registry().sources:
            self.assertTrue(callable(getattr(ALL[s["collector"]], ALL[s["collector"]].kinds[s["kind"]])), s["id"])

    def test_a_new_source_needs_no_code(self):
        new = '\n[[sources]]\nid = "car-park"\ncollector = "proximity_activity"\nkind = "json_number"\nenabled = true\nurl = "https://api.adsb.lol/v2/mil"\npath = "ac.0.lat"\nsignal_type = "parking_occupancy"\nplace = "pentagon"\ntimezone = "America/New_York"\nterms = "test"\nattribution = "test"\nreliability = 0.5\n'
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.toml"
            p.write_text((HERE / "source_registry.toml").read_text("utf8") + new, "utf8")
            r = runner.run(["proximity_activity"], dry=True, registry=Registry(p, dry=True))
        self.assertEqual([s.observed_value for s in r.signals if s.signal_type == "parking_occupancy"], [26.0])


class DryRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = runner.run(dry=True)

    def one(self, source, kind, region=None):
        return next(s for s in self.r.signals if (s.source, s.signal_type) == (source, kind) and region in (None, s.geo.region))

    def test_every_source_is_read(self):
        bad = {k: v for st in self.r.status.values() for k, v in st.items() if not v.startswith("ok") or v == "ok: 0 signals"}
        self.assertEqual((bad, set(self.r.status)), ({}, set(ALL)))

    def test_every_signal_is_marked_and_logged(self):
        logged = {x["sha256"] for x in self.r.log}
        for s in self.r.signals:
            self.assertTrue(s.is_fixture)
            self.assertLessEqual({p.payload_sha256 for p in s.provenance}, logged)

    def test_no_identity_leaves_a_collector(self):
        out = json.dumps([s.to_dict() for s in self.r.signals])
        for x in ("TEST01", "ae0000", "0xwhale", "43c100"):
            self.assertNotIn(x, out)

    def test_three_countries_converge(self):
        s = self.one("adsb.lol", "operator_convergence", "Middle East")
        self.assertEqual((s.observed_value, s.attributes["operators"]), (4, {"United States": 7, "United Kingdom": 2, "France": 1, "Israel": 1}))
        self.assertEqual(s.flags, ())
        self.assertEqual(self.one("adsb.lol", "military_aircraft", "Middle East").observed_value, 11)  # without the tower and the old position
        self.assertEqual(self.one("adsb.lol", "tanker_aircraft", "Middle East").observed_value, 9)
        self.assertEqual(self.one("opensky", "operator_convergence", "Middle East").observed_value, 3)  # the civil and the stale one are left out

    def test_an_empty_sky_is_trusted_less(self):
        s = self.one("adsb.lol", "military_aircraft", "Northern South America")
        self.assertIn("zero_may_be_no_coverage", s.flags)
        self.assertLess(s.confidence, .5)

    def test_crowds(self):
        a, b = self.one("pentagon-tracker", "venue_busyness"), self.one("besttime-pentagon", "venue_busyness")
        self.assertEqual((a.observed_value, a.attributes["reporting"], a.attributes["local_hour"]), (84.5, 4, 7))  # a dash and a 0 are no reading
        self.assertEqual((b.observed_value, b.baseline_value, b.direction, b.attributes["of"]), (85, 40, "up", 4))  # the fifth is outside the radius

    def test_a_market_jump(self):
        s = self.one("polymarket", "price_velocity")
        self.assertEqual((s.direction, s.geo.region, s.attributes["event_class"], s.attributes["role"]), ("up", "Middle East", "strike", "prior_shift"))
        self.assertGreater(s.z_score, 3)
        self.assertIn("single_actor", s.flags)
        self.assertEqual(s.confidence, .3)
        k = self.one("kalshi", "price_velocity")
        self.assertEqual((k.direction, k.flags), ("flat", ("actor_unknown",)))

    def test_arms_makers(self):
        s = self.one("defense-basket", "relative_strength")
        self.assertEqual((s.flags, set(s.attributes["leaders"][:2])), (("narrow",), {"LMT", "NOC"}))
        self.assertEqual(self.one("defense-options", "call_share").observed_value, .9)  # without the contract last traded days ago
        self.assertIn("inverted", self.one("cboe-vix", "volatility_term").flags)

    def test_pictures(self):
        self.assertAlmostEqual(self.one("earth-search", "change_share").observed_value, 13 * 16 / 1024, 2)

    def test_claims_are_taken_apart(self):
        s = [s for s in self.r.signals if s.source == "white-house"]
        self.assertEqual(len(s), 1)  # not the training, the old one or the visit
        a = s[0].attributes
        c, = [s for s in self.r.signals if s.source == "cia-releases"]  # not the appointment or the old one
        self.assertEqual((c.attributes["entity"], c.geo.region, c.attributes["link"], c.is_evidence), ("CIA", "Middle East", "https://www.cia.gov/stories/story/invented-one/", False))
        self.assertEqual((a["claim_provenance"], a["stated_objective"], a["evidentiary_basis"], s[0].geo.region), ("The White House", "degrade the ability to attack shipping", "intelligence cited", "Middle East"))

    def test_notices(self):
        self.assertEqual(self.one("faa-closures", "security_closures", "Washington DC").observed_value, 1)
        self.assertEqual(self.one("nga-warnings", "hazard_warnings", "Western Pacific and Indian Ocean").observed_value, 1)
        s = self.one("local-example", "local_reports")
        self.assertEqual((s.observed_value, s.attributes["languages"], s.flags), (1, {"fa": 1, "en": 1}, ("machine_translated",)))

    def test_it_is_never_stored(self):
        with tempfile.TemporaryDirectory() as t:
            for r in (self.r, replace(self.r, dry=False)):
                with self.assertRaises(ValueError):
                    store.save(r, Path(t))
            self.assertEqual(list(Path(t).iterdir()), [])


class Ships(unittest.TestCase):
    def setUp(self):
        self.state, self.geo = runner.Memory(), PriorityGeo()
        self.state.d, self.state.notes = {}, {}

    def look(self, hours, *rows):
        """rows: (ship, hours before this look, lat, lon, speed, status)"""
        now = NOW + timedelta(hours=hours)
        c = AisVessels()
        c.ctx = Context(now, True, None, self.geo, self.state, None)
        rows = [(m, int((now - timedelta(hours=ago)).timestamp() * 1000), la, lo, v, nav, True) for m, ago, la, lo, v, nav in rows]
        return {s.signal_type: s for s in c.judge({"id": "x", "regions": ["Gulf of Finland"], "reliability": 1.0}, rows, [proof()])}

    OTHERS = [(f"o{i}", 0, 59.9, 24 + i * .1, 10, 0) for i in range(10)]

    def test_the_first_look_says_nothing_about_gaps(self):
        self.assertEqual(set(self.look(0, *self.OTHERS)), {"vessels_moving"})

    def test_a_moving_ship_that_vanishes_is_a_gap(self):
        around = [(f"r{i}", 0, 60 + a, 26 + b, 10, 0) for i, (a, b) in enumerate(((.1, .1), (.1, -.1), (-.1, .1), (-.1, -.1)))] + self.OTHERS
        self.look(0, *around, ("a", 0, 60, 26, 9, 0), ("edge", 0, 60.05, 26.3, 9, 0), ("still", 0, 60, 26, 0, 0))
        s = self.look(GAP / 3.6e6 + 1, *around)["dark_gaps"]
        self.assertEqual((s.observed_value, s.attributes["lost_at_edge_of_reception"]), (1, 1))  # at the edge a ship has just sailed out of range

    def test_a_quiet_receiver_is_not_many_gaps(self):
        self.look(0, *self.OTHERS)
        out = self.look(7, *self.OTHERS[:3])
        self.assertNotIn("dark_gaps", out)
        self.assertEqual(out["feed_coverage"].flags, ("coverage_drop",))

    def test_loitering_is_staying_without_an_anchor(self):
        for h in (0, 5, 10):
            out = self.look(h, *self.OTHERS[:2], ("slow", 0, 60 + h * .001, 27, .5, 0), ("anchored", 0, 60, 28, 0, 1), ("passing", 0, 59.9, 24 + h * .2, 9, 0))
        self.assertEqual(out["loitering"].observed_value, 3)  # the slow one, and the two that the test leaves in one spot

    def test_ships_are_forgotten_after_three_days(self):
        self.look(0, *self.OTHERS)
        self.look(73, ("new", 0, 60, 26, 9, 0))
        self.assertEqual(set(self.state.read("ais-x")), {"new"})


class ChangedLayout(unittest.TestCase):
    def read(self, name, source, raw):
        c = ALL[name]()
        c.ctx = NS(now=NOW, geo=PriorityGeo(), registry=Registry(), fetch=NS(get=lambda u, *a, **k: NS(raw=raw, text=raw.decode(), json=lambda: json.loads(raw), provenance=proof(raw))))
        return getattr(c, c.kinds[source["kind"]])(source)

    def test_dates_that_cannot_be_read_are_no_silence(self):
        s = Registry().of("narrative_claims")[0]
        with self.assertRaisesRegex(NoReading, "no date"):
            self.read("narrative_claims", s, b"<item><title>Strike on x</title><pubDate>yesterday</pubDate></item>")

    def test_positions_without_an_age_are_not_taken_for_fresh(self):
        with self.assertRaisesRegex(NoReading, "empty feed"):
            self.read("adsb_military", Registry().of("adsb_military")[0], b'{"ac":[{"hex":"ae0001","t":"C17","lat":26,"lon":50}]}')


class Operators(unittest.TestCase):
    def collector(self, **reg):
        c = ALL["adsb_military"]()
        c.ctx = NS(now=NOW, geo=PriorityGeo(), registry=NS(collectors={"adsb_military": Registry().collectors["adsb_military"]} | reg))
        return c

    def test_a_military_feed_names_every_state_and_a_civil_one_only_known_blocks(self):
        c = self.collector()
        for code, state in {"780abc": "China", "150001": "Russia", "730001": "Iran", "840001": "Japan", "899001": "Taiwan", "508001": "Ukraine", "896001": "United Arab Emirates", "4a8001": "Sweden"}.items():
            self.assertEqual((c.operator(code, True), c.operator(code, False)), (state, None))
        self.assertEqual([c.operator(x, False) for x in ("738a01", "710260", "c20001", "800210", "7cf801")], ["Israel", "Saudi Arabia", "Canada", "India", "Australia"])

    def test_an_address_that_is_none_names_no_state(self):
        self.assertEqual([self.collector().operator(x, True) for x in ("~ae0001", None, "zz", "f00001")], [None] * 4)

    def test_an_unknown_one_makes_the_count_a_minimum(self):
        out = self.collector().count({"id": "x", "reliability": 1}, [("China", "K35R", 24.0, 120.0), (None, "C17", 24.0, 120.0)], [proof()], True)
        self.assertEqual([(s.observed_value, s.flags) for s in out if s.signal_type == "operator_convergence" and s.geo.region == "Taiwan and East Asia"], [(1, ("at_least",))])

    def test_missing_blocks_are_named(self):
        with self.assertRaisesRegex(NoReading, "military_blocks is missing"):
            self.collector(adsb_military={}).operator("ae0001", True)

    def test_both_lists_name_a_state_the_same_way(self):
        from intel.osint.collectors.adsb import NATIONS
        self.assertEqual(set(Registry().collectors["adsb_military"]["military_blocks"]) - set(NATIONS), set())


class Parts(unittest.TestCase):
    def test_velocity(self):
        calm = [(T - i * 1800, .5) for i in range(336)]
        self.assertEqual(velocity(calm, T)["z_score"], 0)
        self.assertEqual(velocity([(T, .9), *calm[1:]], T)["direction"], "up")
        self.assertIsNone(velocity([(T - 20 * 3600, .5)], T))  # an old price is no reading
        self.assertNotIn("z_score", velocity(calm[:30], T))

    def test_volume_and_book(self):
        self.assertGreater(volume([100] * 48 + [900])["z_score"], 3)
        self.assertIsNone(volume([]))
        self.assertEqual(imbalance([(.4, 30), (.1, 999)], [(.42, 10)]), .5)
        self.assertIsNone(imbalance([], [(.4, 1)]))

    def test_one_trader_and_round_trips(self):
        self.assertEqual(actors([("a", "BUY", 50), ("a", "SELL", 50)]), {"top_actor_share": 1.0, "round_trip_share": 1.0, "traders": 1})
        self.assertEqual(actors([("a", "BUY", 50), ("b", "SELL", 50)])["round_trip_share"], 0)

    def test_strength_needs_the_benchmark(self):
        self.assertEqual(strength({"A": {str(i): 1.0 for i in range(9)}}, ["A"], "SPY"), [])

    def test_a_brighter_day_is_no_change(self):
        a = [[(r * 7 + c * 13) % 50 + 50 for c in range(32)] for r in range(32)]
        self.assertEqual(change_share(a, [[x * 1.3 + 20 for x in r] for r in a]), 0)

    def test_a_picture_is_only_requested_on_two_kinds_of_evidence(self):
        strong = dict(baseline_value=0.0, z_score=6.0, direction="up")
        air, sea, claim = sig(**strong), sig("sea", **strong), sig("claim", attributes={"claim_provenance": "x"}, **strong)
        self.assertIsNone(tasking_request([air, air, claim]))
        self.assertEqual(tasking_request([air, sea])["status"], "needs_a_person")
        self.assertIsNone(tasking_request([replace(s, provenance=(proof(fixture=True),)) for s in (air, sea)]))

    def test_nothing_is_made_up_for_a_bare_statement(self):
        self.assertEqual(take_apart("Statement on the ceasefire", "We welcome it."), {"action": "ceasefire", "stated_objective": None, "evidentiary_basis": "none given"})

    def test_languages(self):
        for text, code in (("The troops moved to the border", "en"), ("Войска на границе", "ru"), ("Війська біля кордону її", "uk"), ("انفجار در نزدیکی شهر", "fa"), ("القوات على الحدود", "ar"), ("כוחות בגבול", "he"), ("軍隊が国境に", "ja"), ("军队在边境", "zh"), ("12:30", "und")):
            self.assertEqual(detect(text), code, text)

    def test_a_broken_feed_gives_nothing(self):
        self.assertEqual(items(b"<html>blocked</html>"), [])
        self.assertIsNone(items(b"<item><title>x</title><pubDate>soon</pubDate></item>")[0]["at"])


class Running(unittest.TestCase):
    def test_untranslated_text_is_not_quiet(self):
        reg = Registry(dry=True)
        reg.secret = lambda name: ""
        r = runner.run(["local_media_notams"], dry=True, registry=reg)
        s = next(s for s in r.signals if s.source == "local-example")
        self.assertEqual((s.attributes["unread"], s.observed_value), (1, 0))
        self.assertLess(s.confidence, .3)

    def test_one_fault_never_stops_the_rest(self):
        class Broken(Collector):
            name, version, family = "adsb_military", "1", "air"
            def run(self, ctx): raise RuntimeError("secret text")
        class Half(ALL["proximity_activity"]):
            def tracker(self, src): raise KeyError("x")
        r = runner.run(["adsb_military", "proximity_activity", "ais_vessels"], dry=True, collectors=ALL | {"adsb_military": Broken, "proximity_activity": Half})
        self.assertEqual(r.status["adsb_military"], {"*": "no reading: RuntimeError"})
        self.assertEqual(r.status["proximity_activity"]["pentagon-tracker"], "no reading: KeyError")
        self.assertEqual({s.source for s in r.signals}, {"besttime-pentagon", "digitraffic", "digitraffic-ports", "gfw-ships", "gfw-night-lights"})

    def test_too_few_places_is_no_reading(self):
        c = ALL["proximity_activity"]()
        page = "<p>1</p><p>/</p><p>9</p><p>reporting</p><p>Eleven venues, by distance</p><p>A</p><p>0.5 MI</p><p>90%</p><p>B</p><p>0.6 MI</p><p>0%</p>"
        c.ctx = NS(now=NOW, geo=PriorityGeo(), fetch=NS(get=lambda u: NS(text=page, provenance=proof())))
        with self.assertRaises(NoReading):
            c.tracker(Registry().of("proximity_activity")[0])

    def test_each_has_its_own_timetable(self):
        st, reg = runner.Memory(), Registry()
        self.assertEqual(set(runner.due(reg, st, NOW)), set(ALL))
        st.notes["runs"] = {n: (NOW - timedelta(minutes=40)).isoformat() for n in ALL}
        self.assertEqual(set(runner.due(reg, st, NOW)), {"adsb_military", "proximity_activity"})

    def test_live_signals_are_kept_with_their_log(self):
        with tempfile.TemporaryDirectory() as t:
            full = sig("claim", geo=Geo("Worldwide"), timestamp=NOW - timedelta(hours=3), provenance=(proof(b"a"), proof(b"b")), flags=("f",), attributes={"claim_provenance": "x"}, baseline_value=1.0, z_score=0.0, direction="flat")
            store.save(runner.Report(NOW, False, [sig(), full], {"c": {"s": "no reading: x", "t": "off"}}, [{"url": "u", "status": 500}, {"url": "v", "sha256": "0"}]), Path(t))
            self.assertEqual(store.load(Path(t)), [sig(), full])
            d = json.loads((Path(t) / "2027-01.jsonl").read_text("utf8"))
        self.assertEqual((len(d["proofs"]), d["failed"], d["status"]), (3, [{"url": "u", "status": 500}], {"s": "no reading: x"}))

    def test_public_memory_is_only_kept_when_the_run_is_saved(self):
        with tempfile.TemporaryDirectory() as t:
            where = Path(t) / "state.json"
            st = store.State(Path(t) / "private", where)
            runner.run(["local_media_notams"], dry=True, state=st)
            self.assertFalse(where.exists())
            st.commit()
            self.assertEqual(set(store.State(Path(t), where).recall("runs")), {"local_media_notams"})

    def test_one_that_read_nothing_is_tried_again(self):
        class Broken(Collector):
            name, version, family = "adsb_military", "1", "air"
            def run(self, ctx): raise RuntimeError
        st = runner.Memory()
        runner.run(["adsb_military"], dry=True, state=st, collectors={"adsb_military": Broken})
        self.assertEqual(st.recall("runs"), {})

    def test_what_is_public_names_no_ship(self):
        st = runner.Memory()
        runner.run(["ais_vessels"], dry=True, state=st)
        self.assertEqual(set(st.recall("ais-digitraffic")), {"at", "fresh"})


RULES = Registry().baselines


def tankers(at, n, **k):
    return sig(source="adsb.lol", signal_type="tanker_aircraft", geo=Geo("Middle East", 26.0, 48.0), timestamp=at, observed_value=float(n), **k)


class Baselines(unittest.TestCase):
    def days(self, n, value=lambda i: 3 + i % 2, hour=0): return [tankers(NOW - timedelta(days=i, hours=-hour), value(i)) for i in range(1, n + 1)]
    def judge(self, past, now): return BaselineEngine(past, RULES).judge(now)

    def test_a_surge_stands_out(self):
        s = self.judge(self.days(20), tankers(NOW, 19))
        self.assertEqual((s.direction, s.baseline_value), ("up", 3.5))
        self.assertGreater(s.z_score, 3)
        self.assertLess(abs(self.judge(self.days(20), tankers(NOW, 4)).z_score), 1)

    def test_earlier_surges_do_not_hide_the_next(self):
        self.assertGreater(self.judge(self.days(20, lambda i: 60 if i in (3, 8) else 3 + i % 2), tankers(NOW, 19)).z_score, 3)

    def test_thirteen_days_are_not_enough(self):
        self.assertIsNone(self.judge(self.days(13), tankers(NOW, 19)).z_score)
        self.assertIsNotNone(self.judge(self.days(14), tankers(NOW, 19)).z_score)

    def test_many_readings_on_one_day_are_one_day(self):
        self.assertIsNone(self.judge([tankers(NOW - timedelta(days=1, minutes=i), 3) for i in range(60)], tankers(NOW, 19)).z_score)

    def test_only_a_similar_hour_counts_also_around_midnight(self):
        self.assertIsNone(self.judge(self.days(20, hour=8), tankers(NOW, 19)).z_score)
        late = NOW.replace(hour=23, minute=30)
        self.assertIsNotNone(self.judge([tankers(late - timedelta(days=i) + timedelta(hours=1), 3) for i in range(2, 22)], tankers(late, 19)).z_score)

    def test_places_and_sources_are_kept_apart(self):
        other = [replace(s, geo=Geo("South Asia")) for s in self.days(20)] + [replace(s, source="opensky") for s in self.days(20)]
        self.assertIsNone(self.judge(other, tankers(NOW, 19)).z_score)

    def test_its_own_normal_is_kept_and_unlisted_types_have_none(self):
        own = tankers(NOW, 19, baseline_value=1.0, z_score=2.0, direction="up")
        self.assertEqual(self.judge(self.days(20), own), own)
        age = [replace(s, signal_type="clear_scene_age") for s in (*self.days(20), tankers(NOW, 19))]
        self.assertIsNone(self.judge(age[:-1], age[-1]).z_score)

    def test_test_data_is_no_history(self):
        with self.assertRaises(ValueError):
            BaselineEngine([tankers(NOW, 1, provenance=(proof(fixture=True),))], RULES)


class Linking(unittest.TestCase):
    def odd(self, family, kind, region="Middle East", hours=0, z=6.0, **k):
        geo = PriorityGeo()
        at = geo.region(region) if region in geo.regions else next((p.geo for p in geo.places.values() if p.name == region), Geo(region))
        return sig(family, signal_type=kind, geo=at, timestamp=NOW + timedelta(hours=hours), baseline_value=0.0, z_score=z, direction="up" if z > 0 else "down", **k)

    def events(self, *s, **k): return CorrelationWindow(PriorityGeo(), RULES, **k).events(s)

    def test_one_kind_of_evidence_never_escalates(self):
        e = self.events(*[self.odd("air", k, "Washington DC", z=50.0, confidence=1.0) for k in ("tanker_aircraft", "military_aircraft", "operator_convergence")])
        self.assertEqual([(x.escalate, set(x.strongest)) for x in e], [(False, {"air"})])

    def test_two_kinds_do(self):
        e, = self.events(self.odd("air", "tanker_aircraft"), self.odd("notice", "local_reports", hours=3))
        self.assertTrue(e.escalate)
        self.assertEqual(e.score, 2 * 6 * .5 * 1.5)

    def test_two_markets_are_one_kind(self):
        self.assertFalse(self.events(self.odd("market", "price_velocity"), self.odd("market", "relative_strength"))[0].escalate)

    def test_claims_are_shown_but_never_counted(self):
        said = self.odd("claim", "official_claim", attributes={"claim_provenance": "The White House"})
        e, = self.events(self.odd("air", "tanker_aircraft"), said)
        self.assertEqual((e.escalate, e.claims), (False, (said,)))
        self.assertEqual(self.events(said), [])

    def test_either_side_of_a_boundary_still_meets_but_far_apart_does_not(self):
        a = self.odd("air", "tanker_aircraft", hours=-1)
        self.assertTrue(self.events(a, self.odd("notice", "local_reports", hours=1))[0].escalate)
        self.assertFalse(any(e.escalate for e in self.events(a, self.odd("notice", "local_reports", hours=14))))

    def test_places_meet_in_their_region_and_regions_do_not(self):
        self.assertTrue(self.events(self.odd("proximity", "venue_busyness", "Pentagon"), self.odd("notice", "security_closures", "Washington DC"))[0].escalate)
        self.assertTrue(self.events(self.odd("air", "tanker_aircraft"), self.odd("sea", "loitering", "Persian Gulf and Hormuz"))[0].escalate)
        self.assertEqual(PriorityGeo().home(Geo("Port of Helsinki", 60.155, 24.955)), "Northern Europe")
        self.assertEqual([e.escalate for e in self.events(self.odd("air", "tanker_aircraft"), self.odd("sea", "loitering", "Gulf of Finland"))], [False, False])
        self.assertFalse(any(e.escalate for e in self.events(self.odd("air", "tanker_aircraft"), self.odd("market", "relative_strength", "US markets"))))

    def test_the_pentagon_ranks_first(self):
        pair = lambda r, p: (self.odd("proximity", "venue_busyness", p), self.odd("notice", "security_closures", r))
        self.assertEqual([e.region for e in self.events(*pair("Middle East", "Mossad headquarters"), *pair("Washington DC", "Pentagon"))], ["Washington DC", "Middle East"])

    def test_doubtful_weak_or_harmless_readings_do_not_count(self):
        for s in (self.odd("air", "tanker_aircraft", flags=("zero_may_be_no_coverage",)), self.odd("market", "price_velocity", flags=("single_actor",)), self.odd("air", "tanker_aircraft", z=2.9),
                  self.odd("air", "tanker_aircraft", z=-6.0), self.odd("imagery", "clear_scene_age")):
            self.assertEqual(self.events(s), [], s.signal_type)
        self.assertEqual(len(self.events(self.odd("market", "price_velocity", z=-6.0))), 1)  # here a fall matters

    def test_a_known_doubt_is_shown_but_never_escalates(self):
        air = self.odd("air", "tanker_aircraft")
        for family, kind, flag in (("sea", "dark_gaps", "gap_is_not_proof_of_switching_off"), ("imagery", "change_share", "season_shadow_or_haze_possible"),
                                   ("notice", "local_reports", "machine_translated"), ("market", "price_velocity", "actor_unknown")):
            s = self.odd(family, kind, flags=(flag,))
            self.assertEqual(self.events(s), [], kind)
            e, = self.events(air, s, s)
            self.assertEqual((e.escalate, set(e.strongest), e.doubted, e.score), (False, {"air"}, (s,), self.events(air)[0].score))

    def test_a_count_that_can_only_be_too_low_still_counts(self):
        self.assertTrue(self.events(self.odd("air", "operator_convergence", flags=("at_least",)), self.odd("notice", "security_closures"))[0].escalate)

    def test_one_statement_read_twice_is_one_claim(self):
        said = self.odd("claim", "official_claim", attributes={"claim_provenance": "CIA", "link": "https://a.org/1"})
        e, = self.events(self.odd("air", "tanker_aircraft"), said, replace(said, confidence=.4))
        self.assertEqual(len(e.claims), 1)

    def test_test_data_makes_no_real_event(self):
        s = self.odd("air", "tanker_aircraft", provenance=(proof(fixture=True),))
        with self.assertRaises(ValueError):
            self.events(s)
        self.assertEqual(len(self.events(s, dry=True)), 1)

    def test_every_rule_is_for_a_known_type(self):
        made = {s.signal_type for s in runner.run(dry=True).signals} | {"parking_occupancy"}
        self.assertEqual(set(RULES) - made, set())


class Commands(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def call(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.code = cli.main(list(argv), self.dir)
        return out.getvalue()

    def keep(self, at, *signals, status=None, seconds=1.0):
        r = runner.Report(at, False, list(signals), status or {"c": {s.source: "ok: 1 signals" for s in signals}}, seconds=seconds)
        store.save(r, self.dir)
        return store.beat(r, self.dir)

    def test_replay_judges_and_links_what_is_stored(self):
        self.assertIn("nothing is stored", self.call("--replay"))
        closures = lambda at, n: sig("notice", source="faa", signal_type="security_closures", geo=PriorityGeo().region("Middle East"), timestamp=at, observed_value=float(n))
        for i in range(20, 0, -1):
            at = NOW - timedelta(days=i)
            self.keep(at, tankers(at, 2 + i % 2), closures(at, 3))
        self.keep(NOW, tankers(NOW, 30), closures(NOW, 20))
        with mock.patch("requests.request", side_effect=AssertionError("network")):
            out = self.call("--replay")
        self.assertRegex(out, r"EVENT  Middle East.*2 independent kinds")
        self.assertIn("2 with a known normal", self.call("--replay", "0"))
        self.assertEqual({p.name for p in self.dir.iterdir()}, {"2026-12.jsonl", "2027-01.jsonl", "heartbeat.json"})

    def test_replay_saves_nothing(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.call("--replay", "--save")

    def test_history_is_read_by_date(self):
        now = datetime(2027, 3, 1, 1, tzinfo=timezone.utc)
        for d in (90, 61, 59, 30, 1):
            self.keep(now - timedelta(days=d), tankers(now - timedelta(days=d), d))
        self.assertEqual([s.observed_value for s in store.load(self.dir, now - timedelta(days=61))], [61, 59, 30, 1])  # four months of files, and only these days
        self.assertEqual(len(store.load(self.dir)), 5)

    def test_unmatched_titles_are_shown(self):
        out = self.call("--dry-run", "--unmatched", "--quiet")
        self.assertRegex(out, r"\[prediction_markets\] \d+ titles fit no word list")
        self.assertNotIn("fit no word list", self.call("--dry-run", "--quiet"))

    def test_the_heartbeat_tells_what_is_new(self):
        a = tankers(NOW, 1)
        self.assertEqual(self.keep(NOW, a), ["adsb.lol: tanker_aircraft"])
        self.assertEqual(self.keep(NOW, a), [])
        self.assertEqual(self.keep(NOW, a, replace(a, signal_type="other")), ["adsb.lol: other"])

    def test_health(self):
        look = lambda **k: set(store.health(NOW + timedelta(**k), {"adsb.lol"}, self.dir))
        self.assertEqual(look(), {"run"})  # never ran
        self.keep(NOW, tankers(NOW, 1))
        self.assertEqual((look(hours=2), look(hours=4)), (set(), {"run"}))
        late = NOW + timedelta(hours=30)
        self.keep(late, status={"c": {"adsb.lol": "no reading: KeyError", "*": "no reading: x"}})
        self.assertEqual(look(hours=30), {"adsb.lol"})
        self.assertEqual(store.health(late, set(), self.dir), {})  # switched off since
        late = NOW + timedelta(days=8)
        self.keep(late, status={"c": {"adsb.lol": "ok: 0 signals"}})
        self.assertEqual(look(days=8), {"adsb.lol tanker_aircraft"})  # read, but silent for a week

    def test_each_fault_is_told_once(self):
        with mock.patch("autopost.__main__.notify") as n:
            self.call("--health"), self.call("--health")
            self.assertEqual(n.call_count, 1)
            at = datetime.now(timezone.utc)
            self.keep(at, tankers(at, 1))
            self.assertIn("all is well", self.call("--health"))
            self.assertEqual((n.call_count, store._json(self.dir / "warned.json")), (1, {"told": []}))


if __name__ == "__main__":
    unittest.main()
