"""The robot makes nothing about India, Pakistan or Kashmir (intel/blocked.py). Each way a piece can come about is tried. Nothing here touches the network."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import alert, auto, blocked, brain, check, collect, design, forecast, leads, mind, room, scene, unit
from intel.osint.collectors.adsb import AdsbMilitary

NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
at = lambda h: (NOW - timedelta(hours=h)).isoformat()


def reading(h, stories=(), deeds=None, force=None):
    ok = lambda d: {"status": "ok", "data": d}
    return {"at": at(h), "signals": {"leads": ok({"until": at(h), "files": 4, "stories": list(stories), "deeds": deeds or {}}), "force": ok({"until": at(h), "countries": force or {}})}}


class Words(unittest.TestCase):
    def test_the_places_are_known_by_their_names(self):
        for t in ("India strikes", "the Indian army", "PAKISTANI jets", "a blast in Srinagar", "Jammu and Kashmir", "#kashmir", "the Line of Control", "talks in Islamabad", "the Times of India says India struck"):
            self.assertTrue(blocked.named(t), t)
        for t in ("a carrier in the Indian Ocean", "Indiana National Guard", "Sources: The Times of India, Press Trust of India", "American Indian veterans", "Iran and Israel", "", None):
            self.assertEqual(blocked.named(t), "", t)

    def test_every_watched_state_and_region_of_the_block_exists(self):
        self.assertLessEqual({"india", "pakistan"}, blocked.STATES & set(leads.STATES))
        self.assertLessEqual(blocked.REGIONS, set(collect.REGIONS))


class Nothing(unittest.TestCase):
    def test_no_lead(self):
        s = lambda t: {"t": t, "u": "https://a.com/1", "s": "a.com", "n": 20, "us": True}
        got = leads.recent([reading(1, [s("Pentagon report counts Pakistan warheads in new silos"), s("CIA warned of attack in Srinagar this winter"), s("Pentagon report counts China warheads in silos")])], NOW)
        self.assertEqual([g["country"] for g in got], ["china"])

    def test_no_alert_of_any_kind(self):
        found = [{"key": "strike-pakistan", "topic": "pakistan", "country": "pakistan"}, {"key": "assess-india", "topic": "india", "country": "india"}, {"key": "tankers-south-asia", "region": "South Asia"}]
        fine = {"key": "assess-iran", "topic": "iran", "country": "iran"}
        with mock.patch.object(alert, "FINDERS", (lambda recs, now: iter([*found, fine]),)):
            self.assertEqual(alert.find([reading(1)], {"posted": {}, "tries": {}}, NOW, 6)[1], fine)
        with mock.patch.object(alert, "FINDERS", (lambda recs, now: iter(found),)):
            self.assertIsNone(alert.find([reading(1)], {"posted": {}, "tries": {}}, NOW, 6))

    def test_no_forecast(self):
        recs = [reading(h / 2) for h in range(9 * 48, 2, -1)]
        self.assertEqual(forecast.struck([*recs, reading(.5, deeds={"us>iran": 30})], NOW)[0], "iran")
        self.assertIsNone(forecast.struck([*recs, reading(.5, deeds={"us>pakistan": 30})], NOW))
        notice = {"A1": {"kind": "ban", "area": "all", "why": "military activity", "until": (NOW + timedelta(days=1)).isoformat(), "seen": ""}}
        case = lambda c: {"id": f"{c}-2027", "country": c, "day": "2027-01-01", "back": None, "open": True}
        s = forecast.strikes()
        s["cases"] = [c for c in s["cases"] if not c.get("open")] + [case("Pakistan"), case("Cuba")]
        new = forecast.plan({}, {"flights": {c: {"name": c.title(), "notices": notice} for c in ("india", "pakistan", "iraq")}}, NOW, s)
        self.assertEqual({f["country"] for f in new.values()}, {"cuba", "iraq"})

    def test_no_picture(self):
        def spot(country, place, h=1):
            town = place[0].split(",")[0].lower()
            return scene.place(forecast.slug(country), [reading(h, force={country: {"n": 9, "place": place, "links": [f"https://a.com/airstrike-in-{town}-kills", f"https://b.com/blast-in-{town}-today"]}})], NOW - timedelta(hours=2), NOW)
        self.assertEqual(spot("Iran", ["Tabriz, Iran", 38.08, 46.29])["name"], "Tabriz")
        self.assertIsNone(spot("India", ["Srinagar, Jammu And Kashmir, India", 34.08, 74.8]))
        self.assertIsNone(spot("China", ["Somewhere, China", 35.0, 79.0]))  # the point lies in Kashmir, whatever country the source gives
        self.assertIsNone(spot("Afghanistan", ["Quetta, Balochistan, Pakistan", 30.2, 67.0]))
        state = {}
        with mock.patch.object(scene, "media") as media:
            self.assertEqual(scene.now_(None, "", None, state, "pakistan", "pakistan", NOW, [], NOW), ([], []))
            sc = {"country": "pakistan", "since": at(24), "looked": at(12), "day": "2027-01-01", "place": None, "exact": False, "done": [], "used": []}
            there = sc | {"country": "china", "place": {"name": "Somewhere", "lat": 35.0, "lon": 79.0}}
            with mock.patch.object(scene, "late", return_value=False):
                self.assertIsNone(scene.later(None, NOW, {"scenes": {"a": sc, "b": there}}, "", []))
        media.assert_not_called()
        self.assertEqual(state, {})

    def test_no_piece_that_was_asked_for(self):
        with mock.patch.object(brain, "desk") as desk:
            for c in ("india", "pakistan"):
                self.assertRaises(auto.Skip, unit.asked, None, NOW, {}, "", c)
            self.assertRaises(auto.Skip, unit.ordered, None, {"region": "South Asia", "from": at(5), "to": at(1)}, NOW, {}, "")
        desk.assert_not_called()
        with tempfile.TemporaryDirectory() as t:
            self.assertRaisesRegex(ValueError, "nothing about this region", room.brief, {"r": "South Asia", "from": at(5), "to": at(1), "name": "x"}, NOW, Path(t), Path(t))
            self.assertEqual(list(Path(t).iterdir()), [])

    def test_no_thought(self):
        line = {"at": NOW.isoformat(), "events": [{"r": r, "from": at(5), "f": {"thermal": "x", "cyber": "y"}, "score": n} for r, n in (("South Asia", 90), ("Middle East", 20))]}
        with mock.patch.object(mind.digest, "read", return_value=[line]):
            self.assertEqual([e["r"] for e in mind.linked(mock.Mock(now=NOW, geo=mock.Mock(regions=collect.REGIONS)))[1]], ["Middle East"])

    def test_no_aircraft_count(self):
        feed = {"ac": [{"lat": 34.0, "lon": 74.8, "t": "C17"}, {"lat": 30.0, "lon": 45.0, "t": "C17"}]}
        with mock.patch.object(collect, "get", return_value=mock.Mock(json=lambda: feed)):
            got = collect.aircraft()["regions"]
        self.assertEqual((set(collect.REGIONS) - set(got), got["Middle East"]["all"]), (blocked.REGIONS, 1))
        reader = AdsbMilitary.__new__(AdsbMilitary)
        reader.ctx = mock.Mock(geo=mock.Mock(regions=collect.REGIONS))
        self.assertEqual(set(collect.REGIONS) - {k for k, _ in reader.areas()}, blocked.REGIONS)


class Gate(unittest.TestCase):
    def held(self, caption, said=(), own=True):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "caption.txt").write_text(caption + "\n\nSources: a. 2 January 2027", "utf8")
            design.SAID.clear()
            design.SAID.update(said)
            return [p for p in check.problems(Path(t), own) if "makes nothing about" in p]

    def test_the_last_gate_reads_caption_and_screen(self):
        self.assertTrue(self.held("Jets over Kashmir."))
        self.assertTrue(self.held("Jets in the air.", ["Seen near Lahore"]))
        self.assertEqual(self.held("A carrier is in the Indian Ocean."), [])
        self.assertEqual(self.held("Kashmir, a piece of the owner's own.", own=False), [])

    def test_the_model_is_told_before_the_gate(self):
        look = brain.slips([{"id": "I1", "kind": "intelligence", "text": "Pakistan carried a message to Iran", "by": "CNN", "root": "CNN", "day": "2027-01-02"}], "Iran")
        self.assertIn("do not name Pakistan", [a for a, _ in look("Pakistan carried it to Iran")])
        self.assertFalse([a for a, _ in look("Iran has a message") if "do not name" in a])


if __name__ == "__main__":
    unittest.main()
