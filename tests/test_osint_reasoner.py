"""The readers of the auditable reasoner: corroborate, explain, priority, subnational, insight, entities, tradecraft. Run: python -m unittest tests.test_osint_reasoner"""
import tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from intel import collect, forecast
from intel.osint import corroborate, entities, explain, insight, priority, subnational, tradecraft
from intel.osint.config import PriorityGeo
from intel.osint.signal import FAMILIES

T0 = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
STRIKE = "US strikes Iranian missile site near the coast officials say"
PLANES = "Refuelling planes over the gulf rise sharply, tracking site reports"


def rep(title, site, minutes, region="Middle East"):
    return {"t": title, "s": site, "at": (T0 + timedelta(minutes=minutes)).isoformat(), "r": region}


class Corroborate(unittest.TestCase):
    def test_twelve_reports_two_roots_is_a_cascade(self):
        reports = [rep(STRIKE + f" as told by outlet{n}", f"site{n}.com", n * 6) for n in range(8)] + [rep(PLANES, f"a{n}.com", n * 4) for n in range(4)]
        s = corroborate.summarise(reports)
        self.assertEqual((s["reports"], s["roots"], s["ratio"]), (12, 2, round(2 / 12, 3)))
        self.assertIs(s["cascade"], True)
        self.assertIs(s["coordinated"], False)  # the eight took 42 minutes, longer than COORD_WINDOW
        self.assertEqual([n["kind"] for n in corroborate.notice(s, "Middle East")], ["single_origin_cascade"])

    def test_three_independent_reports_are_not_a_cascade(self):
        s = corroborate.summarise([rep(STRIKE, "a.com", 0), rep(PLANES, "b.com", 10), rep("Flight ban announced over Iranian airspace for three days", "c.com", 20)])
        self.assertEqual((s["roots"], s["cascade"], s["coordinated"]), (3, False, False))
        self.assertIsNone(corroborate.notice(s, "Middle East"))
        self.assertEqual(corroborate.factor(s), 1.0)

    def test_coordinated_amplification_flag(self):
        s = corroborate.summarise([rep(f"Reports claim US strikes Iranian missile site near the coast witness{n} gives account", f"s{n}.com", n) for n in range(10)])
        self.assertEqual((s["coordinated"], s["cascade"]), (True, True))
        self.assertEqual([n["kind"] for n in corroborate.notice(s, "Middle East")], ["single_origin_cascade", "possible_coordinated_amplification"])

    def test_the_same_words_elsewhere_or_much_later_are_another_story(self):
        self.assertEqual(corroborate.summarise([rep(STRIKE, "a.com", 0), rep(STRIKE, "b.com", 1, "Eastern Europe"), rep(STRIKE, "c.com", 13 * 60)])["roots"], 3)

    def test_weigh_discounts_duplicates(self):
        ev = [{"id": f"L{i}", "kind": "lead", "root": f"s{i}", "weight": 0.2, "text": STRIKE} for i in range(6)]
        cut = corroborate.discount(ev, corroborate.summarise([rep(STRIKE, f"s{n}.com", n) for n in range(6)]))
        self.assertTrue(all(x["weight"] < 0.2 for x in cut))
        self.assertAlmostEqual(sum(x["weight"] for x in cut), 0.2, delta=.01)  # six copies weigh as much as one
        self.assertEqual(corroborate.discount(ev, corroborate.summarise([rep(STRIKE, "a", 0), rep(PLANES, "b", 1)])), ev)  # nothing repeated, nothing changed


def ev(kind, family, w, root, i):
    return {"id": f"X{i}", "kind": kind, "weight": w, "root": root, "text": f"t{i}"} | ({"family": family} if family else {})


class Explain(unittest.TestCase):
    def test_two_families(self):
        c = explain.card([ev("sensor", "air", .8, "adsb.lol", 1), ev("sensor", "notice", .9, "faa", 2)])
        self.assertEqual([m["family"] for m in c["which_factors_mattered"]], ["notice", "air"])
        self.assertIn("thermal", c["which_factors_were_silent"])
        self.assertNotIn("air", c["which_factors_were_silent"])
        self.assertEqual(c["confidence"], "moderate")
        self.assertEqual(c["counterfactual_sensitivity"][0], {"family": "notice", "without": "low", "with": "moderate"})  # one family left: the confidence falls

    def test_one_family_silence_is_populated(self):
        c = explain.card([ev("sensor", "air", .8, "adsb.lol", 1)])
        self.assertEqual(len(c["which_factors_mattered"]), 1)
        self.assertEqual(set(c["which_factors_were_silent"]), set(FAMILIES) - {"air", "claim"})  # the families that exist, and no other

    def test_claims_and_memory_never_count(self):
        c = explain.card([ev("sensor", "air", .8, "adsb.lol", 1), ev("claim", "claim", .0, "pentagon", 2), ev("memory", "memory", .0, "own", 3), ev("claim", None, .9, "pentagon", 4)])
        self.assertEqual([m["family"] for m in c["which_factors_mattered"]], ["air"])

    def test_ten_copies_weigh_as_one(self):
        c = explain.card([ev("lead", "report", .2, "Reuters", n) for n in range(10)] + [ev("sensor", "air", .8, "adsb.lol", 10)])
        self.assertEqual([(m["family"], m["weight"], m["roots"]) for m in c["which_factors_mattered"]], [("air", .8, 1), ("report", .2, 1)])

    def test_evidence_as_the_mind_writes_it(self):
        """intel/mind.py stores no family. A reading without one is named, and then no family is called silent."""
        c = explain.card([ev("sensor", None, .8, "adsb.lol", 1), ev("intelligence", None, .8, "Reuters", 2), ev("record", None, .9, "FAA", 3)])
        self.assertEqual([m["family"] for m in c["which_factors_mattered"]], ["notice", "report"])
        self.assertEqual((c["family_not_known"], c["which_factors_were_silent"]), (["X1"], None))

    def test_the_rule_of_the_gate_can_be_used(self):
        evs = [ev("sensor", "air", .8, "adsb.lol", 1), ev("intelligence", None, .8, "Reuters", 2), ev("record", None, .9, "FAA", 3), ev("claim", None, 0, "pentagon", 4)]
        c = explain.card(evs, explain.gate_confidence)
        self.assertEqual((c["confidence"], c["basis"]), ("moderate", "3 kinds of evidence from 3 roots"))  # high needs four roots there
        self.assertEqual(explain.card(evs)["confidence"], "high")


def item(i, conf, roots, families, age_h, region="Middle East", forecast=None):
    return {"id": f"ev{i}", "type": "event", "region": region, "families": families, "confidence": conf, "roots": roots, "first_signal": (T0 - timedelta(hours=age_h)).isoformat(),
            "forecast": forecast, "question": f"Will the US strike {region} within 14 days"}


IRAN = item(1, "high", 3, ["air", "notice"], 1) | {"country": "iran"}
COUNT = dict(yes=3, of=10, basis="half months with a US strike there: 3 of 10", by="2027-01-16T00:00+00:00")


class Priority(unittest.TestCase):
    def test_panel_sorts_and_limits(self):
        items = [item(1, "high", 3, ["air", "notice"], 1), item(2, "low", 1, ["report"], 1), item(3, "moderate", 2, ["air", "imagery"], 2), item(4, "high", 2, ["report"], 30),
                 item(5, "high", 3, ["air", "notice"], 40)]
        p = priority.panel(items, T0)
        self.assertEqual([i["id"] for i in p["items"]], ["ev1", "ev3", "ev2", "ev5", "ev4"])  # ev5 is as strong as ev1 but 40 hours old; ev4 is old and only press reports
        self.assertEqual([i["score"] for i in p["items"]], sorted((i["score"] for i in p["items"]), reverse=True))
        self.assertEqual(len(priority.panel(items * 4, T0)["items"]), 10)
        for i in p["items"]:
            self.assertLessEqual({"score", "region", "type", "families", "confidence", "since_first_hours", "first_signal", "forecast"}, set(i))

    def test_a_claim_or_a_price_adds_nothing(self):
        self.assertEqual(priority.score(item(1, "high", 2, ["air", "claim", "market"], 1), T0), priority.score(item(1, "high", 2, ["air"], 1), T0))
        self.assertEqual(priority.score(item(1, "high", 2, ["claim"], 1), T0), 0)

    def test_what_is_blocked_never_scores_and_never_becomes_a_forecast(self):
        for x in (item(1, "high", 3, ["air", "notice"], 0, region="South Asia"), item(1, "high", 3, ["air", "notice"], 0) | {"country": "pakistan"},
                  item(1, "high", 3, ["air", "notice"], 0) | {"question": "Will the US strike Pakistan within 14 days"}):
            self.assertEqual(priority.score(x, T0), 0)
            with self.assertRaisesRegex(ValueError, "about this place"):
                priority.spawn({"country": "iran"} | x, T0, **COUNT)

    def test_spawn_makes_a_strike_forecast(self):
        book = {}
        key, f = priority.spawn(IRAN, T0, **COUNT, book=book)
        self.assertEqual((key, book), ("strike-iran-2027-01-02", {key: f}))
        self.assertEqual((f["kind"], f["country"], f["region"], f["outcome"], f["from_priority"]), ("strike", "iran", "Middle East", None, "ev1"))
        self.assertEqual(f["text"], "A US strike on Iran by 16 January 2027")  # never the words of the item
        self.assertEqual(f["p"], round(forecast.rate(3, 10), 2))
        with self.assertRaisesRegex(ValueError, "made already"):  # a forecast once made is never changed
            priority.spawn(IRAN, T0, **COUNT | {"yes": 4}, book=book)
        self.assertEqual(book, {key: f})
        self.assertEqual(priority.spawn(IRAN | {"country": "north-korea"}, T0, **COUNT)[1]["text"], "A US strike on North Korea by 16 January 2027")

    def test_spawn_refuses_what_cannot_be_settled_or_was_not_counted(self):
        for x in (item(1, "high", 3, ["air", "notice"], 1), IRAN | {"country": "Middle East"}, IRAN | {"country": "Iran"}, IRAN | {"country": "atlantis"}, IRAN | {"country": None}):
            with self.assertRaisesRegex(ValueError, "no state, no forecast"):
                priority.spawn(x, T0, **COUNT)
        for bad in ({"basis": ""}, {"yes": None}, {"of": None}, {"yes": 0, "of": 0}, {"yes": 1, "of": 3}, {"yes": 11}, {"yes": -1}, {"yes": .3}):
            with self.assertRaisesRegex(ValueError, "no basis, no forecast", msg=bad):
                priority.spawn(IRAN, T0, **COUNT | bad)
        for bad in ("2027-01-16T00:00", T0.isoformat(), "2026-12-31T00:00+00:00"):  # no time zone, now, over
            with self.assertRaisesRegex(ValueError, "last day", msg=bad):
                priority.spawn(IRAN, T0, **COUNT | {"by": bad})

    def test_the_register_settles_what_spawn_makes(self):
        """Through forecast.settle as the live robot calls it, beside a forecast that was there before."""
        late = T0 + timedelta(days=20)
        rec = lambda at, n: {"at": at.isoformat(), "signals": {"leads": {"status": "ok", "data": {"until": at.isoformat(), "files": 12, "deeds": {"us>iran": n} if n else {}, "stories": []}}}}
        quiet = [rec(T0 + timedelta(hours=3 * i), 0) for i in range(1, 160)]
        hit = quiet[:20] + [rec(T0 + timedelta(days=3, hours=h), 9) for h in (1, 2)]
        row = {"id": "x", "date": "2027-01-05", "region": "Middle East", "actors": ["us", "iran"], "by": "us", "type": "air_strike", "location_geo": "iran", "verification": "confirmed"}
        for recs, known, want in ((quiet, (), False), (hit, (), True), ([], [row], True), ([], (), None)):
            book = {"old": {"kind": "strike", "country": "cuba", "p": .2, "by": "2027-01-10T00:00+00:00", "asked": T0.isoformat(), "text": "x", "outcome": None}}
            key, _ = priority.spawn(IRAN, T0, **COUNT, book=book)
            self.assertEqual(forecast.settle(book, [], {"flights": {}}, T0 + timedelta(days=1)), [])
            self.assertEqual(set(forecast.settle(book, recs, {"flights": {}}, late, known)), {"old", key})
            self.assertEqual((book[key]["outcome"], "void" in book[key]), (want, want is None))


# towns and where they lie: those a district names, and large ones of a neighbour that must not fall into its box
TOWNS = {"Ahvaz": (31.32, 48.67, "sn:khuzestan"), "Mahshahr": (30.56, 49.19, "sn:khuzestan"), "Isfahan": (32.65, 51.67, "sn:natanz"), "Natanz": (33.51, 51.92, "sn:natanz"), "Fordow": (34.88, 50.99, "sn:natanz"),
         "Qom": (34.64, 50.88, "sn:natanz"), "Tehran": (35.69, 51.39, "sn:tehran"), "Tel Aviv": (32.08, 34.78, "sn:telaviv"), "Jaffa": (32.05, 34.75, "sn:telaviv"), "Donetsk": (48.0, 37.8, "sn:donetsk"),
         "Sloviansk": (48.85, 37.6, "sn:donetsk"), "Kharkiv": (49.99, 36.23, "sn:kharkiv"), "Kherson": (46.64, 32.61, "sn:kherson"), "Pentagon": (38.871, -77.056, "sn:pentagon"), "White House": (38.8977, -77.0365, "sn:whitehouse"),
         "Capitol": (38.8899, -77.0091, "sn:capitol"), "Langley": (38.9517, -77.1467, "sn:langley"), "Fort Meade": (39.1086, -76.7714, "sn:fortmeade"), "Whitehall": (51.504, -0.126, "sn:whitehall"), "MI6": (51.4873, -0.1243, "sn:vauxhall"),
         "Basra": (30.51, 47.78, None), "Kuwait City": (29.38, 47.99, None), "Bushehr": (28.97, 50.84, None), "Mykolaiv": (46.97, 31.99, None), "Jerusalem": (31.78, 35.22, None), "Luhansk": (48.57, 39.31, None)}


class Subnational(unittest.TestCase):
    def setUp(self):
        self.tax = subnational.load()

    def test_taxonomy_is_sound_against_the_regions_that_exist(self):
        regions = PriorityGeo().regions
        self.assertTrue(self.tax)
        self.assertEqual(subnational.validate(self.tax, set(regions)), [])
        for key, d in self.tax.items():
            (s, w, n, e), (rs, rw, rn, re_) = d["box"], regions[d["region"]]
            self.assertTrue(rs <= s and n <= rn and rw <= w and e <= re_, f"{key} lies outside {d['region']}")

    def test_every_box_holds_its_own_towns_and_no_others(self):
        self.assertEqual({t: subnational.which(self.tax, lat, lon) for t, (lat, lon, _) in TOWNS.items()}, {t: key for t, (_, _, key) in TOWNS.items()})
        for t, (_, _, key) in TOWNS.items():
            self.assertIn(subnational.which(self.tax, name=t), {key, None}, t)

    def test_bad_taxonomy_is_reported(self):
        bad = subnational.validate({"x": {"region": "Nowhere", "box": [1, 2, 3, 4], "names": "a"}, "sn:a": {"region": "Middle East", "box": [3, 2, 1, 4], "names": "("}}, set(collect.REGIONS))
        for what in ("must start with sn:", "does not exist", "well formed", "not a regular expression"):
            self.assertTrue(any(what in b for b in bad), what)

    def test_a_forecast_settles_at_its_own_granularity(self):
        fc, coast = {"region": "sn:khuzestan", "kind": "strike"}, {"lat": 30.2, "lon": 48.7}
        self.assertEqual(subnational.district(coast, self.tax), "sn:khuzestan")
        self.assertIs(subnational.settles(fc, [coast], self.tax), True)
        self.assertIs(subnational.settles(fc, [{"lat": 35.0, "lon": 51.0}], self.tax), False)  # inland, south of Tehran
        self.assertIsNone(subnational.settles(fc, [], self.tax))
        self.assertIsNone(subnational.settles({"region": "Middle East"}, [coast], self.tax))
        self.assertEqual(subnational.district({"place": "Near the Strait of Hormuz"}, self.tax), "sn:hormuz")

    def test_rows_of_the_ledger(self):
        """osint/ledger.py writes `location_geo`: a point, or only the name of a state, which says nothing about a district."""
        fc, ahvaz, tehran, iran = {"region": "sn:khuzestan"}, {"location_geo": [31.32, 48.67]}, {"location_geo": [35.69, 51.39]}, {"location_geo": "iran"}
        self.assertIs(subnational.settles(fc, [iran, ahvaz], self.tax), True)
        self.assertIs(subnational.settles(fc, [tehran], self.tax), False)
        self.assertIsNone(subnational.settles(fc, [iran], self.tax))
        self.assertIsNone(subnational.settles(fc, [tehran, iran], self.tax))
        self.assertIsNone(subnational.settles(fc, [{"place": "a town nobody listed"}], self.tax))


class Insight(unittest.TestCase):
    def test_measure_and_aggregate(self):
        m = insight.measure(T0, [T0 + timedelta(hours=2), T0 + timedelta(hours=1)], brief_at=T0 + timedelta(hours=5))
        self.assertEqual((m["lag_hours"], m["to_brief_hours"], m["signals"]), (1.0, 4.0, 2))
        self.assertIsNone(insight.measure(T0, []))
        a = insight.aggregate([{"source": "adsb.lol", "lag_hours": h, "to_brief_hours": None} for h in (1, 2, 3, 4, 10)])
        self.assertEqual((a["adsb.lol"]["median_lag_hours"], a["adsb.lol"]["p90_lag_hours"], a["adsb.lol"]["median_to_brief_hours"]), (3, 10, None))
        self.assertEqual(insight.line(a), "median time-to-insight: 3.0 hours")
        self.assertEqual(insight.line({}), "median time-to-insight: not known yet")


TAB = {"actor:irgc": {"kind": "actor", "name": "IRGC", "alias": ["Islamic Revolutionary Guard Corps", "Sepah"]},
       "actor:us": {"kind": "actor", "name": "United States", "alias": ["US", "the US"]},
       "place:natanz": {"kind": "place", "name": "Natanz", "alias": ["Isfahan Nuclear Site"]}}


class Entities(unittest.TestCase):
    def test_disambiguate(self):
        for name, cid in {"Sepah": "actor:irgc", "Islamic Revolutionary Guard Corps": "actor:irgc", "Isfahan Nuclear Site": "place:natanz", "Some New Group": None, "": None}.items():
            self.assertEqual(entities.resolve(name, TAB), cid)

    def test_the_table_in_the_repository(self):
        self.assertEqual((entities.resolve("sepah"), entities.resolve("the US"), entities.resolve("nobody")), ("actor:irgc", "actor:us", None))
        names = [entities.norm(a) for row in entities.table().values() for a in [row["name"], *row["alias"]]]
        self.assertEqual(len(names), len(set(names)))  # one name, one entity

    def test_identity_is_refused(self):
        for name in ("MR-04", "RCH 285", "0x1234abcd", "412345678", "MMSI", "AE01C5", "USS Nimitz"):  # call signs, a wallet, MMSI, the address of an aircraft, a ship
            with self.assertRaises(ValueError, msg=name):
                entities.clean({"kind": "actor", "name": name, "alias": []})
            with self.assertRaises(ValueError, msg=name):
                entities.clean({"kind": "actor", "name": "A unit", "alias": [name]})
        with self.assertRaises(ValueError):
            entities.clean({"kind": "person", "name": "Somebody"})

    def test_edges_and_decay(self):
        event = {"at": T0 - timedelta(days=14), "actor": "Sepah", "target": "the US"}
        rows = entities.edges([event, event], T0, TAB)
        self.assertEqual([(r["edge"], r["a"], r["b"]) for r in rows], [("opposed_to", "actor:irgc", "actor:us"), ("co_occurred_with", "actor:irgc", "actor:us")])
        self.assertEqual((entities.decay(rows[0], T0), entities.decay(rows[0], T0 - timedelta(days=14))), (0.5, 1.0))
        self.assertEqual(entities.edges([{"at": T0, "actor": "Some New Group", "target": "the US"}], T0, TAB), [])

    def test_append_keeps_what_is_there(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "osint" / "edges.jsonl"
            entities.append([{"a": 1}], p)
            entities.append([{"a": 2}], p)
            self.assertEqual(p.read_text("utf8"), '{"a": 1}\n{"a": 2}\n')


BRIEF = {"judgement": "Refuelling planes rose sharply according to tracking site data.", "ids": ["S1"], "why": [{"text": "x", "ids": ["S1"]}], "claim": "Officials said strikes may follow", "claim_ids": ["C1"],
         "other": "An exercise looks similar", "what_would_falsify": "No surge in the next reading", "which_factors_were_silent": ["thermal"], "caption": "May be routine."}


class Tradecraft(unittest.TestCase):
    def test_score_is_computed_and_never_blocks(self):
        r = tradecraft.score(BRIEF)
        self.assertEqual((r["score"], set(r["marks"])), (100, set(tradecraft.STANDARDS)))
        low = tradecraft.score({"judgement": "Strikes happened because they wanted to.", "ids": ["S1"], "claim_ids": ["S1"]})
        self.assertEqual([k for k, v in low["marks"].items() if v], ["sourced"])  # a poor brief gets a low number, not a refusal
        for broken in (None, {}, "text", {"ids": 5}):
            self.assertIsNone(tradecraft.score(broken))

    def test_the_month_of_may_is_no_doubt(self):
        doubt = lambda t: tradecraft.score({"judgement": t})["marks"]["uncertainty_worded"]
        self.assertFalse(doubt("The ban ends on 4 May 2027."))
        self.assertTrue(doubt("The ban may end."))


if __name__ == "__main__":
    unittest.main()
