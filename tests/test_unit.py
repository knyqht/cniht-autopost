"""The analysis unit: finding, watch list, forecasts, arms table, evidence, judgement and the pieces made from them. Nothing here touches the network."""
import copy
import json
import re
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import alert, analyse, arms, auto, brain, check, collect, design, forecast, leads, pieces, run, unit, watch

NOW = datetime(2026, 12, 31, 17, tzinfo=timezone.utc)


def at(h):
    return (NOW - timedelta(hours=h)).isoformat()


def reading(h, deeds=None, stories=(), tankers=3, files=2):
    """One reading of h hours ago."""
    reg = {r: {"tanker": tankers, "drone": 0} for r in collect.REGIONS}
    return {"at": at(h), "signals": {"aircraft": {"status": "ok", "data": {"regions": reg}}, "leads": {"status": "ok", "data": {"until": at(h), "files": files, "stories": list(stories), "deeds": deeds or {}}}}}


def quiet(days, last=0):
    return [reading(h / 2) for h in range(days * 48, last * 2, -1)]


def story(t, n=5, us=True, site="a.com"):
    return {"t": t, "u": f"https://{site}/{abs(hash(t)) % 999}", "s": site, "n": n, "us": us}


def listed(**k):
    """A small watch list around Cuba."""
    w = {"travel": {"cuba": [{"name": "Cuba", "day": "2026-12-28", "level": 3, "staff": "", "seen": ""}]}, "fleet": {"2026-12-28": {"Caribbean Sea": [1, 1], "Japan": [1, 1], "Red Sea": [0, 0], "Arabian Sea": [2, 0]}},
         "flights": {"cuba": {"name": "Cuba", "notices": {"A0064/26": {"kind": "ban", "area": "part", "title": "x", "seen": "", "from": "2026-12-30T16:03:00+00:00", "until": "2027-01-01T19:00:00+00:00", "why": "ongoing military activity"}}}}}
    return w | k


class Find(unittest.TestCase):
    def test_who_hit_whom(self):
        for t, want in (("US strikes Cuban drone sites in Havana", "us>cuba"), ("Iran fires missiles at US base in Qatar", "iran>us"), ("Iran retaliates with missile barrage on US bases in Iraq", "iran>us"),
                        ("US could strike Cuba within days", None), ("Trump threatens to strike Cuba", None), ("Israel strikes Iran as US watches", None), ("Rockets hit US troops in Iraq", None),
                        ("US launches trade talks with China", None), ("Cuban missile crisis anniversary: how the US attacked Cuba", None),
                        ("Trump announces joint strikes with Israel against Iran, renewing conflict", "us>iran"), ("Trump announces joint strikes with Israel", None), ("US launches strikes alongside its ally Israel", None),
                        ("US strikes Israel", "us>israel"), ("US launches new strikes in war with Iran", "us>iran")):
            got = leads.deeds([(f"s{i}.com", t, "u") for i in range(3)])
            self.assertEqual(list(got), [want] if want else [], t)
        self.assertEqual(leads.deeds([("a.com", "US strikes Cuba", "u")] * 9), {})  # one site is one voice
    def test_stories_group_and_rank_the_services_first(self):
        rows = [(f"s{i}.com", f"CIA found Cuban drones could not reach the US mainland {w}", f"u{i}") for i, w in enumerate(("sources", "officials", "report"))]
        rows += [(f"p{i}.com", "Spies recruited by Russia caught near Polish border railway", "u") for i in range(4)] + [("x.com", "The CIA novel everyone should read this winter season", "u")]
        got = leads.stories(rows); self.assertEqual([(x["n"], x["us"]) for x in got], [(3, True), (4, False)])
    def test_leads_about_one_state_come_together(self):
        recs = [reading(1, stories=[story("CIA found Cuban drones could not reach US mainland", 6)]), reading(.5, stories=[story("Cuban drones could not reach US mainland, CIA found", 5, site="b.com"), story("Pentagon report counts China warheads in silos", 9)])]
        got = leads.recent(recs, NOW); self.assertEqual([(g["country"], len(g["items"])) for g in got], [("cuba", 2), ("china", 1)]); self.assertEqual(leads.recent(recs, NOW + timedelta(hours=40)), [])
    def test_every_run_reads_all_news_since_the_last(self):
        last = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); get = lambda url: mock.Mock(text=f"http://x/{last:%Y%m%d%H%M%S}.gkg.csv.zip")
        def rows(t, _):  # another three sites in every file, and one file that is missing
            if t == last - 3 * leads.QUARTER: raise ValueError("404")
            return [(f"s{t:%H%M}{i}.com", "US strikes Cuban drone sites in Havana" if i < 3 else "Nothing much happened in town today", "u") for i in range(60)]
        with mock.patch.object(leads, "index", side_effect=rows) as index:
            for ago, n in ((None, 2), (0, 2), (1, 4), (1.25, 6), (10, 12)):
                index.reset_mock(); got = leads.read(get, None if ago is None else last - timedelta(hours=ago)); self.assertEqual((index.call_count, got["files"]), (n, n - (n > 3)), ago)
            self.assertEqual((got["deeds"], got["until"], got["read"]), ({"us>cuba": 6}, last.isoformat(), 660))  # per half hour, not for all three hours together
        with mock.patch.object(leads, "index", side_effect=ValueError("404")): self.assertRaises(ValueError, leads.read, get)
    def test_it_knows_where_it_stopped_also_in_a_new_month(self):
        line = lambda h, **k: json.dumps({"at": at(h), "signals": k and {"leads": {"status": "ok", "data": {"until": at(h)}} | k}}) + "\n"
        with tempfile.TemporaryDirectory() as d, mock.patch.object(collect, "STORE", Path(d)):
            self.assertIsNone(collect.looked()); (Path(d) / "2026-12.jsonl").write_text(line(3, a=1) + line(2, a=1) + line(1, status="no reading"), "utf8"); self.assertEqual(collect.looked(), NOW - timedelta(hours=2))
            (Path(d) / "2027-01.jsonl").write_text(line(.5), "utf8"); self.assertEqual(collect.looked(), NOW - timedelta(hours=2))


class Watch(unittest.TestCase):
    def pdf(self, text):
        return b"%PDF stream\n" + zlib.compress(b"BT (" + text.encode() + b") Tj ET") + b"endstream"
    def test_a_flight_notice_is_read_to_the_minute(self):
        t = "A0063/26 OLD UNL: 1 DEC 0000 UTC 2026 UNTIL 2 DEC 0000 UTC 2026 A0064/26 UNL: 30 DEC 1603 UTC 2026 UNTIL 1 JAN 1900 UTC 2027 RISKS ASSOCIATED WITH ONGOING MILITARY ACTIVITY."
        self.assertEqual(watch.notice(self.pdf(t), "A0064/26"), {"from": "2026-12-30T16:03:00+00:00", "until": "2027-01-01T19:00:00+00:00", "why": "ongoing military activity"})
        self.assertEqual(watch.notice(self.pdf(t), "A0099/26"), {}); self.assertEqual(watch.notice(self.pdf("A0064/26 UNREADABLE"), "A0064/26"), {"from": "", "until": "", "why": ""})
    def up(self, w, t=None, f=None, n=None):
        fail = lambda *a: (_ for _ in ()).throw(ValueError("down"))
        fn = lambda v, name: mock.Mock(side_effect=None if v is not None else fail, return_value=v, __name__=name)
        with mock.patch.multiple(watch, travel=fn(t, "travel"), flights=fn(f, "flights"), fleet=fn(n, "fleet")), mock.patch("builtins.print"):
            return watch.update(NOW, w)
    def test_the_first_look_is_silent_and_a_change_is_noted(self):
        t = lambda level, staff="": {"iraq": {"name": "Iraq", "day": "2026-12-30", "level": level, "staff": staff}}
        n = lambda *i: {"cuba": {"name": "Cuba", "notices": {x: {"kind": "ban", "area": "part", "title": "x"} for x in i}}}
        w, news = self.up({"travel": {}, "flights": {}, "fleet": {}}, t(3), n("A1"), {"2026-12-28": {"Red Sea": [1, 0]}})
        self.assertEqual((news, w["travel"]["iraq"][0]["seen"], w["flights"]["cuba"]["notices"]["A1"]["seen"]), ([], "", ""))
        w, news = self.up(w, t(4), n("A1", "A2")); self.assertEqual([x[:2] for x in news], [("travel", "iraq"), ("flights", "cuba")]); self.assertTrue(w["travel"]["iraq"][-1]["seen"])
        w, news = self.up(w, t(4), n("A2")); self.assertEqual([x[0] for x in news], ["lifted"]); self.assertTrue(w["flights"]["cuba"]["notices"]["A1"]["gone"])
        before = copy.deepcopy(w); w, news = self.up(w); self.assertEqual((w, news), (before, []))  # a source that is down changes nothing
    def test_signs_say_when_they_cannot_be_read(self):
        s = watch.signs("cuba", listed(), quiet(2), NOW)
        self.assertEqual({k: v["on"] for k, v in s.items()}, {"tankers": None, "carrier": True, "staff": False, "airspace": True}); self.assertIn("until 1 January", s["airspace"]["say"])
        s = watch.signs("china", listed(fleet={}), quiet(2), NOW); self.assertEqual(s["carrier"]["on"], None)
        self.assertFalse(watch.signs("china", listed(), quiet(2), NOW)["carrier"]["on"])  # one is always based in Japan
        near = watch.signs("cuba", listed(), quiet(16) + [reading(0, tankers=20)], NOW)["tankers"]; self.assertEqual((near["on"], near["say"]), (True, "20 in view, 3 is usual"))
    def test_ships_are_counted_by_sea(self):
        x = ("<item><title>USNI News Fleet and Marine Tracker: Dec. 28, 2026</title><content:encoded><![CDATA[" + "".join(f"<h3>In the {s}</h3><p>USS X (CVN-{70 + i}) and again (CVN-{70 + i}), USS Y (LHD-{i})</p>" for i, s in enumerate(("Red Sea", "Caribbean Sea", "Arabian Sea"), 1)) + "<h3>In Japan</h3><p>none</p>]]></content:encoded></item>")
        with mock.patch.object(watch, "get", return_value=mock.Mock(content=x.encode())):
            self.assertEqual(watch.fleet(), {"2026-12-28": {"Red Sea": [1, 1], "Caribbean Sea": [1, 1], "Arabian Sea": [1, 1], "Japan": [0, 0]}})


class Forecast(unittest.TestCase):
    def test_every_settled_forecast_is_scored_once(self):
        f = lambda p, o, **k: {"kind": "ban", "asked": "2027-01-01T00:00+00:00", "settled": "2027-01-03T12:00+00:00", "p": p, "outcome": o} | k
        book = {"a": f(.1, False), "b": f(.15, True), "c": f(.8, True), "open": f(.5, None), "void": f(.5, None, void="too few readings")}
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "c.jsonl"
            self.assertEqual([(x["id"], x["brier"], x["lead_days"]) for x in forecast.record(book, file)], [("a", .01, None), ("b", .7225, 2.5), ("c", .04, 2.5)])
            self.assertEqual(forecast.record(book, file), [])
            self.assertEqual(forecast.calibration(file), [{"word": "very unlikely", "n": 2, "said": .12, "came": .5}, {"word": "likely", "n": 1, "said": .8, "came": 1.0}])

    CASE = {"id": "cuba-2026", "country": "Cuba", "day": "2026-12-28", "back": None, "open": True}
    def study(self, *open_cases):
        s = forecast.strikes(); s["cases"] = [c for c in s["cases"] if not c.get("open")] + [dict(c) for c in open_cases]; return s
    def test_chances_come_from_past_cases_and_are_never_zero_or_certain(self):
        s = self.study()
        self.assertEqual(forecast.back("cuba", 3, 7, s), (1 / 9, 0, 7)); p, yes, n = forecast.back("iran", -1, 7, s); self.assertEqual((yes, n), (5, 5)); self.assertLess(p, 1)
        self.assertEqual([forecast.scale(p)[0] for p in (.02, .11, .3, .5, .75, .9, .98)], [w for _, w in forecast.WORDS]); self.assertEqual(forecast.scale(.11), ("very unlikely", 5, 20))
    def test_a_strike_is_new_only_after_a_quiet_week(self):
        calm = quiet(9, 1)
        self.assertEqual(forecast.struck(calm + [reading(.5, {"us>cuba": 16})], NOW)[::2], ("cuba", 16)); self.assertIsNone(forecast.struck(calm + [reading(.5, {"us>cuba": 7})], NOW))
        self.assertIsNone(forecast.struck(calm[:-120] + [reading(60, {"us>cuba": 20}), *calm[-119:], reading(.5, {"us>cuba": 16})], NOW)); self.assertIsNone(forecast.struck([reading(.5, {"us>cuba": 16})], NOW))
        self.assertIsNone(forecast.struck(calm + [reading(.5, {"iran>us": 30})], NOW))
    def test_a_forecast_is_made_once_and_never_changed(self):
        book, s = {}, self.study(self.CASE); new = forecast.plan(book, listed(), NOW, s)
        self.assertEqual(set(new), {"back-cuba-2026-7", "ban-cuba-a0064-26"}); f = book["back-cuba-2026-7"]; self.assertEqual((f["p"], f["yes"], f["of"], f["by"][:10]), (.11, 0, 7, "2027-01-04"))
        self.assertEqual(forecast.plan(book, listed(), NOW + timedelta(hours=9), s), {})
        self.assertEqual(set(forecast.plan(book, listed(flights={}), NOW + timedelta(days=5), s)), {"back-cuba-2026-14"})
    def test_settled_by_two_readings_or_by_a_covered_silence(self):
        s = self.study(self.CASE)
        def end(recs, days=5):
            book = {}; forecast.plan(book, listed(flights={}), NOW - timedelta(days=days), s | {"cases": [c | ({"day": f"{NOW - timedelta(days=days + 3):%Y-%m-%d}"} if c.get("open") else {}) for c in s["cases"]]})
            forecast.settle(book, recs, listed(), NOW); return next(iter(book.values()))
        hit = [reading(50, {"cuba>us": 9}), reading(49.5, {"cuba>us": 12})]
        self.assertIs(end(quiet(5))["outcome"], False); self.assertIs(end(quiet(5)[:140] + hit)["outcome"], True); one = end(quiet(5)[:140] + hit[:1] + quiet(1)); self.assertEqual((one["outcome"], one["void"]), (None, "only single readings said so"))
        thin = end(quiet(5)[::4]); self.assertEqual((thin["outcome"], thin["void"]), (None, "too few readings"))
        hourly = lambda files: [reading(h, files=files) for h in range(5 * 24, 0, -1)]  # as GitHub really starts it
        self.assertIs(end(hourly(4))["outcome"], False); self.assertIn("void", end(hourly(2))); self.assertAlmostEqual(forecast.covered(hourly(6), NOW - timedelta(days=4), NOW - timedelta(hours=2)), 1, 1)
    def test_a_flight_ban_forecast(self):
        s, w, book = self.study(), listed(), {}; forecast.plan(book, w, NOW, s); late = NOW + timedelta(days=2)
        w["flights"]["cuba"]["notices"]["A0065/26"] = {"kind": "ban", "area": "part", "seen": (NOW + timedelta(hours=20)).isoformat(), "until": "2027-01-05T00:00:00+00:00"}
        self.assertEqual(forecast.settle(book, [], w, late), ["ban-cuba-a0064-26"]); self.assertTrue(book["ban-cuba-a0064-26"]["outcome"]); self.assertTrue(w["flights"]["cuba"]["notices"]["A0064/26"]["renewed"])
    def test_the_table_of_strikes_grows_by_itself(self):
        s = self.study(); recs = quiet(9, 1) + [reading(.5, {"us>venezuela": 20})]
        self.assertTrue(forecast.learn(s, {}, recs, NOW)); self.assertEqual((s["cases"][-1]["country"], s["cases"][-1]["open"]), ("Venezuela", True)); self.assertFalse(forecast.learn(s, {}, recs, NOW))
        self.assertTrue(forecast.learn(s, {}, [], NOW + timedelta(days=32))); self.assertNotIn("open", s["cases"][-1]); self.assertIsNone(s["cases"][-1]["back"])
    def test_score(self):
        f = lambda p, o: {"p": p, "outcome": o}
        self.assertIsNone(forecast.score({"a": f(.5, None)})); r = forecast.score({"a": f(.1, False), "b": f(.8, True), "c": f(.7, False), "d": f(.5, None)}); self.assertEqual((r["n"], r["right"], round(r["brier"], 2)), (3, 2, .18))
    def test_every_past_strike_has_a_source(self):
        s = forecast.strikes()
        for c in (c for c in s["cases"] if not c.get("found")):  # those the robot adds by itself come from its own readings
            self.assertTrue(c["src"] and all(u.startswith("https://") for _, u in c["src"]), c["id"]); datetime.fromisoformat(c["day"])
            for v in (c.get("signs") or {}).values(): self.assertTrue(v is None or v["days"] > 0 and v["by"] and v["url"].startswith("https://"), c["id"])
        self.assertTrue(all(c["back"] for c in s["cases"] if c["country"] in s["alone"]))


class Arms(unittest.TestCase):
    TEXT = """Transmittal No. 26-11
    (i) Prospective Purchaser: Government of Kuwait
    (ii) Total Estimated Value:
Major Defense Equipment *................ $6.0 billion
Other.................................... $2.0 billion
TOTAL................................... $8.0 billion
    (viii) Date Report Delivered to Congress: March 19, 2026
POLICY JUSTIFICATION
Kuwait--Lower Tier Air and Missile Defense Sensor Radars
    The Government of Kuwait has requested to buy radars."""
    def test_a_notice_is_read(self):
        got = arms.parse(self.TEXT); self.assertEqual((got["buyer"], got["usd"], got["day"], arms.region(got["buyer"]), arms.kind(got["what"])), ("Kuwait", 8_000_000_000, "2026-03-19", "the Gulf", "air defence"))
        self.assertIsNone(arms.parse(self.TEXT.replace("TOTAL................................... $8.0 billion", ""))); self.assertIsNone(arms.parse("ACTION: Notice; correction.\n" + self.TEXT))
    def test_the_table_is_sound(self):
        s = arms.load(); docs = [r["doc"] for r in s["rows"]]
        self.assertEqual(len(docs), len(set(docs))); self.assertTrue(all(1e5 <= r["usd"] < 1e11 and "2020" < r["day"] <= s["until"] and r["buyer"] for r in s["rows"]))


EV = [{"id": i, "kind": k, "by": b, "root": b, "day": "2026-12-30", "text": t, "url": "https://x"} for i, k, b, t in (
    ("I1", "intelligence", "CNN", "The CIA assessed that Cuba had yet to develop long-range drone capability, according to three people."),
    ("I2", "intelligence", "Reuters", "U.S. intelligence agencies have not determined that Cuba has a missile development program, three people said."),
    ("R1", "record", "US aviation regulator FAA", "US flight ban for part of the airspace of Cuba until 1 January 2027, because of ongoing military activity (notice A0064/26)."),
    ("C1", "claim", "The White House", "Trump said the drones were a direct threat to the homeland."))]
GOOD = {"worth": True, "judgement": "US intelligence does not back the reasons given for striking Cuba.", "ids": ["I1", "I2"], "claim": "Trump called the drones a direct threat to the homeland.", "claim_ids": ["C1"],
        "why": [{"text": "The CIA found that Cuba lacks drones with a long range.", "ids": ["I1"]}, {"text": "Agencies have not determined that a missile programme exists.", "ids": ["I2"]}, {"text": "Part of the airspace stays closed because of military activity.", "ids": ["R1"]}],
        "other": "The White House may hold newer information that these sources have not seen.",
        "markers": [{"sign": "Congress is shown evidence for the claim", "means": "The stated reason gains ground", "way": "against"}, {"sign": "More officials doubt the claim", "means": "The gap is real", "way": "for"}, {"sign": "The flight ban ends", "means": "Less danger in the air", "way": "for"}],
        "caption": "The US struck drone sites in Cuba at the end of December. The president spoke of a direct threat. People who know the intelligence say something else. According to CNN, the CIA saw no drones with a long range. According to Reuters, the agencies have not determined that there is a missile programme. What is not known: whether the White House acted on information that has not been made public."}


class Judge(unittest.TestCase):
    def test_a_clean_assessment_passes_and_every_trick_is_caught(self):
        self.assertEqual(brain.faults(brain.tidy(GOOD), EV, "Cuba"), []); self.assertEqual(brain.confidence(GOOD, EV), ("moderate", 3, 2))
        for change, word in (({"judgement": "US intelligence found 450 missiles in Cuba."}, "numbers"), ({"judgement": "Russia and Wagner do not back the strike on Cuba."}, "Wagner"), ({"ids": ["C1"]}, "two different sources"), ({"ids": ["I1", "X9"]}, "do not exist"),
                             ({"judgement": "Why did the US strike Cuba?"}, "no questions"), ({"judgement": "A new strike on Cuba is imminent."}, "imminent"), ({"other": "Maybe Cuba had yet to develop long-range drone capability according to three people."}, "copies"),
                             ({"claim_ids": ["R1"]}, "official says it"), ({"why": GOOD["why"][:2]}, "why needs"), ({"why": GOOD["why"][:2] + [{"text": "It was a direct threat.", "ids": ["C1"]}]}, "only on a claim"), ({"caption": "Too short."}, "caption"),
                             ({"judgement": "The agencies of the United States have not been able to back any of the reasons that were given for it."}, "words"), ({"judgement": "Read https://x now"}, "links"), ({"other": "\u0412\u043e\u0437\u043c\u043e\u0436\u043d\u043e"}, "Latin")):
            self.assertIn(word, " ".join(brain.faults(brain.tidy(GOOD | change), EV, "Cuba")), change)
    def think(self, *answers):
        left, asked = list(answers), []
        def f(messages, checking=False):
            asked.append((checking, list(messages))); a = left.pop(0); return a if isinstance(a, str) else json.dumps(a)
        return f, asked
    def test_it_is_checked_corrected_and_checked_again(self):
        f, asked = self.think(GOOD | {"judgement": "Is Cuba a threat?"}, GOOD, {"bad": [{"n": 1, "why": "says more than the items"}]}, GOOD, {"bad": []})
        with mock.patch("builtins.print") as p: a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual((a["judgement"], [c for c, _ in asked]), (GOOD["judgement"], [False, False, True, False, True])); self.assertIn("no questions", asked[1][1][-1]["content"]); self.assertIn("says more than the items", asked[3][1][-1]["content"])
        self.assertNotRegex(str(p.call_args_list), "Cuba|threat")  # nothing of it in the public log
    def test_not_worth_it_not_readable_or_never_clean_means_no_piece(self):
        for answers in (({"worth": False},), ("no json",) * 3, (GOOD | {"judgement": "Is it?"},) * 3, (GOOD, {"bad": [{"n": 2, "why": "no"}]}) * 3, (GOOD, "?") * 3, ({"worth": True},) * 3):
            f, asked = self.think(*answers)
            with mock.patch("builtins.print"): self.assertIsNone(brain.assess(EV, "Cuba", NOW, f), answers)
            self.assertLessEqual(len(asked), 6)
        f, asked = self.think(); self.assertIsNone(brain.assess([EV[0], EV[3]], "Cuba", NOW, f)); self.assertEqual(asked, [])  # one source: not even asked
    def test_only_the_broken_text_is_taken_from_the_new_answer(self):
        cap = GOOD["caption"] + " The odds of more strikes are high."
        # the second answer mends the caption but spoils a reason that was right: the old reason stays
        f, asked = self.think(GOOD | {"caption": cap}, {"bad": []}, GOOD | {"why": [{"text": "Wagner did it.", "ids": ["I1"]}, *GOOD["why"][1:]]})
        with mock.patch("builtins.print"): a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual((a["why"][0]["text"], a["caption"]), (GOOD["why"][0]["text"], GOOD["caption"])); self.assertEqual(len(asked), 3)
        told = asked[2][1][-1]["content"]; self.assertIn("The odds of more strikes are high.", told); self.assertNotIn("CNN", told)
    def test_a_stubborn_mistake_is_left_out_never_let_through(self):
        bad = GOOD | {"caption": GOOD["caption"] + " The odds are high. This will strike many as odd.", "claim": "Trump said Wagner was a threat to the homeland."}
        f, _ = self.think(*[bad] * 3, {"bad": []})  # the claim is a statement, so the statements are looked at once, at the end
        with mock.patch("builtins.print"): a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual((a["caption"], a["claim"], a["claim_ids"]), (GOOD["caption"], "", [])); self.assertEqual(brain.faults(a, EV, "Cuba"), [])
        f, _ = self.think(*[GOOD | {"judgement": "US intelligence and Wagner doubt the reasons given for striking Cuba."}] * 3)  # the judgement itself can never be left out
        with mock.patch("builtins.print"): self.assertIsNone(brain.assess(EV, "Cuba", NOW, f))
    def test_an_invented_sentence_in_the_caption_never_goes_out(self):
        lie = "The CIA told Reuters that the president knew this."  # only names and words from the evidence, so the other checks see nothing
        bad = GOOD | {"caption": GOOD["caption"] + " " + lie}
        self.assertEqual(brain.faults(brain.tidy(bad), EV, "Cuba"), [])
        def f(messages, checking=False):
            if not checking: return json.dumps(bad)
            return json.dumps({"bad": [{"n": s["n"], "why": "no item says so"} for s in json.loads(messages[1]["content"])["statements"] if s["text"] == lie]})
        with mock.patch("builtins.print"): a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual(a["caption"], GOOD["caption"])
    def test_no_false_alarms(self):
        ok = lambda t: brain.slips(EV, "Cuba")(t)
        self.assertEqual(ok("US flight ban for part of the airspace of Cuba until 1 January 2027."), [])  # the robot's own line
        self.assertEqual([r for r, _ in ok("People say Cuba had yet to develop long-range drone capability, according to three people.")], ["it copies eight or more words in a row from an item: use your own words"])
        self.assertEqual(brain.faults(brain.tidy(GOOD | {"caption": GOOD["caption"].replace(". ", ".\n\n", 2)}), EV, "Cuba"), [])  # new paragraphs
        self.assertEqual(brain.split("He met Gen. Dan Caine. U.S. forces wait. Talks go on."), ["He met Gen. Dan Caine.", "U.S. forces wait.", "Talks go on."])
    def test_fair_words_are_no_mistake(self):
        ev = [EV[0] | {"day": "2027-01-03", "text": "Trump met advisers on Iran, Russia, China and the Middle East."}]
        look = brain.slips(ev, "Iran")
        for t in ("On 3 January, President Donald Trump met them.", "On that day, the United States waited.", "It concerns Iranian, Russian and Chinese plans.", "People in Middle Eastern states, and the Iranians, wait."):
            self.assertEqual(look(t), [], t)
        self.assertTrue(look("On 7 January they met.")); self.assertTrue(look("It was the German minister.")); self.assertTrue(look("They fear Israeli jets."))
        self.assertIn("no source reports it", str(look("This has not been confirmed.")))
    def test_slip_and_uncovered_statement_are_mended_in_one_round(self):
        bad = GOOD | {"caption": GOOD["caption"] + " The odds are high."}
        f, asked = self.think(bad, {"bad": [{"n": 2, "why": "says more"}]}, GOOD | {"why": [{"text": "The CIA saw no long range drones in Cuba.", "ids": ["I1"]}, *GOOD["why"][1:]]}, {"bad": []})
        with mock.patch("builtins.print"): a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual((a["caption"], a["why"][0]["text"], len(asked)), (GOOD["caption"], "The CIA saw no long range drones in Cuba.", 4))
        told = asked[2][1][-1]["content"]; self.assertIn("odds", told); self.assertIn("says more", told)
    def test_an_unreadable_last_answer_does_not_lose_the_one_before(self):
        bad = GOOD | {"caption": GOOD["caption"] + " The odds are high."}
        f, _ = self.think(bad, {"bad": []}, bad, "no json")
        with mock.patch("builtins.print"): a = brain.assess(EV, "Cuba", NOW, f)
        self.assertEqual(a["caption"], GOOD["caption"])
        f, _ = self.think(*[GOOD | {"judgement": "Is it?"}] * 2, "no json")  # what is wrong still never goes out
        with mock.patch("builtins.print"): self.assertIsNone(brain.assess(EV, "Cuba", NOW, f))
    def test_another_number_of_reasons_does_not_undo_what_was_right(self):
        new = GOOD | {"judgement": "Something else.", "why": GOOD["why"] + GOOD["why"][:1], "caption": "New."}
        a = brain.merge(GOOD, new, {"caption"}); self.assertEqual((a["judgement"], len(a["why"]), a["caption"]), (GOOD["judgement"], 3, "New."))
        self.assertIs(brain.merge(GOOD, new, {"why 1"}), new)
    def test_ten_copies_are_one_source(self):
        self.assertEqual(brain.origin(["U.S. agencies found no evidence, officials told Reuters.", "More text."]), "Reuters"); self.assertEqual(brain.origin(["The Pentagon's annual report says the number of warheads grew, officials said."]), "Pentagon annual report")
        self.assertEqual(brain.origin(["Officials said the base was closed for a week without giving a reason."]), "")
    def page(self, body, name="The Independent"):
        raw = f'<meta property="og:site_name" content="{name}"><script>"datePublished":"2026-12-30T10:00:00Z"</script>' + "".join(f"<p>{p}</p>" for p in body)
        with mock.patch.object(brain, "rules", return_value=mock.Mock(can_fetch=lambda *a: True)), mock.patch.object(brain, "get", return_value=mock.Mock(content=raw.encode())): return brain.article("https://www.independent.co.uk/x")
    def test_only_the_words_of_the_article_are_read(self):
        text, d, name = self.page(["WASHINGTON, Dec. 30 (Xinhua) -- The CIA found that the drones could not reach the mainland.", "An image shared by the government on December 28 shows a drone at a port in the capital.", "Subscribe to our newsletter for the latest from our reporters.", "Short."])
        self.assertEqual((text, d, name), (["The CIA found that the drones could not reach the mainland."], "2026-12-30", "The Independent"))
    def test_a_site_that_wants_no_robots_is_left_alone(self):
        with mock.patch.object(brain, "rules", return_value=mock.Mock(can_fetch=lambda *a: False)), mock.patch.object(brain, "get") as g, self.assertRaises(PermissionError): brain.article("https://x.com/a")
        g.assert_not_called()
    def test_findings_and_claims_are_told_apart(self):
        it = brain.lead([{"country": "cuba", "n": 6, "us": True, "first": at(3), "key": "k", "items": [story("CIA found Cuban drones could not reach US", site="www.independent.co.uk"), story("Kremlin says Cuba safe", site="rt.com")]}])
        text = ["The CIA found that Cuban drones could not reach the mainland, three people familiar with the matter told Reuters.", "The drones in Cuba were a direct threat to the homeland, Trump said on Monday in Washington."]
        with mock.patch.object(brain, "article", return_value=(text, "", "The Independent")) as a: got = brain.reported(it, NOW)
        self.assertEqual([(x["kind"], x["by"], x["root"], x["day"]) for x in got], [("intelligence", "Reuters", "Reuters", "2026-12-31"), ("claim", "Reuters", "Reuters", "2026-12-31")]); self.assertEqual(a.call_count, 1)
    def test_unrelated_stories_about_a_state_stay_out(self):
        g = lambda t, n: {"country": "china", "n": n, "us": True, "first": at(3), "key": t, "items": [story(t, n)]}
        self.assertEqual(len(brain.lead([g("Pentagon report counts China warheads in silos", 14), g("China warheads now on alert, report says", 4), g("Ex spy jailed in London for passing files to China", 9)])["items"]), 2)
        jump = {"country": "china", "n": 30, "us": False, "first": at(1), "key": "china", "items": [{"t": "china", "u": f"https://{s}.com/1", "s": s, "n": 1, "us": False} for s in "abcd"]}
        both = brain.lead([jump, g("Pentagon report counts China warheads in silos", 14)]); self.assertEqual(len(both["items"]), 5)
        with mock.patch.object(brain, "article", return_value=(["Troops in China moved to the coast on 30 December, officials said, and 40 ships left port."], "2026-12-30", "A")) as a: brain.reported(both, NOW)
        self.assertEqual(a.call_count, 4)  # a.com stands in both stories and is read once
    def test_no_key_means_no_model_and_the_key_goes_only_to_the_desk(self):
        with mock.patch.dict("os.environ", {}, clear=True): self.assertIsNone(brain.desk())
        with mock.patch.dict("os.environ", {"DESK_URL": "https://desk/", "DESK_ROBOT_KEY": "k"}, clear=True), mock.patch.object(brain.requests, "Session") as s, mock.patch.object(brain.time, "sleep"):
            post = s.return_value.post; post.return_value = mock.Mock(status_code=200, json=lambda: {"text": "t"})
            self.assertEqual(brain.desk()([{"role": "user", "content": "x"}], True), "t"); self.assertEqual((post.call_args[0][0], post.call_args[1]["json"]["check"], post.call_args[1]["allow_redirects"]), ("https://desk/api/assess", True, False))
            post.return_value = mock.Mock(status_code=429)
            with self.assertRaises(RuntimeError): brain.desk()([])


class Pieces(unittest.TestCase):
    """Every kind of piece: it draws, it passes the gate, and no page is empty."""
    def setUp(self):
        def reel(folder, pages, S):
            self.pages = pages
            for p in pages:
                for q in (0, .4, 1): self.assertEqual(p(q, q).size, (1080, 1920))
                self.assertGreater(len(p(1, 1).crop((0, 260, 1080, 1480)).convert("L").getcolors(99999)), 5)
            self.secs = sum(map(pieces.seconds, pages)); (folder / "reel.mp4").write_bytes(b"0" * 30_000)
        self.state = {"posted": {}, "tries": {}}
        from intel import scene  # pictures come from the network: tests/test_scene.py
        for p in (mock.patch.object(scene, "now_", return_value=([], [])), mock.patch.object(pieces, "reel", reel), mock.patch.object(check, "quality", return_value=(1080, 30)), mock.patch.object(watch, "load", lambda: self.w), mock.patch.object(analyse, "load", lambda *a: self.recs), mock.patch.object(forecast, "load", lambda: self.book)):
            p.start(); self.addCleanup(p.stop)
        self.w, self.recs, self.book = listed(), quiet(2), {}; design.SAID.clear()
    def make(self, fn, *a, least=3):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); key = fn(t, *a) if not isinstance(a[0], dict) else fn(a[0], t, *a[1:])
            cap = (t / "caption.txt").read_text("utf8"); self.assertEqual(check.problems(t, own=True), [], cap); self.assertGreaterEqual(len(self.pages), least); self.assertLess(self.secs, 55)
        self.assertNotIn("?", cap); return key, cap
    def test_outlook(self):
        with self.assertRaises(unit.Skip): self.make(unit.outlook, NOW, self.state, "")
        s = forecast.strikes(); forecast.plan(self.book, self.w, NOW, s); key, cap = self.make(unit.outlook, NOW, self.state, "")
        self.assertEqual(key, "outlook-back-cuba-2026-7"); self.assertIn("very unlikely", cap); self.assertIn("It will be scored after 4 January", cap)
        self.state["posted"][key] = {"at": at(1)}
        with self.assertRaises(unit.Skip): self.make(unit.outlook, NOW, self.state, "")
    def test_signs_need_two_and_do_not_repeat(self):
        key, cap = self.make(unit.signs, NOW, self.state, ""); self.assertEqual(key, "signs-cuba-ca-2026-12-31"); self.assertIn("This is not a forecast", cap); self.state["posted"][key] = {"at": at(1)}
        with self.assertRaises(unit.Skip): self.make(unit.signs, NOW, self.state, "")
        self.w["fleet"], self.state = {"2026-12-28": {"Caribbean Sea": [0, 0]}}, {"posted": {}}
        with self.assertRaises(unit.Skip): self.make(unit.signs, NOW, self.state, "")
    def test_each_study_is_made_once(self):
        keys = []
        for _ in range(2):
            key, _ = self.make(unit.study, NOW, self.state, ""); keys.append(key); self.state["posted"][key] = {"at": at(1)}
        self.assertEqual([k.split("-")[1] for k in keys], ["signs", "back"])
        with self.assertRaises(unit.Skip): self.make(unit.study, NOW, self.state, "")
    def test_arms_adds_up_and_takes_turns(self):
        key, cap = self.make(unit.offers, NOW, self.state, ""); self.assertTrue(key.startswith("arms-the-gulf-")); self.assertIn("19 days after the US struck Iran", cap); self.assertIn("An offer is not yet a signed contract", cap)
        self.state["posted"][key] = {"at": at(24 * 11)}; key, _ = self.make(unit.offers, NOW, self.state, ""); self.assertTrue(key.startswith("arms-europe-"))
    def test_fleet_only_when_a_carrier_moved(self):
        self.w["fleet"]["2026-12-21"] = {"Caribbean Sea": [0, 1], "Arabian Sea": [2, 1], "Japan": [1, 1]}
        key, cap = self.make(unit.fleet, NOW, self.state, ""); self.assertEqual((key, cap.split("\n")[0]), ("fleet-2026-12-28", "A US aircraft carrier is now in the Caribbean Sea."))
        self.w["fleet"]["2026-12-21"]["Caribbean Sea"] = [1, 0]
        with self.assertRaises(unit.Skip): self.make(unit.fleet, NOW, self.state, "")
    def test_scorecard_after_five(self):
        self.book = {f"f{i}": {"kind": "back", "p": .1 + .2 * i, "outcome": i > 2, "text": f"Something happens by {i + 1} January 2027", "settled": at(9 - i)} for i in range(4)}
        with self.assertRaises(unit.Skip): self.make(unit.scorecard, NOW, self.state, "")
        self.book["f4"] = {"kind": "ban", "p": .8, "outcome": False, "text": "A ban is renewed", "settled": at(1)}; key, cap = self.make(unit.scorecard, NOW, self.state, ""); self.assertEqual(key, "score-5"); self.assertIn("3 of 5", cap)
    def test_assessment(self):
        with mock.patch.object(brain, "desk", return_value=None), self.assertRaises(unit.Skip): self.make(unit.assess, NOW, self.state, "")
        self.recs = [reading(1, stories=[story("CIA found Cuban drones could not reach US mainland", 6)])]
        with mock.patch.object(brain, "desk", return_value=1), mock.patch.object(brain, "evidence", return_value=EV), mock.patch.object(brain, "assess", return_value=brain.tidy(GOOD)) as a:
            key, cap = self.make(unit.assess, NOW, self.state, ""); self.assertEqual(key, "assess-cuba-2026-12-31"); self.assertIn("Confidence: moderate", cap); self.assertIn("Sources: CNN, Reuters, US aviation regulator FAA.", cap); self.assertNotIn("White House,", cap.split("Sources:")[1])
            self.state["posted"]["alert-assess-cuba-2026-12-30"] = {"at": at(20)}
            with self.assertRaises(unit.Skip): self.make(unit.assess, NOW, self.state, "")
            self.assertEqual(a.call_count, 1)
    def test_a_lead_that_came_to_nothing_is_not_weighed_again_at_once(self):
        self.recs = [reading(1, stories=[story("CIA found Cuban drones could not reach US mainland", 13)])]
        with mock.patch.object(brain, "desk", return_value=1), mock.patch.object(brain, "evidence", return_value=EV), mock.patch.object(brain, "assess", return_value=None) as a:
            for hours, asked in ((0, 1), (.5, 1), (9, 1), (11, 2)):
                with self.assertRaises(unit.Skip): self.make(unit.assess, NOW + timedelta(hours=hours), self.state, "")
                self.assertEqual(a.call_count, asked, hours)
            name, e = alert.find(self.recs, self.state, NOW, 6); self.state["judged"] = {"cuba": at(1)}
            with self.assertRaises(unit.Skip): self.make(lambda e, t: alert.build(e, self.state, NOW, t, ""), e)
            self.state["judged"] = {"cuba": at(4)}
            with self.assertRaises(unit.Skip): self.make(lambda e, t: alert.build(e, self.state, NOW, t, ""), e)
            self.assertEqual((name, a.call_count), ("alert-assess-cuba-2026-12-31", 3))
    def test_alert_pieces(self):
        go = lambda e: self.make(lambda e, t: alert.build(e, self.state, NOW, t, ""), e)[1]
        self.assertIn("1 of 8 earlier US strikes was answered within a week", go({"country": "venezuela", "sites": 29, "make": unit.struck})); self.assertIn("5 of 5 times", go({"country": "iran", "sites": 14, "make": unit.struck}))
        self.recs = quiet(16) + [reading(.5, tankers=20), reading(0, tankers=22)]
        name, e = alert.find(self.recs, self.state, NOW, 6); self.assertIn("22 in view around the Caribbean and Florida, 3 is usual", go(e))
        new = {"name": "Iraq", "day": "2026-12-31", "level": 4, "staff": "The Department ordered the departure of staff.", "seen": at(1)}; self.w["travel"]["iraq"] = [new | {"staff": "", "seen": ""}, new]; self.recs = quiet(2)
        name, e = alert.find(self.recs, self.state, NOW, 6); self.assertEqual((name, go(e).split("\n")[0]), ("alert-travel-iraq-2026-12-31", "The US orders embassy staff to leave Iraq."))
        quake = {"id": "us7", "place": "20 km N of Sungjibaegam, North Korea", "type": "explosion", "mag": 5.4, "at": at(1), "lat": 41.3, "lon": 129.1}
        self.assertIn("magnitude 5.4", go({"place": "North Korea's nuclear test site", "quake": quake, "make": unit.explosion}))
    def test_words_for_official_changes(self):
        x = {"name": "Iraq", "level": 4, "staff": ""}
        for staff, want in (("It authorized the departure of family members.", "allows embassy staff to leave Iraq"), ("The embassy suspended operations.", "suspends its embassy work in Iraq"), ("The Department closed its embassy.", "closes its embassy in Iraq")):
            self.assertIn(want, unit.told(x | {"staff": staff}, True)["head"])
        self.assertEqual(unit.told(x, False)["head"], "The US raises its warning for Iraq to the highest level."); self.assertIn("part of the airspace of Cuba", unit.grounded("Cuba", "A1/26", {"kind": "ban", "area": "part"})["head"])


class Upkeep(unittest.TestCase):
    def test_a_broken_source_never_stops_the_others(self):
        study = json.dumps(Forecast().study(Forecast.CASE))
        with tempfile.TemporaryDirectory() as t, mock.patch.multiple(watch, FILE=Path(t) / "w.json", update=mock.Mock(side_effect=KeyError("x"))), mock.patch.object(arms, "load", side_effect=ValueError("y")), mock.patch.multiple(forecast, FILE=Path(t) / "f.json", STRIKES=Path(t) / "s.json"), \
                mock.patch.object(analyse, "load", return_value=quiet(2)), mock.patch("builtins.print"):
            (Path(t) / "s.json").write_text(study, "utf8"); (Path(t) / "w.json").write_text(json.dumps(listed()), "utf8"); run.upkeep(NOW)
            self.assertEqual(set(json.loads((Path(t) / "f.json").read_text("utf8"))), {"back-cuba-2026-7", "ban-cuba-a0064-26"})
    def test_the_lists_are_read_every_three_hours(self):
        self.assertTrue(watch.old({}, NOW)); self.assertTrue(watch.old({"read": at(4)}, NOW)); self.assertFalse(watch.old({"read": at(1)}, NOW))
    def test_no_piece_names_a_source_that_forbids_robots(self):
        self.assertFalse(re.search("pizzint|polymarket|kalshi|twitter|//x.com", Path(unit.__file__).read_text("utf8"), re.I)); self.assertEqual(set(auto.MAKERS), {*unit.FIRST, *unit.REST, *auto.LAST})


class Asked(unittest.TestCase):
    """The forecast the owner asks for: one chance, one last day, and it is scored."""
    def test_chance_words(self):
        self.assertEqual([x[0] for x in forecast.ranges()], [w for _, w in forecast.WORDS])
        self.assertEqual(brain.chance("A US strike on Iran by 14 January is very unlikely."), "very unlikely")
        self.assertIsNone(brain.chance("A US strike on Iran is likely, or unlikely."))
        self.assertIsNone(brain.chance("A US strike on Iran may come."))

    def test_odd_signs(self):
        got = {"judgement": "A US strike on Iran by 14\u202fJanuary is un\u200blikely.", "ids": ["I1"], "claim": "", "claim_ids": [], "why": [], "other": "so\u2011called", "markers": [], "caption": "One\u202ftwo.\n\nThree\u2011four."}
        a = brain.tidy(got)
        self.assertEqual((a["judgement"], a["other"], a["caption"]), ("A US strike on Iran by 14 January is unlikely.", "so-called", "One two.\n\nThree-four."))

    def test_scored(self):
        now = datetime(2027, 1, 20, tzinfo=timezone.utc)
        f = {"kind": "strike", "country": "iran", "p": .32, "by": "2027-01-14T00:00+00:00", "asked": "2026-12-31T00:00+00:00", "text": "x", "outcome": None}
        rec = lambda at, n: {"at": at.isoformat(), "signals": {"leads": {"status": "ok", "data": {"until": at.isoformat(), "files": 12, "deeds": {"us>iran": n} if n else {}, "stories": []}}}}
        quiet = [rec(datetime(2026, 12, 31, tzinfo=timezone.utc) + timedelta(hours=3 * i), 0) for i in range(1, 160)]
        hit = quiet[:20] + [rec(datetime(2027, 1, 3, h, tzinfo=timezone.utc), 9) for h in (1, 2)]
        for recs, want in ((quiet, False), (hit, True), ([], None)):
            book = {"a": dict(f)}
            forecast.settle(book, recs, {"flights": {}}, now)
            self.assertEqual(book["a"]["outcome"], want)
            self.assertEqual("void" in book["a"], want is None)


if __name__ == "__main__":
    unittest.main()
