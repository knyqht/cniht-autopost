import json, re, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from autopost.instagram import Instagram, PublishError
from intel import analyse
from intel.collect import REGIONS

NOW = datetime(2026, 12, 29, 13, tzinfo=timezone.utc)
GOOD = "Something on 28 December 2026.\n\nSource: test."


def fill(folder, caption):
    from PIL import Image
    (folder / "caption.txt").write_text(caption, "utf8")
    for i in (1, 2):
        Image.new("RGB", (1080, 1350)).save(folder / f"slide-{i}.jpg")


def rec(at, tankers, venues=None, ok=True):
    reg = {r: {"tanker": tankers, "drone": 0} for r in REGIONS}
    s = {"aircraft": {"status": "ok", "data": {"regions": reg}} if ok else {"status": "no reading"}}
    if venues is not None:
        s["pizza"] = {"status": "ok", "data": {"venues": venues}}
    return {"at": at.isoformat(), "signals": s}


def history(days, val=lambda i: 3 + i % 2):
    return [rec(NOW - timedelta(days=i), val(i)) for i in range(days, 0, -1)]


def state(recs, key="tanker:Middle East"):
    return next(r for r in analyse.judge(recs, NOW) if r["key"] == key)["state"]


class Analyse(unittest.TestCase):
    def test_spike_is_up(self): self.assertEqual(state(history(20) + [rec(NOW, 19)]), "up")
    def test_usual_is_normal(self): self.assertEqual(state(history(20) + [rec(NOW, 4)]), "normal")
    def test_small_wobble_on_flat_history_is_normal(self):
        self.assertEqual(state(history(20, lambda i: 0) + [rec(NOW, 2)]), "normal")
    def test_short_history_never_claims(self): self.assertEqual(state(history(13) + [rec(NOW, 50)]), "learning")
    def test_silent_source_is_not_zero(self):
        self.assertEqual(state([rec(NOW - timedelta(hours=9), 4), rec(NOW, 0, ok=False)]), "no reading")
    def test_one_venue_is_not_a_reading(self):
        self.assertEqual(state([rec(NOW, 1, {"a": 32, "b": None, "c": None})], "pizza"), "no reading")
    def test_other_hours_do_not_count(self):
        h = [rec(NOW - timedelta(days=i, hours=8), 3) for i in range(20, 0, -1)]
        self.assertEqual(state(h + [rec(NOW, 19)]), "learning")


def said(title, at, text="Words.", *more):
    a = {"title": title, "url": "https://x", "text": text, "at": at.isoformat(), "by": "US Department of War"}
    return {"at": (at + timedelta(minutes=30)).isoformat(), "signals": {"official": {"status": "ok", "data": {"action": [a, *more]}}}}


def one(src, data, hours=0):
    return {"at": (NOW - timedelta(hours=hours)).isoformat(), "signals": {src: {"status": "ok", "data": data}}}


class Alert(unittest.TestCase):
    def setUp(self):  # never the real lists: they change every day
        from intel import watch
        p = mock.patch.object(watch, "load", return_value={"travel": {}, "flights": {}, "fleet": {}}); p.start(); self.addCleanup(p.stop)
    def find(self, recs, posted=None, now=NOW):
        from intel import alert
        with mock.patch("builtins.print") as p:
            got = alert.find(recs, {"posted": posted or {}, "tries": {}}, now, 3)
        self.assertFalse(p.called, p.call_args); return got and got[0]
    def pizza(self, level=2, busy=4, at="TUE DEC 29 07:45 ET", zero=0):
        v = {f"p{i}": 80 for i in range(busy)} | {f"z{i}": 0 for i in range(zero)}
        return one("pizza", {"level": level, "of": 11, "reporting": busy, "reading_time": at, "venues": v})
    def test_only_statements_about_force_are_collected(self):
        from email.utils import format_datetime
        from intel import collect
        titles = (("Trump: Precision Strike 'Successful' Against Cuban Drone Threat", True), ("Centcom Forces Disable Cargo Vessel Attempting to Violate Blockade", True),
                  ("Fact Sheet: President Trump Takes Decisive Action to Eliminate Cuba\u2019s Drone and Missile Threat", True), ("What They Are Saying: Precision Strikes", False),
                  ("Space Force Debuts Guardian Strike Workout at Guardian Arena IV", False), ("DOW Identifies Army Casualty", False),
                  ("Army Infantry Division Validates Deep Strike Capabilities", False), ("Department of War Completes Exercise to Attribute Nuclear Attacks", False))
        now, words = datetime.now(timezone.utc), "Real words. " * 9
        xml = "".join(f"<item><title>{t}</title><link>https://x/{i}</link><pubDate>{format_datetime(now - timedelta(hours=h))}</pubDate><description>D.</description><content:encoded><![CDATA[<path d='M1'/><li>Menu</li><p class='a'>{words}</p>]]></content:encoded></item>"
                      for i, (t, h) in enumerate([(t, 2) for t, _ in titles] + [("Airstrike on X", 60)]))
        with mock.patch.object(collect, "get", return_value=mock.Mock(content=xml.encode())):
            got = collect.official()
        self.assertEqual({a["title"] for a in got["action"]}, {collect.plain(t) for t, ok in titles if ok}); self.assertEqual(got["read"], 9 * 7)
        self.assertTrue(all(a["text"].startswith("Real words.") for a in got["action"]))
        self.assertEqual(collect.clip("One sentence that is long enough to stand on its own feet here. Second one.", 70), "One sentence that is long enough to stand on its own feet here.")
    def test_british_feed_format_is_read(self):
        from intel import collect
        now = datetime.now(timezone.utc)
        xml = f"<feed><entry><updated>{now:%Y-%m-%dT%H:%M:%SZ}</updated><link rel='alternate' href=\"https://www.gov.uk/x\"/><title>Statement on the offensive into Sudan</title><summary>{"Long enough. " * 8}</summary></entry></feed>"
        with mock.patch.object(collect, "get", return_value=mock.Mock(content=xml.encode())):
            a = collect.official()["action"][0]
        self.assertEqual((a["url"], a["text"][:12]), ("https://www.gov.uk/x", "Long enough."))
    def force(self, *n, country="Lebanon", gap=1, base=0):
        """300 quiet hours, then one reading per number in n."""
        from intel import statement
        t = NOW.replace(minute=0)
        old = {"hours": [(t - timedelta(hours=300 + len(n) - i)).isoformat() for i in range(300)], "countries": {country: {str(i): base for i in range(300) if base}}}
        recs = [one("force", {"until": (t - timedelta(hours=(len(n) - 1 - i) * gap)).isoformat(), "countries": {country: {
            "n": v, "sites": ["a.com"], "links": ["https://a.com/x"], "words": [["bekaa", 5], ["strikes", 4]], "place": ["Beirut", 33.9, 35.5]}}}, (len(n) - 1 - i) * gap) for i, v in enumerate(n)]
        return recs, mock.patch.dict(statement.FORCE_PAST, old)
    def test_fighting_anywhere_must_jump_and_hold(self):
        for n, kw, hit in (((9, 11), {}, "alert-assess-lebanon-2026-12-29"), ((0, 11), {}, None), ((5, 7), {}, None), ((9, 11), {"country": "United States"}, None),
                           ((9, 11), {"country": "Chad"}, "alert-assess-chad-2026-12-29"), ((9, 11), {"base": 4}, None), ((14, 16), {"base": 4}, "alert-assess-lebanon-2026-12-29"),
                           ((12, 12, 3, 3, 3, 9, 11), {"gap": 2}, None)):
            recs, past = self.force(*n, **kw)
            with past: self.assertEqual(self.find(recs), hit, (n, kw))
    def test_one_country_alerts_once_a_day_whatever_the_source(self):
        recs, past = self.force(9, 11)
        old = lambda k, h: {f"alert-{k}-lebanon-2026-12-29": {"at": (NOW - timedelta(hours=h)).isoformat()}}
        with past:
            self.assertIsNone(self.find(recs, old("travel", 3))); self.assertTrue(self.find(recs, {"alert-travel-cuba-2026-12-29": {"at": NOW.isoformat()}}))
    def test_force_counts_sites_not_stories(self):
        from intel import collect
        row = lambda site, link, spot="Beirut, Beyrouth, Lebanon": ("Lebanon", spot, "33.8", "35.5", site, f"https://{site}/{link}")
        got = collect.force_count([row(f"s{i}.com", "israeli-airstrikes-hit-bekaa") for i in range(9)] + [row("s1.com", "beirut-again")])["Lebanon"]
        self.assertEqual((got["n"], got["place"]), (9, None)); self.assertIn(["bekaa", 9], [[w, k + (k == 8)] for w, k in got["words"]])
        got = collect.force_count([row(f"s{i}.com", "strike-on-beirut") for i in range(9)])["Lebanon"]; self.assertEqual(got["place"][0], "Beirut, Beyrouth, Lebanon")
        self.assertEqual(collect.force_count([row("s1.com", "x")]), {})
    def test_topics(self):
        from intel import statement
        for t, k in (("offensive into Sudan from Ethiopian territory", "sudan"), ("South Sudan", "south-sudan"), ("violation of the Finnish airspace", "finland"), ("Mali", "mali"), ("Indiana", None)):
            self.assertEqual(statement.topic(t), k)
    def test_a_statement_alone_never_makes_a_piece(self):
        self.assertIsNone(self.find([said("Precision Strike on Cuba", NOW - timedelta(hours=1))]))
    def test_only_explosions_at_nuclear_test_sites_count(self):
        boom = lambda la, lo, i="us7": {"id": i, "place": "5 km W of X", "type": "explosion", "mag": 5.0, "at": NOW.isoformat(), "lat": la, "lon": lo}
        q = lambda h, *p: one("quakes", {"explosions": list(p)}, h)
        korea, mine = boom(41.3, 129.1), boom(37.1, -116.0)
        self.assertEqual(self.find([q(20), q(0, korea)]), "alert-explosion-us7-2026-12-29")
        for recs in ([q(20), q(0, mine)], [q(20, korea), q(0, korea)], [q(0, korea)]): self.assertIsNone(self.find(recs))
    def test_refuelling_planes_must_hold_for_two_readings(self):
        h = history(20)
        self.assertIsNone(self.find(h + [rec(NOW, 19)])); self.assertIsNone(self.find(history(13) + [rec(NOW - timedelta(hours=1), 19), rec(NOW, 19)]))
        self.assertEqual(self.find(h + [rec(NOW - timedelta(minutes=30), 18), rec(NOW, 19)]), "alert-tankers-caribbean-and-florida-2026-12-29")
    def test_no_more_a_day_than_allowed(self):
        old, recs = {f"alert-x{i}": {"at": (NOW - timedelta(hours=i + 1)).isoformat()} for i in range(3)}, history(20) + [rec(NOW - timedelta(minutes=30), 18), rec(NOW, 19)]
        self.assertIsNone(self.find(recs, old)); old.pop("alert-x0"); self.assertTrue(self.find(recs, old))
    def test_changes_on_official_lists(self):
        from intel import watch
        t = lambda h, level, staff="", day="2026-12-29": {"name": "Iraq", "day": day, "level": level, "staff": staff, "seen": h and (NOW - timedelta(hours=h)).isoformat()}
        f = lambda h, area="part", gone="": {"kind": "ban", "area": area, "title": "x", "seen": h and (NOW - timedelta(hours=h)).isoformat(), "gone": gone}
        ago = lambda d: (NOW - timedelta(days=d)).isoformat()
        for travel, flights, want in (({"iraq": [t("", 3), t(1, 4)]}, {}, "travel-iraq"), ({"iraq": [t("", 4), t(1, 4, "Ordered departure.")]}, {}, "travel-iraq"), ({"iraq": [t(1, 4)]}, {}, "travel-iraq"),
                                      ({"iraq": [t("", 4)]}, {}, None), ({"iraq": [t(1, 4, day="2026-08-01")]}, {}, None), ({"iraq": [t("", 4), t(1, 3)]}, {}, None), ({"iraq": [t("", 3), t(30, 4)]}, {}, None),
                                      ({}, {"A1": f(1)}, "flights-cuba"), ({}, {"A1": f(""), "A2": f(1)}, None), ({}, {"A1": f(""), "A2": f(1, "all")}, "flights-cuba"), ({}, {"A1": f("", gone=ago(90)), "A2": f(1)}, "flights-cuba"),
                                      ({}, {"A1": f("")}, None)):
            w = {"travel": travel, "flights": {"cuba": {"name": "Cuba", "notices": flights}} if flights else {}, "fleet": {}}
            with mock.patch.object(watch, "load", return_value=w): self.assertEqual(self.find([rec(NOW, 3)]), want and f"alert-{want}-2026-12-29", (travel, flights))
    def test_a_strike_goes_out_even_after_another_alert_about_that_state(self):
        from intel import forecast
        with mock.patch.object(forecast, "struck", return_value=("cuba", NOW, 16)):
            self.assertEqual(self.find([rec(NOW, 3)], {"alert-assess-cuba-2026-12-29": {"at": (NOW - timedelta(hours=2)).isoformat()}}), "alert-strike-cuba-2026-12-29")
            self.assertIsNone(self.find([rec(NOW, 3)], {"alert-strike-cuba-2026-12-28": {"at": (NOW - timedelta(hours=20)).isoformat()}}))
    def test_a_lead_many_sites_carry_is_judged_at_once(self):
        lead = lambda n, us=True: one("leads", {"stories": [{"t": "Pentagon report says China keeps some nuclear missiles ready to launch", "u": "https://a.com/1", "s": "a.com", "n": n, "us": us}], "deeds": {}})
        self.assertEqual(self.find([lead(12)]), "alert-assess-china-2026-12-29"); self.assertIsNone(self.find([lead(11)])); self.assertIsNone(self.find([lead(30, False)]))


class Desk(unittest.TestCase):
    """What the robot adds to a statement on the owner's desk (statement.py)."""
    WH = {"title": "Fact Sheet: Strike on Cuba", "url": "https://www.whitehouse.gov/x", "text": "Words of the house.", "at": NOW.isoformat(), "by": "The White House"}
    def test_a_statement_gets_its_words_and_the_news_count_and_nothing_else(self):
        from PIL import Image
        from intel import pieces, statement
        a = {"title": "Strike on Cuba", "url": "https://x", "text": "At the port.", "at": NOW.isoformat(), "by": "US Department of War"}
        e = {"src": "US Department of War, https://x", "head": "h", "chip": "c", "label": "l", "text": "t", "note": "n", "statements": [a, self.WH, self.WH], "topic": "cuba"}
        with mock.patch.object(pieces, "screenshot", return_value=[Image.new("RGB", (1080, 900), "#fff")] * 2):
            pages, credits, _ = statement.gather(e, [rec(NOW, 3)], NOW, pieces.Size(True), "")
        self.assertEqual(len(pages), 5); self.assertEqual(credits, ["Also: The White House, https://www.whitehouse.gov/x", "News count: GDELT Project, https://www.gdeltproject.org"])


class Footage(unittest.TestCase):
    A = {"id": "video:1", "title": "Navy P-8 launches (B-Roll)", "description": "A P-8 takes off from Puerto Rico.", "virin": "261222-F-ER856-1001", "date": "2026-12-21T00:00:00-05:00",
         "url": "https://www.dvidshub.net/video/1", "credit": [{"name": "A B"}], "files": [
             {"src": "https://d3.cloudfront.net/video/big.mp4", "height": 2160, "size": 9e7}, {"src": "https://d3.cloudfront.net/video/ok.mp4", "height": 1080, "size": 3e7},
             {"src": "https://d3.cloudfront.net/video/small.mp4", "height": 720, "size": 1e6}]}
    def find(self, asset, status=200, key="secret-key", region="Caribbean and Florida"):
        from datetime import date
        from intel import footage
        get = lambda u, **k: mock.Mock(status_code=status, json=lambda: {"results": asset if u.endswith("asset") else [{"id": "video:1", "title": asset["title"]}]})
        with mock.patch.dict("os.environ", {"DVIDS_KEY": key}), mock.patch.object(footage.requests, "get", get), mock.patch("builtins.print") as p:
            got = footage.find(region, date(2026, 12, 28))
        self.assertNotIn("secret-key", str(p.call_args_list)); return got
    def test_only_recent_harmless_clips_from_before_the_event(self):
        from intel import footage
        self.assertEqual(self.find(self.A)["file"], "https://d3.cloudfront.net/video/ok.mp4")
        self.assertEqual((str(footage.filmed(self.A)), footage.title(self.A)), ("2026-12-22", "Navy P-8 launches"))
        for bad in ({"title": "Lethal Kinetic Strike on a ship"}, {"description": "Crew loads munitions on an aircraft"}, {"description": "Aircraft flies wounded sailors"},
                    {"credit": "Courtesy"}, {"title": "Cooking class", "description": "Soup."}, {"virin": "261228-F-A-1"}, {"virin": "261101-F-A-1"}, {"files": self.A["files"][2:]}):
            self.assertIsNone(self.find(self.A | bad), bad)
    def test_clip_must_show_ships_or_aircraft_in_the_region(self):
        """Real clips: the first four fit, the others were picked by the first version on 30 December 2026."""
        from datetime import date
        from intel import footage
        self.assertEqual(set(footage.NEAR), set(footage.COMMAND))
        for region, title, words, ok in (
                ("Caribbean and Florida", "U.S. Army UH-60s operate in SOUTHCOM", "Two Black Hawks take off and land in the Southern Command area of responsibility.", True),
                ("Caribbean and Florida", "Navy P-8, Air Force C-130 launch out of Jos\u00e9 Aponte", "Launch from Jos\u00e9 Aponte de la Torre Airport, Puerto Rico.", True),
                ("Middle East", "USS George H.W. Bush Conducts Flight Operations", "Deployed to the U.S. 5th Fleet area of operations.", True),
                ("Taiwan and East Asia", "George Washington Conducts Flight Operations B-Roll", "Operating in the South China Sea, Dec. 2, 2026.", True),
                ("Caribbean and Florida", "Argentina - UH-60L Foreign Military Sale - Safety Checks", "Helicopters in Buenos Aires, Argentina.", False),
                ("Eastern Europe", "SETAF-AF hosts session on unmanned-system defeat during African Land Forces Colloquium 2026", "Counter-unmanned aircraft systems in Padova, Italy.", False),
                ("Northern Europe", "Panelists discuss innovation at African Land Forces Colloquium plenary", "In Padova, Italy.", False),
                ("Taiwan and East Asia", "U.S. Marines with 3D Marine Aircraft Wing and Civilians launch Typhoon 6 USV", "Off the coast of California.", False),
                ("Taiwan and East Asia", "Flight Operations Onboard USS Carl Vinson", "Routine operations in the U.S. 3rd Fleet area of operations.", False)):
            self.assertEqual(footage.usable(self.A | {"title": title, "description": words}, region, date(2026, 12, 28)), ok, title)
    def test_no_key_no_region_or_an_error_means_no_footage(self):
        self.assertIsNone(self.find(self.A, key="")); self.assertIsNone(self.find(self.A, region="Mars")); self.assertIsNone(self.find(self.A, status=403))
    def test_cut_avoids_black_and_cuts(self):
        import subprocess
        from intel import footage
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); src = t / "c.mp4"
            subprocess.run([footage.imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=640x360:r=24:d=1", "-f", "lavfi", "-i", "color=white:s=640x360:r=24:d=3",
                            "-f", "lavfi", "-i", "color=black:s=640x360:r=24:d=3", "-filter_complex", "concat=n=3", "-pix_fmt", "yuv420p", str(src)], check=True)
            self.assertTrue(1 <= footage.best(src, 2) <= 2)
            shots = footage.frames(src, 108, 124, 30, 2); self.assertGreaterEqual(len(shots), 58); self.assertEqual(footage.picture(shots[0]).size, (108, 124))
    def test_key_check_says_what_is_wrong_and_never_shows_the_key(self):
        from intel import footage
        def go(key, **get):
            with mock.patch.dict("os.environ", {"DVIDS_KEY": key}), mock.patch.object(footage.requests, "get", **get), mock.patch("builtins.print") as p:
                try:
                    footage.main(); end = ""
                except SystemExit as x:
                    end = str(x)
            self.assertNotIn("secret-key", end + str(p.call_args_list)); return end or str(p.call_args_list)
        site = lambda u, headers, **k: mock.Mock(status_code=200 if headers.get("Origin") == "https://github.com" else 403, json=lambda: {"results": []})
        self.assertIn("accepts the key", go("secret-key", side_effect=site)); no = lambda body: go("secret-key", return_value=mock.Mock(status_code=403, json=body))
        self.assertIn("does NOT look", no(lambda: {"errors": ["Unauthorized secret-key"]})); self.assertIn("Unauthorized (key)", no(lambda: {"errors": ["Unauthorized secret-key"]}))
        self.assertIn("filter in front", no(mock.Mock(side_effect=ValueError)))
        self.assertIn("missing", go(" ")); self.assertIn("Refused", no(lambda: {}))
        self.assertIn("could not be reached", go("secret-key", side_effect=footage.requests.ConnectionError("https://x?api_key=secret-key")))
        self.assertIn("accepts the key", go("secret-key", return_value=mock.Mock(status_code=200, json=lambda: {"results": []})))
    def test_only_the_library_address_is_opened(self):
        from intel import footage
        with self.assertRaises(ValueError): footage.fetch("https://evil.example/video/a.mp4", "x")


class Typing(unittest.TestCase):
    def test_letters_appear_in_place_and_the_end_is_the_plain_page(self):
        from intel import design as D, pieces as P
        body = "A longer statement that is typed out letter by letter in a reel, over several lines."
        reel, slide = P.text(P.Size(True), "s", "@x", "L", body), P.text(P.Size(False), "s", "@x", "L", body)
        self.assertEqual((reel.typed, slide.typed, P.text(P.Size(True), "s", "@x", "L", "Short.").typed), (len(body), 0, 0))
        a, b = D.canvas(900, 400), D.canvas(900, 400)
        ends = {D.write(a, (0, 0), body, 40, 800, shown=n) for n in range(len(body) + 1)}; self.assertEqual(ends, {D.write(b, (0, 0), body, 40, 800)})
        self.assertNotEqual(reel(.5, 0).tobytes(), reel(1, 0).tobytes()); self.assertGreaterEqual(P.seconds(reel) - P.building(reel), 1.7)
    def test_sound_is_silence_except_typing_and_page_changes(self):
        import wave
        import numpy as np
        from intel import sounds
        with tempfile.TemporaryDirectory() as t:
            sounds.track(Path(t) / "a.wav", 10, [0, 5], [(1, 2)])
            with wave.open(str(Path(t) / "a.wav")) as f:
                a = np.abs(np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(int))
        loud = lambda x, y: a[int(x * sounds.SR):int(y * sounds.SR)].max()
        self.assertEqual((loud(0, .99), loud(3.2, 4.7), loud(5.4, 10)), (0, 0, 0)); self.assertGreater(loud(1, 3), 2000); self.assertGreater(loud(4.8, 5.1), 2000)
        self.assertLess(a.max(), 32000)
    def test_no_piece_ends_with_what_it_does_not_tell(self):
        from intel import pieces, statement
        e = {"src": "s", "head": "h", "chip": "c", "label": "l", "text": "t", "note": "n"}
        for reel in (True, False):
            with mock.patch.object(pieces, "points", return_value="end") as p:
                self.assertEqual(len(statement.gather(e, [], NOW, pieces.Size(reel), "@x")[0]), 2); p.assert_not_called()


class Run(unittest.TestCase):
    CFG = {"live": True, "autopost": True, "handle": "@x", "timezone": "Asia/Kolkata", "post_at": ["19:30"], "alerts_a_day": 3, "api_version": "v"}

    def go(self, times, queue=(), formats=None, live=True, fail=False, caption=GOOD, old=None, autopost=True, recs=(), post_at=("19:30",)):
        """Run once per (day, hour); return the names published, in order."""
        from intel import run, auto
        names = []
        def pub(folder, name, cfg, in_repo):
            if fail:
                raise RuntimeError("no")
            names.append(name); return "9"
        def hand(folder, name, urgent=False):
            if fail:
                raise RuntimeError("no")
            names.append("zip:" + name); return {"zip": "u", "kind": "reel", "first": "x"}
        def maker(f, text):
            def m(folder, now, state, handle):
                if text is None:
                    raise auto.Skip("no data")
                if text == "crash":
                    raise KeyError("x")
                fill(folder, text); return f"{f}-{now:%Y-%m-%d}"
            return m
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for q in queue:
                (t / "q" / q).mkdir(parents=True); fill(t / "q" / q, caption)
            if old:
                (t / "s.json").write_text(json.dumps(old))
            with mock.patch.object(run.collect, "run", return_value={}), mock.patch.object(run.collect, "save"), \
                    mock.patch.object(run, "STATE", t / "s.json"), mock.patch.object(run, "QUEUE", t / "q"), \
                    mock.patch.object(run.track, "FILE", t / "r.json"), mock.patch.object(run, "client"), mock.patch.object(run, "upkeep"), \
                    mock.patch.object(run.track, "update", return_value=0), \
                    mock.patch.dict(auto.MAKERS, {f: maker(f, x) for f, x in (formats or {}).items()}, clear=True), \
                    mock.patch.object(run, "publish", pub), mock.patch.object(run.deliver, "deliver", hand), \
                    mock.patch.object(run.track, "find", return_value=False), mock.patch.object(run.analyse, "load", return_value=recs), mock.patch.object(run, "tell") as tell, mock.patch("builtins.print"):
                for d, h in times:
                    try:
                        run.main(self.CFG | {"live": live, "autopost": autopost, "post_at": post_at}, datetime(2026, 12, d, h, 35, tzinfo=run.ZoneInfo("Asia/Kolkata")))
                    except SystemExit:
                        names.append("failed")
                self.told = tell.call_count
        return names
    def test_off_never_posts(self): self.assertEqual(self.go([(29, 20)], ["a"], live=False), [])
    def test_first_now_then_one_a_day_in_order(self):
        self.assertEqual(self.go([(29, 15), (29, 20), (30, 10), (30, 19), (30, 20), (31, 21)], ["b", "a", "c"]), ["a", "b", "c"])
    def test_one_piece_from_each_time(self):
        three, old = ("07:30", "13:30", "19:30"), {"posted": {"a": "77"}, "tries": {}, "last_day": "2026-12-29"}
        go = lambda times, **k: self.go(times, list("abcdefg"), old=old, post_at=three, **k)
        self.assertEqual(go([(29, 20), (30, 6), (30, 7), (30, 8), (30, 13), (30, 18), (30, 19), (30, 23), (31, 2), (31, 7)]), ["b", "c", "d", "e"])  # an old state file: nothing more that day
        self.assertEqual(go([(30, 14), (30, 15), (30, 20)]), ["b", "c"])  # a missed time is not made up for
    def test_cloudy_places_never_block_the_others(self):
        from intel import auto, satellite as S
        asked, clear = [], S.box(*(auto.PLACES[-1][k] for k in ("lat", "lon", "km")), 1920 / 1080)
        with mock.patch.object(S, "newest_clear", side_effect=lambda b, *_: asked.append(b) or (b == clear and {"at": "2026-12-01T00:00", "url": "u"} or None)), \
                mock.patch.object(S, "picture", side_effect=KeyError("reached")), self.assertRaises(KeyError):
            auto.satellite(Path("."), NOW, {"posted": {}}, "")
        self.assertIn(clear, asked)
    def test_forecasts_first_then_turns_then_one_satellite(self):
        n = self.go([(27, 20), (28, 20), (29, 20), (30, 20)], ["a"], {"arms": GOOD, "study": GOOD, "satellite": GOOD})
        self.assertEqual(n[0], "a"); self.assertNotEqual(n[1][:4], n[2][:4]); self.assertNotEqual(n[2][:4], n[3][:4]); self.assertNotIn("sate", [x[:4] for x in n])
        self.assertEqual(self.go([(29, 20), (30, 20)], formats={"arms": GOOD, "outlook": GOOD, "satellite": GOOD}), ["outlook-2026-12-29", "outlook-2026-12-30"])
        self.assertEqual(self.go([(29, 20)], formats={"arms": None, "satellite": GOOD}), ["satellite-2026-12-29"])
    def test_skips_missing_and_broken_formats(self):
        self.assertEqual(self.go([(29, 20)], formats={"study": None, "arms": "crash", "satellite": GOOD}), ["satellite-2026-12-29"])
    def test_rule_breaking_post_never_goes_out(self):
        self.assertEqual(self.go([(29, 20)], formats={"study": GOOD + " A strike is imminent."}), [])
    def test_a_question_to_the_viewer_never_goes_out(self):
        self.assertEqual(self.go([(29, 20)], formats={"study": GOOD + " Do you agree?"}), [])
    def test_nothing_good_posts_nothing(self): self.assertEqual(self.go([(29, 20)], formats={"study": None}), [])
    def test_gives_up_after_three_tries(self):
        self.assertEqual(self.go([(29, h) for h in (15, 16, 17, 18, 19)], ["a"], fail=True), ["failed"] * 3)
        self.assertEqual(self.told, 3)
    def test_zip_mode_never_posts_and_starts_with_the_reel_already_up(self):
        old = {"posted": {"a": "77"}, "tries": {}, "last_day": "2026-12-29"}
        n = self.go([(29, 21), (29, 22), (30, 10), (30, 20), (31, 20)], ["a", "b"], {"study": GOOD}, old=old, autopost=False)
        self.assertEqual(n, ["zip:a", "zip:b", "zip:study-2026-12-31"])
    def test_autopost_is_off_unless_asked_for(self):
        from intel import run
        self.assertFalse(run.CFG["autopost"]); self.assertFalse(run.done({"id": "1"}, {}))
    def alarm(self, text, thin=()):
        """Two events are there; the pieces about those in `thin` cannot be made."""
        from intel import alert, auto
        def find(recs, state, now, a_day):
            return next(((n, n) for n in ("alert-one", "alert-two") if n not in state["posted"] and state["tries"].get(n, 0) < 3), None)
        def build(e, state, now, folder, handle):
            if e in thin:
                raise auto.Skip("too little")
            fill(folder, text)
        return mock.patch.multiple(alert, find=find, build=build)
    def test_alerts_go_out_at_once_beside_the_daily_piece(self):
        old = {"posted": {"a": {"at": "2026-12-29T15:00:00+00:00", "zip": "u"}}, "tries": {}, "last_day": "2026-12-29 19:30"}
        with self.alarm(GOOD):
            n = self.go([(30, 10), (30, 11), (30, 20)], formats={"study": GOOD}, old=old, autopost=False)
            self.assertEqual(n, ["zip:alert-one", "zip:alert-two", "zip:study-2026-12-30"])
            n = self.go([(30, 10), (30, 11), (30, 12)], old=old, autopost=False, fail=True); self.assertEqual((n, self.told), ([], 3))
    def test_a_thin_event_makes_room_for_the_next_and_is_not_tried_again(self):
        with self.alarm(GOOD, thin=("alert-one",)):
            self.assertEqual(self.go([(30, 10), (30, 11)], old={"posted": {"a": "77"}, "last_day": "2026-12-30"}, autopost=False), ["zip:alert-two"]); self.assertEqual(self.told, 0)
    def test_alert_breaking_the_rules_is_held_back(self):
        with self.alarm(GOOD + " A strike is imminent.", thin=("alert-two",)):
            self.assertEqual(self.go([(30, 10), (30, 11)], old={"posted": {"a": "77"}, "last_day": "2026-12-30"}), []); self.assertEqual(self.told, 1)
    def test_a_failing_alert_is_tried_three_times_and_told_once(self):
        from intel import alert
        with self.alarm(GOOD, thin=("alert-two",)), mock.patch.object(alert, "build", side_effect=RuntimeError("the desk answered 503")) as b:
            self.assertEqual(self.go([(30, 10), (30, 11), (30, 12), (30, 13)], old={"posted": {"a": "77"}, "last_day": "2026-12-30"}, autopost=False), [])
            self.assertEqual(b.call_count, 6); self.assertEqual(self.told, 2)  # two events, each given up once
    def test_broken_alert_does_not_stop_the_daily_piece(self):
        with mock.patch("intel.alert.find", side_effect=KeyError("x")):
            self.assertEqual(self.go([(29, 20)], formats={"study": GOOD}), ["study-2026-12-29"])
    def test_the_diary_says_why_and_never_holds_a_secret(self):
        from intel import auto, run
        st = {}
        with mock.patch.dict("os.environ", {"NTFY_TOPIC": "secret-topic"}):
            run.note(st, "sent to ntfy.sh/secret-topic"); self.assertNotIn("secret-topic", st["log"][0]["text"])
            self.assertEqual(run.why(ValueError("https://desk/secret")), "ValueError"); self.assertEqual(run.why(auto.Skip("no new lead")), "no new lead")
            for i in range(99):
                run.note(st, str(i))
        self.assertEqual((len(st["log"]), st["log"][-1]["text"]), (60, "98"))
    def test_the_state_tells_what_comes_next_and_what_was_passed_over(self):
        from intel import run
        seen, real = [], run.hand_over
        def spy(name, folder, queued, state, *a, **k):
            ok = real(name, folder, queued, state, *a, **k); seen.append(state); return ok
        with mock.patch.object(run, "hand_over", spy):
            self.go([(29, 20)], ["a", "b"], {"study": GOOD}); self.go([(29, 20)], formats={"study": None, "arms": "crash", "satellite": GOOD})
        self.assertEqual((seen[0]["ahead"]["queue"], seen[0]["ahead"]["due"], seen[0]["ahead"]["order"]), (["b"], None, ["study"]))
        told = " ".join(x["text"] for x in seen[1]["log"])
        self.assertIn("study: no data", told); self.assertIn("arms broke: KeyError", told); self.assertIn("Published satellite-2026-12-29", told)
    def test_reads_state_from_first_version(self):
        self.assertEqual(self.go([(29, 21), (30, 20)], ["a", "b"], old={"posted": {"a": "77"}, "tries": {}, "last_day": "2026-12-29"}), ["b"])

    def test_queue_carousel_uses_public_links_in_order(self):
        from intel import run
        env = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "IGAAx", "GITHUB_REPOSITORY": "o/r", "GITHUB_SHA": "abc"}
        with mock.patch.dict("os.environ", env), mock.patch.object(Instagram, "post_carousel", return_value="9") as p:
            run.publish(run.QUEUE / "03-pizza-carousel", "03-pizza-carousel", self.CFG, True)
        self.assertEqual(p.call_args[0][0][0], "https://raw.githubusercontent.com/o/r/abc/queue/03-pizza-carousel/slide-1.jpg")
        self.assertEqual(len(p.call_args[0][0]), 6)
    def test_a_quiz_is_held_back(self):
        from intel import check, design, desk
        im = design.canvas(1080, 1920); design.SAID.clear()
        with tempfile.TemporaryDirectory() as t:
            for words, ok in (("What changed?", False), ("Tell us in the comments.", False), ("Can you spot it?", False), ("Guess where this is.", False), ("What\u2019s different here?", False),
                              ("Which port is this?", False), ("Do you know this place?", False), ("Spot the difference", False),
                              ("The ceasefire changed in April.", True), ("Your view is welcome in the comments.", True), ("Do you agree with the minister?", True),
                              ("Our allies tell us the strait is open. We do not guess.", True), ("The minister said what has changed since May.", True), ("As you can see, it is over.", True)):
                fill(Path(t), GOOD + "\n\n" + words)
                self.assertEqual(not check.problems(Path(t)), ok, words)
                self.assertEqual(desk.problems(Path(t), False), [], words)  # the owner's own pieces may ask
                fill(Path(t), GOOD)
                for draw in (lambda: design.write(im, (90, 390), words, 60, 860), lambda: design.chip(im, (90, 290), words, 34)):
                    draw(); self.assertEqual(not check.problems(Path(t)), ok, "on the screen: " + words)
                    self.assertEqual(check.problems(Path(t)), [])  # and it does not stick to the next piece
    def test_every_queued_piece_passes_the_gate(self):
        from intel import check, run
        for d in run.QUEUE.iterdir():
            self.assertEqual(check.problems(d), [], d.name)


class Deliver(unittest.TestCase):
    def test_zip_has_the_caption_and_one_reel_with_sound(self):
        import subprocess, zipfile
        from intel import check, deliver, run
        with tempfile.TemporaryDirectory() as t:
            with zipfile.ZipFile(deliver.pack(run.QUEUE / "01-pizza-reel", "r", t)) as z:
                self.assertEqual(sorted(z.namelist()), ["caption.txt", "reel.mp4"]); z.extractall(t)
            look = lambda f: subprocess.run([check.imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(Path(t) / f)], capture_output=True, text=True).stderr
            self.assertIn("Audio:", look("reel.mp4"))
            with zipfile.ZipFile(deliver.pack(run.QUEUE / "03-pizza-carousel", "s", t)) as z:
                self.assertEqual(sorted(z.namelist()), ["caption.txt"] + [f"slide-{i}.jpg" for i in range(1, 7)])
    def test_low_quality_reels_are_refused(self):
        import subprocess
        from intel import check, deliver, run
        self.assertEqual(check.quality(run.QUEUE / "01-pizza-reel" / "reel.mp4"), (1080, 30))
        for size, fps, ok in (("720x1280", 30, True), ("540x960", 30, False), ("1080x1920", 24, False)):
            with tempfile.TemporaryDirectory() as t:
                (Path(t) / "caption.txt").write_text(GOOD)
                subprocess.run([check.imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r={fps}:d=1",
                                "-pix_fmt", "yuv420p", str(Path(t) / "reel.mp4")], check=True)
                self.assertEqual(any("quality" in p for p in check.problems(Path(t))), not ok, size)
    def test_alert_carries_link_and_caption_and_failure_is_loud(self):
        from intel import deliver
        with mock.patch.dict("os.environ", {"NTFY_TOPIC": "t"}), mock.patch.object(deliver.requests, "post") as p:
            deliver.alert("reel", "Hello \u2191 " * 900, "https://x/a.zip")
            self.assertEqual(p.call_args[1]["headers"]["Click"], "https://x/a.zip"); self.assertIn(b"Hello", p.call_args[1]["data"])
            self.assertLess(len(p.call_args[1]["data"]), 4096); self.assertEqual(p.call_args[1]["headers"]["Priority"], "default")
            deliver.alert("carousel", "x", "u", urgent=True); self.assertEqual(p.call_args[1]["headers"]["Priority"], "high")
            p.return_value.raise_for_status.side_effect = RuntimeError("down")
            with self.assertRaises(RuntimeError):
                deliver.alert("reel", "x", "u")
    def test_finds_the_piece_the_owner_posted(self):
        from intel import track
        ig = mock.Mock(spec=Instagram("5", "IGAAx", "v")); ig.uid = "5"; ig._call.return_value = {"data": [
            {"id": "9", "media_type": "CAROUSEL_ALBUM", "caption": "Same line\nrest", "timestamp": "2026-12-30T15:00:00+0000"},
            {"id": "8", "media_type": "VIDEO", "caption": "Same line\n\nmy own text", "timestamp": "2026-12-30T14:00:00+0000"}]}
        st = {"posted": {"r": {"at": "x", "id": "1", "first": "Same line", "kind": "reel"}, "o": {"at": "x", "first": "Other", "kind": "reel"}}}
        self.assertTrue(track.find(ig, st)); self.assertEqual(st["posted"]["r"]["id"], "8"); self.assertNotIn("id", st["posted"]["o"])
        self.assertFalse(track.find(ig, st))
        self.assertEqual(ig._call.call_args[0], ("GET", "5/media")); calls = ig._call.call_count
        with tempfile.TemporaryDirectory() as t, mock.patch.object(track, "FILE", Path(t) / "r.json"):
            self.assertEqual(track.update(ig, {"posted": {"o": st["posted"]["o"]}}, NOW), 0)
        self.assertEqual(ig._call.call_count, calls)


class Satellite(unittest.TestCase):
    def test_makes_a_complete_post_and_moves_to_a_new_place(self):
        from PIL import Image
        from intel import auto, check, design, pieces, satellite
        def clear(b, start, end, **k): return {"id": self.grid(b[0]), "at": "2026-12-25T07:01", "url": "u"}
        pic = lambda p, b, w, h: Image.effect_noise((w, h), 90).point(lambda v: max(v, 1)).convert("RGB")  # never pure black, which means missing ground
        with tempfile.TemporaryDirectory() as t, mock.patch.object(satellite, "newest_clear", clear), mock.patch.object(satellite, "picture", pic), \
                mock.patch.object(pieces, "seconds", return_value=1), mock.patch.object(design, "write", side_effect=design.write) as said:
            t = Path(t); st = {"posted": {}}
            a = auto.satellite(t, NOW, st, "@x"); self.assertEqual(check.problems(t), []); self.assertTrue((t / "reel.mp4").exists())
            cap, page, p = (t / "caption.txt").read_text("utf8"), " ".join({c.args[2] for c in said.call_args_list}), auto.PLACES[0]
            for x in (p["name"], *(f for f, _ in p["facts"])):
                self.assertIn(x, cap); self.assertIn(x, page)
            self.assertNotIn("?", cap + page)  # it informs and never asks
            st["posted"][a] = {"id": "1", "at": NOW.isoformat()}
            b = auto.satellite(t, NOW + timedelta(days=1), st, "@x")
        self.assertNotEqual(a.split("-")[1], b.split("-")[1])
    def grid(self, lon): return f"X_{int((lon + 180) // 6) + 1}N"
    def test_every_place_has_dated_facts_with_a_source(self):
        from intel import auto
        for p in auto.PLACES:
            self.assertLessEqual(len(p["where"]), 42, p["id"])  # one line under the name
            self.assertEqual(len(p["facts"]), 3, p["id"]); self.assertLessEqual(len("Sources: " + auto.sources(p)), 57, p["id"])  # one line at the foot of the page
            for t, by in p["facts"]:
                self.assertTrue(by and t.endswith(".") and "?" not in t, t)
                if re.search(r"\d%|million|containers|struck", t):  # what changes with time carries its year, here or in the sentence before it
                    self.assertRegex(t, r"\b20\d\d\b")
    def test_labels_stand_clear(self):
        """On the picture, inside what Instagram leaves free, and never over each other or the date."""
        from types import SimpleNamespace
        from intel import auto, pieces as P, satellite as S
        R = P.Size(True); wide = lambda kind, size: SimpleNamespace(getlength=lambda t: len(t) * size * .602)  # the letters on GitHub, wider than on this PC
        for p in auto.PLACES:
            at = S.spots({"id": self.grid(p["lon"])}, S.box(p["lat"], p["lon"], p["km"], R.H / R.W), [m[1:] for m in p["marks"]])
            taken = [(90, 290, 474, 352)]
            for (t, *_), (x, y) in zip(p["marks"], at):
                with mock.patch.object(P.D, "font", wide):
                    _, x, y, box = P.label(R, t, x * 1242 - 81, y * 2208 - 144)
                self.assertTrue(box[0] >= 40 and box[2] <= 1040 and 40 <= x <= 1040 and box[1] >= 290 and y <= 1344 and box[3] <= 1440, (p["id"], t, x, y, box))  # the spot on visible ground, the name above the source line
                for b in (box, (x - 13, y - 13, x + 13, y + 13)):
                    for q in taken:
                        self.assertFalse(b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3], (p["id"], t))
                taken += [box, (x - 13, y - 13, x + 13, y + 13)]
    def test_spots_follow_the_map(self):
        from intel import satellite as S
        for lat, lon, grid in ((27.14, 56.205, "S2B_40RDR_1"), (-33.0, -71.6, "S2A_19HBD_1")):  # north and south of the equator
            b = S.box(lat, lon, 9, 16 / 9); (x, y), (left, top) = S.spots({"id": grid}, b, [(lat, lon), (b[3], b[0])])
            self.assertAlmostEqual(x, .5, 2); self.assertAlmostEqual(y, .5, 2); self.assertLess(max(left, top), .06)
    def test_missing_ground_is_never_posted(self):
        import numpy as np
        from PIL import Image
        from intel import auto, satellite as S
        x = {"id": "x", "properties": {"datetime": "2026-12-05T07:02:03Z"}, "assets": {"scl": {"href": ""}, "visual": {"href": ""}}}
        with mock.patch.object(S, "_read", return_value=np.array([[[1, 1, 6, 6]]])):
            self.assertEqual(S.clear([S._look(x, None)]), [])
        im = Image.new("RGB", (1080, 1350), "#357"); im.paste((0, 0, 0), (0, 0, 500, 500))
        with mock.patch.object(S, "newest_clear", lambda b, s, e, **k: {"id": self.grid(b[0]), "at": e + "T10:00"}), \
                mock.patch.object(S, "picture", return_value=im), self.assertRaises(auto.Skip):
            auto.satellite(Path("."), NOW, {"posted": {}}, "@x")
    def test_no_clear_pictures_means_skip(self):
        from intel import auto, satellite
        with mock.patch.object(satellite, "newest_clear", return_value=None), self.assertRaises(auto.Skip):
            auto.satellite(Path("."), NOW, {"posted": {}}, "@x")


class Track(unittest.TestCase):
    def test_update_reads_once_a_day_and_never_stores_failures(self):
        from intel import track
        ig = mock.Mock(); ig._call.side_effect = [{"data": [{"name": "reach", "values": [{"value": 90}]}]}, PublishError("no permission"), PublishError("gone")]
        old = lambda h: {"id": "1", "at": (NOW - timedelta(hours=h)).isoformat()}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(track, "FILE", Path(t) / "r.json"):
            bad = track.update(ig, {"posted": {"news-a": old(30), "satellite-b": old(40), "news-new": old(2), "news-old": old(24 * 20)}}, NOW)
            res = track.load(); track.update(ig, {"posted": {"news-a": old(30)}}, NOW)
        self.assertEqual((bad, list(res), res["news-a"]["reach"], ig._call.call_count), (1, ["news-a"], 90, 3))
    def test_without_permission_likes_and_comments_are_used(self):
        from intel import track
        ig = mock.Mock(); ig._call.side_effect = [PublishError("no permission"), {"like_count": 7, "comments_count": 2, "id": "1"}]
        self.assertEqual(track.read(ig, "1"), {"likes": 7, "comments": 2})
        res = {"a": {"format": "news", "likes": 7, "comments": 2, "read_at": NOW.isoformat()}}
        self.assertEqual(track.score(res), {"news": 11}); self.assertEqual(track.report(res, NOW), "a: likes 7, comments 2")
    def test_best_format_wins_most_days(self):
        from intel import track
        res = {"n": {"format": "news", "reach": 100, "shares": 1, "saved": 0}, "s": {"format": "satellite", "reach": 100, "shares": 9, "saved": 3}}
        st = {"posted": {"satellite-x": {"at": "2026-12-20"}, "news-x": {"at": "2026-12-10"}, "board-x": {"at": "2026-12-28"}}}
        first = [track.order(["news", "satellite", "board"], st, res, NOW + timedelta(days=i))[0] for i in range(100)]
        self.assertTrue(55 <= first.count("satellite") <= 85); self.assertNotIn("board", first)


class Events(unittest.TestCase):
    def test_window_and_chance(self):
        from datetime import date as D
        from intel.events import compare
        r = compare([D(2026, 1, 5)], [{"date": "2026-01-07", "name": "a"}, {"date": "2026-01-08", "name": "b"},
                                      {"date": "2026-01-04", "name": "c"}], D(2026, 1, 1), D(2026, 1, 12))
        self.assertEqual((r["hits"], r["of"], r["chance"]), (1, 3, 0.3))


class Ships(unittest.TestCase):
    def test_counts_only_fresh_moving_tankers(self):
        import time
        from intel import collect
        now = time.time() * 1000
        pos = [(1, 12, 0), (2, 0, 0), (3, 12, 9e6), (4, 12, 0), (5, 102.3, 0)]  # id, speed, age in ms
        loc = {"features": [{"properties": {"mmsi": i, "sog": s, "timestampExternal": now - a}} for i, s, a in pos]}
        ves = [{"mmsi": i, "shipType": 70 if i == 4 else 80} for i in range(1, 6)]
        get = lambda u, **k: mock.Mock(json=lambda: loc if u.endswith("locations") else ves)
        with mock.patch.object(collect.requests, "get", get):
            self.assertEqual(collect.ships(), {"seen": 4, "moving": 2, "tankers_moving": 1, "tankers_stopped": 2})


class Carousel(unittest.TestCase):
    def test_order_and_types(self):
        ig, calls = Instagram("1", "IGAAx", "v23.0"), []
        def call(m, path, **k):
            calls.append((path, k)); return {"id": f"c{len(calls)}", "status_code": "FINISHED"}
        with mock.patch.object(ig, "_call", call):
            ig.post_carousel(["a.jpg", "b.mp4"], "cap")
        made = [k for p, k in calls if p == "1/media"]
        self.assertIn("image_url", made[0]); self.assertEqual(made[1]["media_type"], "VIDEO")
        self.assertEqual(made[2]["children"], "c1,c2"); self.assertEqual(calls[-1][0], "1/media_publish")
    def test_needs_two(self):
        with self.assertRaises(PublishError): Instagram("1", "IGAAx", "v23.0").post_carousel(["a.jpg"], "")


if __name__ == "__main__":
    unittest.main()
