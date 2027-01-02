"""Pictures of an event: where it was, what may be used, and what happens when nothing can be had. No test touches the network."""
import io, json, tempfile, unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from intel import check, deliver, design, footage, pieces as P, run, scene, unit

NOW = datetime(2027, 1, 9, 12, tzinfo=timezone.utc)
DAY = date(2027, 1, 8)
SPOT = {"name": "Mashhad", "lat": 36.3, "lon": 59.6}


def force(*links, hours=1, name="Tehran, Tehran, Iran"):
    return {"at": (NOW - timedelta(hours=hours)).isoformat(), "signals": {"force": {"status": "ok", "data": {"until": "", "countries": {"Iran": {"n": 30, "links": [f"https://a.com/{x}" for x in links], "place": [name, 35.7, 51.5]}}}}}}


def jpeg(w=1600, h=900):
    b = io.BytesIO(); Image.fromarray(np.random.default_rng(1).integers(30, 220, (h, w, 3), "uint8")).save(b, "JPEG"); return b.getvalue()


def file(title="File:Smoke over Mashhad after air strike.jpg", made="2027-01-08 14:00:00", licence="CC BY 4.0", by="<a href='x'>A. Person</a>", text="Smoke after an air strike in Mashhad", **k):
    return {"title": title, "index": 1, "imageinfo": [{"mime": "image/jpeg", "width": 3000, "height": 2000, "size": 2_000_000, "url": "https://upload.wikimedia.org/a.jpg", "thumburl": "https://upload.wikimedia.org/t.jpg",
            "descriptionurl": "https://commons.wikimedia.org/wiki/A", "extmetadata": {"DateTimeOriginal": {"value": made}, "LicenseShortName": {"value": licence}, "Artist": {"value": by}, "ImageDescription": {"value": text}}} | k]}


class Where(unittest.TestCase):
    def find(self, *recs, c="iran"): return scene.place(c, recs, NOW - timedelta(hours=2), NOW)
    def test_links_must_say_it_happened_there(self):
        good = "explosions-in-tehran-and-mashhad", "blasts-rock-tehran-overnight"
        self.assertEqual(self.find(force(*good))["name"], "Tehran"); self.assertIsNone(self.find(force(*good), c="iraq"))
        for bad in (("iran-tehran-fires-missiles", "strikes-on-iran-tehran-fires-missiles", "trump-warns-tehran"), ("explosions-in-tehran-and-mashhad", "explosions-in-tehran-and-mashhad"), ("in-tehrangeles", "on-tehranis")):
            self.assertIsNone(self.find(force(*bad)), bad)
    def test_only_readings_around_the_event(self):
        self.assertIsNone(self.find(force("strike-in-tehran", "blast-hits-tehran", hours=40)))
    def test_a_country_is_no_town(self): self.assertIsNone(self.find(force("strike-in-iran", "attack-on-iran", name="Iran, Iran (general), Iran")))


class Free(unittest.TestCase):
    def ok(self, x, used=()): return scene.free(x, "Mashhad", DAY, NOW, used)
    def test_a_free_dated_photo_of_the_place_passes(self):
        got = self.ok(file()); self.assertEqual((got["by"], got["made"], got["kind"]), ("A. Person", DAY, "photo"))
        self.assertTrue(self.ok(file(licence="Public domain"))); self.assertTrue(self.ok(file(made='<time datetime="2027-01-09">9 January 2027</time>')))
    def test_everything_else_is_left_out(self):
        for why, x in {"before": file(made="2026-06-20"), "no date": file(made="unknown"), "tomorrow": file(made="2027-01-12"), "share alike": file(licence="CC BY-SA 4.0"), "not commercial": file(licence="CC BY-NC 4.0"), "no licence": file(licence=""),
                       "no author": file(by=""), "small": file(width=500), "elsewhere": file(title="File:Air strike.jpg", text="Air strike in Basra"), "nothing happened": file(title="File:Mashhad.jpg", text="Mashhad at noon"),
                       "hurt": file(text="Wounded man after air strike in Mashhad"), "protest": file(text="Protest in Berlin against the attack on Mashhad"), "generated": file(text="AI-generated picture of an attack on Mashhad"), "drawing": file(mime="image/svg+xml")}.items():
            self.assertIsNone(self.ok(x), why)
        self.assertIsNone(self.ok(file(), {file()["title"]}))


class Official(unittest.TestCase):
    def get(self, title="US forces strike missile sites in Iran", text="Missile sites in Iran", virin="270108-F-AA000-1001"):
        ask = lambda path, **q: [{"id": "video:1", "title": title}] if path == "search" else {"id": "video:1", "title": title, "description": text, "virin": virin, "date": "2027-01-08", "url": "https://www.dvidshub.net/video/1", "credit": "US Central Command", "files": [{"height": 1080, "size": 1, "src": "https://d1.cloudfront.net/video/1.mp4"}]}
        with mock.patch.dict("os.environ", {"DVIDS_KEY": "key-1"}), mock.patch.object(footage, "ask", ask), mock.patch.object(footage, "fetch"), mock.patch.object(footage, "frames", return_value=[jpeg(1080, 1240)]):
            return scene.official("Middle East", "iran", DAY, NOW, set())
    def test_only_the_event_itself(self):
        self.assertIn("DoW endorsement", self.get()["credit"])
        for k in ({"virin": "270101-F-AA000-1001"}, {"text": "Missile sites", "title": "US forces strike missile sites"}, {"title": "Press briefing on strikes in Iran"}, {"text": "Three killed in Iran"}, {"title": "Sailors stand watch near Iran"}): self.assertIsNone(self.get(**k), k)
    def test_without_a_key_nothing_is_asked(self):
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch.object(footage, "ask") as a: self.assertIsNone(scene.official("Middle East", "iran", DAY, NOW, set())); self.assertFalse(a.called)


class Pieces(unittest.TestCase):
    def setUp(self):
        def reel(folder, pages, S):
            self.pages = pages
            for p in pages:
                for q in (0, .5, 1): self.assertEqual(p(q, q).size, (1080, 1920))
            (folder / "reel.mp4").write_bytes(b"0" * 30_000)
        self.files, self.asked, self.passes = [file()], [], {"before": "2027-01-05", "after": "2027-01-09"}
        def get(url, **q):
            self.asked.append(url)
            return mock.Mock(json=lambda: {"query": {"pages": self.files}}, content=jpeg())
        def passed(spot, first, last):
            at = self.passes["before" if last < DAY else "after"]
            return at and {"id": "S2B_40SXX_1", "at": at + "T07:00", "url": "u", "cloud": 0.0}
        from intel import satellite
        for p in (mock.patch.object(P, "reel", reel), mock.patch.object(check, "quality", return_value=(1080, 30)), mock.patch.object(scene.collect, "get", get), mock.patch.object(scene, "passed", passed), mock.patch.object(scene, "late", return_value=False),
                  mock.patch.object(satellite, "picture", lambda a, b, w, h: Image.new("RGB", (w, h), "#665544")), mock.patch.dict("os.environ", {"DVIDS_KEY": ""}), mock.patch("builtins.print")):
            p.start(); self.addCleanup(p.stop)
        self.state = {"posted": {}, "tries": {}}; design.SAID.clear(); self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.dir = Path(self.tmp.name)
    def start(self, **k):
        scene.start(self.state, "iran", "iran", NOW - timedelta(days=1), [], NOW - timedelta(hours=7), SPOT | k); self.state["scenes"]["iran"]["exact"] = False
    def later(self, now=NOW): return scene.later(self.dir, now, self.state, "", [])
    def caption(self): return (self.dir / "caption.txt").read_text("utf8")
    def test_an_alert_carries_photo_then_satellite_with_credits(self):
        self.start(); pages, by = scene.now_(P.Size(True), "", self.dir, self.state, "iran", "iran", NOW - timedelta(days=1), [], NOW)
        self.assertEqual(len(pages), 2); self.assertIn("A. Person, CC BY 4.0", by[0]); self.assertIn("Copernicus", by[1]); self.assertTrue((self.dir / scene.LIST).exists()); json.dumps(self.state)
    def test_nothing_to_be_had_costs_no_piece(self):
        self.start(); self.passes = {"before": None, "after": None}
        with mock.patch.object(scene.collect, "get", side_effect=OSError("429")) as g: self.assertEqual(scene.now_(P.Size(True), "", self.dir, self.state, "iran", "iran", NOW, [], NOW), ([], []))
        self.assertEqual(g.call_count, 1); self.assertFalse((self.dir / scene.LIST).exists())  # refused once, not asked again
    def test_without_a_town_commons_is_not_asked(self):
        scene.now_(P.Size(True), "", self.dir, self.state, "iran", "iran", NOW, [], NOW); self.assertEqual(self.asked, [])
    def test_before_and_after_comes_later_and_once(self):
        self.start(); self.files = []; name = self.later(); self.assertEqual(name, "scene-iran-space-2027-01-09"); self.assertEqual(len(self.pages), 2)
        self.assertEqual(check.problems(self.dir, own=True), [], self.caption()); self.assertIn("5 January 2027 and 9 January 2027", self.caption()); self.assertFalse((self.dir / scene.LIST).exists())
        self.assertIsNone(self.later()); self.assertIsNone(self.later(NOW + timedelta(hours=7)))
    def test_photos_later_are_listed_and_never_shown_twice(self):
        self.start(); self.passes["after"] = None; self.assertEqual(self.later(), "scene-iran-ground-2027-01-09"); self.assertEqual(check.problems(self.dir, own=True), [], self.caption())
        self.assertIn("We have not checked either", self.caption()); self.assertIn("commons.wikimedia.org", (self.dir / scene.LIST).read_text()); self.assertEqual(scene.used(self.state), {file()["title"]})
    def test_the_trial_by_hand_makes_nothing(self):
        from intel import analyse
        with mock.patch.object(analyse, "load", return_value=[force("explosions-in-tehran-and-mashhad", "blasts-rock-tehran", hours=0)]), mock.patch("builtins.print") as p: scene.main()
        said = " ".join(str(c.args) for c in p.call_args_list); self.assertIn("Tehran (iran)", said); self.assertIn("can be drawn", said); self.assertEqual(list(self.dir.iterdir()), [])
    def test_an_old_event_is_dropped(self):
        self.start(); scene.start(self.state, "cuba", "cuba", NOW + timedelta(days=40), [], NOW + timedelta(days=40)); self.assertEqual(list(self.state["scenes"]), ["cuba"])
    def test_a_strike_piece_passes_the_gate_with_pictures(self):
        from intel import analyse, watch
        with mock.patch.object(analyse, "load", return_value=[]), mock.patch.object(watch, "load", return_value={"travel": {}, "flights": {}, "fleet": {}}), mock.patch.object(unit, "standing", return_value=({}, [], [])):
            self.start(); unit.struck({"country": "iran", "sites": 20, "since": NOW - timedelta(days=1)}, self.dir, NOW, "", self.state)
        self.assertEqual(check.problems(self.dir, own=True), [], self.caption()); self.assertIn("A. Person", self.caption()); self.assertGreaterEqual(len(self.pages), 5)
    def test_files_of_others_are_never_posted_without_the_owner(self):
        self.start(); self.later()
        with mock.patch.object(run, "publish") as pub, mock.patch.object(deliver, "deliver", return_value={"zip": "z"}) as d, mock.patch.object(run, "tell"):
            self.assertTrue(run.hand_over("scene-x", self.dir, False, self.state, {"autopost": True}, NOW, lambda: None)); self.assertFalse(pub.called); self.assertTrue(d.called)
    def test_a_failed_delivery_keeps_the_pictures_for_the_next_try(self):
        self.start(); cfg = {"autopost": False, "handle": ""}
        with mock.patch.object(run.analyse, "load", return_value=[]), mock.patch.object(run.deliver, "deliver", side_effect=OSError), mock.patch.object(run, "tell"): run.pictures(self.state, cfg, NOW, lambda: None)
        self.assertEqual(self.state["scenes"]["iran"]["done"], [])
        with mock.patch.object(run.analyse, "load", return_value=[]), mock.patch.object(run.deliver, "deliver", return_value={"zip": "z"}): run.pictures(self.state, cfg, NOW, lambda: None)
        self.assertEqual(set(self.state["scenes"]["iran"]["done"]), {"after", "media"}); self.assertIn("scene-iran-space-2027-01-09", self.state["posted"])


if __name__ == "__main__":
    unittest.main()
