import json, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from autopost.instagram import Instagram, PublishError
from intel import analyse, post_daily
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
    s = {"aircraft": {"status": "ok", "data": {"regions": reg}} if ok else {"status": "no reading"},
         "advisories": {"status": "ok", "data": {"level4": ["x"] * 24}}}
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
    def test_not_ready_without_baseline(self): self.assertFalse(analyse.ready(analyse.judge([rec(NOW, 3)], NOW)))
    def test_never_says_quiet_without_baseline(self):
        self.assertNotIn("unusual", post_daily.headline(analyse.judge([rec(NOW, 3)], NOW)))
    def test_post_builds(self):
        res = analyse.judge(history(20) + [rec(NOW, 19)], NOW)
        self.assertTrue(analyse.ready(res))
        with tempfile.TemporaryDirectory() as t:
            p, cap = post_daily.build(res, NOW, Path(t), "@x")
            self.assertEqual(len(p), 3); self.assertIn("above normal", cap); self.assertLessEqual(cap.count("#"), 5)


class Run(unittest.TestCase):
    CFG = {"live": True, "handle": "@x", "timezone": "Asia/Kolkata", "post_at": "19:30", "api_version": "v"}

    def go(self, times, queue=(), formats=None, live=True, fail=False, caption=GOOD, old=None):
        """Run once per (day, hour); return the names published, in order."""
        from intel import run, auto
        names = []
        def pub(folder, name, cfg, in_repo):
            if fail:
                raise RuntimeError("no")
            names.append(name); return "9"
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
                    mock.patch.object(run.track, "FILE", t / "r.json"), mock.patch.object(run, "client"), \
                    mock.patch.object(run.track, "update", return_value=0), \
                    mock.patch.dict(auto.MAKERS, {f: maker(f, x) for f, x in (formats or {}).items()}, clear=True), \
                    mock.patch.object(run, "publish", pub), mock.patch.object(run, "tell") as tell, mock.patch("builtins.print"):
                for d, h in times:
                    try:
                        run.main(self.CFG | {"live": live}, datetime(2026, 12, d, h, 35, tzinfo=run.ZoneInfo("Asia/Kolkata")))
                    except SystemExit:
                        names.append("failed")
                self.told = tell.call_count
        return names
    def test_off_never_posts(self): self.assertEqual(self.go([(29, 20)], ["a"], live=False), [])
    def test_first_now_then_one_a_day_in_order(self):
        self.assertEqual(self.go([(29, 15), (29, 20), (30, 10), (30, 19), (30, 20), (31, 21)], ["b", "a", "c"]), ["a", "b", "c"])
    def test_robot_takes_over_and_alternates(self):
        n = self.go([(28, 20), (29, 20), (30, 20), (31, 20)], ["a"], {"news": GOOD, "satellite": GOOD})
        self.assertEqual(n[0], "a"); self.assertNotEqual(n[1][:4], n[2][:4]); self.assertNotEqual(n[2][:4], n[3][:4])
    def test_skips_missing_and_broken_formats(self):
        self.assertEqual(self.go([(29, 20)], formats={"board": None, "news": "crash", "satellite": GOOD}), ["satellite-2026-12-29"])
    def test_rule_breaking_post_never_goes_out(self):
        self.assertEqual(self.go([(29, 20)], formats={"news": GOOD + " A strike is imminent."}), [])
    def test_nothing_good_posts_nothing(self): self.assertEqual(self.go([(29, 20)], formats={"news": None}), [])
    def test_gives_up_after_three_tries(self):
        self.assertEqual(self.go([(29, h) for h in (15, 16, 17, 18, 19)], ["a"], fail=True), ["failed"] * 3)
        self.assertEqual(self.told, 3)
    def test_reads_state_from_first_version(self):
        self.assertEqual(self.go([(29, 21), (30, 20)], ["a", "b"], old={"posted": {"a": "77"}, "tries": {}, "last_day": "2026-12-29"}), ["b"])

    def test_queue_carousel_uses_public_links_in_order(self):
        from intel import run
        env = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "IGAAx", "GITHUB_REPOSITORY": "o/r", "GITHUB_SHA": "abc"}
        with mock.patch.dict("os.environ", env), mock.patch.object(Instagram, "post_carousel", return_value="9") as p:
            run.publish(run.QUEUE / "02-havana-satellite", "02-havana-satellite", self.CFG, True)
        self.assertEqual(p.call_args[0][0][0], "https://raw.githubusercontent.com/o/r/abc/queue/02-havana-satellite/slide-1.jpg")
        self.assertEqual(len(p.call_args[0][0]), 3)
    def test_every_queued_piece_passes_the_gate(self):
        from intel import check, run
        for d in run.QUEUE.iterdir():
            self.assertEqual(check.problems(d), [], d.name)


class Satellite(unittest.TestCase):
    def test_makes_a_complete_post_and_moves_to_a_new_place(self):
        from PIL import Image
        from intel import auto, check, satellite
        def clear(b, start, end, **k): return {"at": "2026-12-25T07:01" if end > "2026-12-20" else "2026-11-28T07:02", "url": "u"}
        pic = lambda p, b, w, h: Image.new("RGB", (w, h), "#357")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(satellite, "newest_clear", clear), \
                mock.patch.object(satellite, "picture", pic):
            t = Path(t); st = {"posted": {}}
            a = auto.satellite(t, NOW, st, "@x"); self.assertEqual(check.problems(t), [])
            self.assertIn("27 days earlier", (t / "caption.txt").read_text("utf8"))
            st["posted"][a] = {"id": "1", "at": NOW.isoformat()}
            b = auto.satellite(t, NOW + timedelta(days=1), st, "@x")
        self.assertNotEqual(a.split("-")[1], b.split("-")[1])
    def test_missing_ground_is_never_posted(self):
        import numpy as np
        from PIL import Image
        from intel import auto, satellite as S
        x = {"id": "x", "properties": {"datetime": "2026-12-05T07:02:03Z"}, "assets": {"scl": {"href": ""}, "visual": {"href": ""}}}
        with mock.patch.object(S, "_read", return_value=np.array([[[1, 1, 6, 6]]])):
            self.assertEqual(S.clear([S._look(x, None)]), [])
        im = Image.new("RGB", (1080, 1350), "#357"); im.paste((0, 0, 0), (0, 0, 500, 500))
        with mock.patch.object(S, "newest_clear", lambda b, s, e, **k: {"at": e + "T10:00"}), \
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
