"""What the owner sets off in the situation room (intel/room.py, room.yml): python -m unittest tests.test_room   No network, nothing outside a folder of its own."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from intel import analyse, brain, check, room, run, track, watch
from intel.osint import runner, store
from intel.osint.signal import Geo
from tests.test_osint import NOW, sig
from tests.test_unit import EV, GOOD

START = NOW.replace(hour=NOW.hour // 6 * 6, minute=0, second=0, microsecond=0)
FROM, END = START.isoformat(timespec="minutes"), (START + timedelta(hours=12)).isoformat(timespec="minutes")


class Room(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.data = self.root / "data" / "osint"
        (self.data / "digest").mkdir(parents=True)
        self.state = self.root / "data" / "intel_state.json"
        self.state.write_text(json.dumps({"posted": {}, "log": [{"at": "x", "text": str(i)} for i in range(60)], "tries": {"a": 1}}), "utf8")
        self.reading = sig(geo=Geo("Middle East", 26, 48))
        store.save(runner.Report(NOW, False, [self.reading]), self.data)
        self.digest("probable")

    def digest(self, grade):
        s, event = self.reading, {"r": "Middle East", "from": FROM, "to": END, "grade": grade, "score": 9.5, "f": {"air": "adsb.lol", "sea": "x", "cyber": "ioda"}, "claims": 2}
        odd = [{"s": s.source, "t": s.signal_type, "f": s.family, "r": "Middle East", "z": 6.1, "at": NOW.isoformat(timespec="minutes")}, {"s": "firms", "t": "thermal_cluster", "f": "thermal", "r": "Middle East", "z": 9.9, "at": NOW.isoformat(timespec="minutes"), "d": True}]
        (self.data / "digest" / f"{NOW:%Y-%m-%d}.jsonl").write_text(json.dumps({"at": NOW.isoformat(timespec="seconds"), "events": [event], "unusual": odd}) + "\n", "utf8")

    def find(self, region="Middle East", start=FROM):
        return room.find(region, start, NOW, self.data)

    def test_the_words_on_the_phone(self):
        title, text = room.message(self.find(), None)
        self.assertEqual(title, "Event, grade 3 of 4: Middle East")
        for part in ("air (adsb.lol), sea (x), cyber (ioda)", "+6.10, air", "no brief yet", "statements beside it, not counted: 2"):
            self.assertIn(part, text)
        self.assertNotIn("9.90", text)  # a doubted reading is never the strongest
        self.digest("confirmed")
        for said in (*room.message(self.find(), None), text, title, room.PLACEHOLDER):
            self.assertIsNone(re.search(rf"\b({check.BANNED})\b", said, re.I), said)
            self.assertNotIn("?", said)
        self.assertIn("https://x/a.zip", room.message(self.find(), {"zip": "https://x/a.zip"})[1])

    def test_it_is_sent_once_and_a_refusal_is_an_error(self):
        got, code = [], [200]

        class Ntfy(BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, self.headers["Title"], self.rfile.read(int(self.headers["Content-Length"])).decode()))
                self.send_response(code[0])
                self.end_headers()

            def log_message(self, *a): pass
        s = HTTPServer(("127.0.0.1", 0), Ntfy)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with mock.patch.dict(os.environ, {"NTFY_TOPIC": "secret-topic", "NTFY_SERVER": f"http://127.0.0.1:{s.server_port}", "no_proxy": "127.0.0.1"}):
            self.assertEqual(room.alert(self.find(), self.root), "sent to the phone, grade 3 of 4")
            self.assertEqual((len(got), got[0][:2]), (1, ("/secret-topic", "Event, grade 3 of 4: Middle East")))
            code[0] = 500
            with self.assertRaises(OSError):
                room.alert(self.find(), self.root)
            self.digest("alert")
            with self.assertRaises(ValueError):  # the grade is checked here too, whatever the page said
                room.alert(self.find(), self.root)
        self.assertEqual(len(got), 2)

    def test_an_event_that_is_not_there(self):
        for region, start in (("$(id)", FROM), ("Middle East", (START - timedelta(hours=6)).isoformat())):
            with self.assertRaises(LookupError):
                self.find(region, start)

    def test_a_folder_that_is_an_order(self):
        e = self.find()
        room.brief(e, NOW, self.root, self.data)
        folder = self.root / "queue" / e["name"]
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["caption-to-write.txt", "event.json"])
        d = json.loads((folder / "event.json").read_text("utf8"))
        self.assertEqual((d["region"], d["grade"], d["readings"][1]["signals"][0]["provenance_hash"], d["readings"][1]["counted"], d["readings"][0]["counted"]), ("Middle East", 3, self.reading.provenance_hash, True, False))
        self.assertEqual([x["by"] for x in brain.measured(d, "there")], [self.reading.source])  # what is written here is what the maker reads; the doubted reading stays out
        (self.root / "queue" / "zz").mkdir()
        (self.root / "queue" / "zz" / "caption.txt").write_text("x", "utf8")
        with mock.patch.object(run, "QUEUE", self.root / "queue"):  # an approved piece behind it is still found
            self.assertEqual(run.next_piece({"posted": {}, "tries": {}}, {}).name, "zz")
        with self.assertRaises(FileExistsError):
            room.brief(e, NOW, self.root, self.data)
        with self.assertRaises(ValueError):
            room.brief(e | {"name": "event-old", "to": (NOW - timedelta(hours=49)).isoformat()}, NOW, self.root, self.data)

    def test_what_is_for_analysis_only_never_reaches_a_piece(self):
        """Its licence bars commercial use, so it stays out of the folder a piece is made from."""
        e = self.find()
        u = next(u for u in e["unusual"] if u["s"] == self.reading.source)
        room.brief(e | {"unusual": [u, u | {"s": "gfw-ships"}]}, NOW, self.root, self.data)
        d = json.loads((self.root / "queue" / e["name"] / "event.json").read_text("utf8"))
        self.assertEqual([r["source"] for r in d["readings"]], [self.reading.source])

    EVENT = {"region": "Caribbean and Florida", "from": FROM, "to": END, "grade": 2, "grade_means": "two kinds of evidence", "readings": [
        {"source": s, "signal_type": t, "family": f, "at": NOW.isoformat(), "z_score": z, "counted": c, "signals": [{"place": p, "unit": u, "observed_value": v} if v is not None else {"place": p, "unit": u} for p, u, v in got]}
        for s, t, f, z, c, got in (("adsb.lol", "tanker_aircraft", "air", 6.1, True, [("Caribbean and Florida", "aircraft", 22.0)]), ("adsb.lol", "tanker_aircraft", "air", 5.0, True, [("Caribbean and Florida", "aircraft", 19.0)]),
                                   ("faa-closures", "security_closures", "notice", 4.0, True, [("A", "in force", 9.0), ("B", "in force", 2.0)]), ("firms", "thermal_cluster", "thermal", 9.9, False, [("X", "places", 77.0)]),
                                   ("polymarket", "price_velocity", "market", 8.0, True, [("X", "points", 66.0)]), ("ioda", "internet_outage", "cyber", 7.0, True, [("X", "hours", None)]))]}

    def test_only_sound_readings_become_evidence(self):
        got = brain.measured(self.EVENT, "around the Caribbean")
        self.assertEqual([(x["kind"], x["by"]) for x in got], [("sensor", "adsb.lol"), ("record", "US aviation regulator FAA")])
        self.assertIn(": 22 aircraft. That is far above what is usual there, by 6.1 times", got[0]["text"])
        self.assertIn("A 9 in force; B 2 in force. One of these is far above", got[1]["text"])
        self.assertNotRegex(str(got), "66|77|19|grade|two kinds")

    def test_the_judgement_must_rest_on_the_event(self):
        ev = [*brain.evidence(None, [], {}, NOW, first=brain.measured(self.EVENT, "there")), *EV[:2]]
        self.assertEqual([x["id"] for x in ev], ["S1", "R1", "I1", "I2"])
        a = brain.tidy(GOOD | {"claim": "", "claim_ids": []})
        self.assertIn("at least one reading of the event: S1, R1", " ".join(brain.faults(a, ev, "Cuba", must=["S1", "R1"])))
        self.assertNotIn("reading of the event", " ".join(brain.faults(a | {"ids": ["S1", "I1"]}, ev, "Cuba", must=["S1", "R1"])))

    def order(self, answer, event=None, state=None, times=1):
        """What `run.make` does with one order, with a language model that answers `answer`. The pages are really drawn."""
        q, state, told = self.root / "queue", state or {"posted": {}, "tries": {}, "log": []}, []
        d = q / "event-caribbean-and-florida-2027-01-02-0000"
        d.mkdir(parents=True, exist_ok=True)
        (d / "event.json").write_text(json.dumps(event or self.EVENT), "utf8")
        asked = []

        def think(messages, checking=False):
            asked.append(messages)
            return json.dumps({"bad": []} if checking else answer)
        out = []
        with mock.patch.object(run, "QUEUE", q), mock.patch.object(run, "tell", lambda *a: told.append(a)), mock.patch.object(brain, "desk", lambda *a: think), mock.patch.object(analyse, "load", lambda *a: []), \
                mock.patch.object(watch, "load", lambda: {}), mock.patch.object(run.auto, "order", lambda *a: []), contextlib.redirect_stdout(io.StringIO()):
            for _ in range(times):
                with tempfile.TemporaryDirectory() as tmp:
                    made = run.make(tmp, NOW, state, {"handle": ""})
                    out.append(made and (made[0], made[2], (made[1] / "caption.txt").read_text("utf8"), (made[1] / "reel.mp4").stat().st_size > 20000))
            left = run.orders(state, {})
        return out, state, told, asked, left

    PIECE = GOOD | {"judgement": "Refuelling planes gathered around the Caribbean while US airspace closures rose.", "ids": ["S1", "R1"], "claim": "", "claim_ids": [],
                    "why": [{"text": "Far more refuelling planes were in view than usual.", "ids": ["S1"]}, {"text": "Closures of US airspace for security stood far above normal.", "ids": ["R1"]}, {"text": "Both were read in the same hours.", "ids": ["S1", "R1"]}],
                    "other": "An exercise may explain both readings.",
                    "caption": "Refuelling planes let other aircraft fly far. More of them than usual were in view around the Caribbean. In the same hours the list of security closures in US airspace was longer than usual. That both happened together does not show that they belong together. Exercises, weather or faults of a source can also give such readings. What is not known is who ordered the flights and why."}

    def test_an_order_becomes_a_piece(self):
        (made,), state, told, asked, left = self.order(self.PIECE)
        self.assertEqual((made[0], made[1], made[3], told), ("event-caribbean-and-florida-2027-01-02-0000", False, True, []))
        self.assertIn("Sources: adsb.lol, US aviation regulator FAA.", made[2])
        self.assertIn("must hold at least one of S1, R1", asked[0][0]["content"])
        self.assertNotIn("grade", asked[0][1]["content"])
        self.assertEqual(len(left), 1)
        self.assertEqual(track.fmt(made[0]), "event")
        out = self.order(self.PIECE, state={"posted": {made[0]: {"zip": "x"}}, "tries": {}, "log": []})
        self.assertEqual((out[0], out[3], out[4]), ([None], [], []))  # handed over: not made again

    def test_an_order_that_does_not_hold_up_is_given_up_after_three_tries(self):
        out, state, told, asked, left = self.order({"worth": False}, times=4)
        self.assertEqual((out, len(asked), len(told), left), ([None] * 4, 3, 1, []))
        self.assertIn("is given up: no judgement that holds up", " ".join(x["text"] for x in state["log"]))

    def test_an_old_or_broken_order_stops_nothing(self):
        out, state, told, asked, left = self.order(self.PIECE, self.EVENT | {"to": (NOW - timedelta(hours=49)).isoformat()})
        self.assertEqual((out, asked, len(told), left), ([None], [], 1, []))
        out, state, told, asked, left = self.order(self.PIECE, {"region": "x"})
        self.assertEqual((out, len(left), list(state["tries"].values())), ([None], 1, [1]))

    def test_the_diary_keeps_everything_else(self):
        env = {"REGION": "Middle East", "FROM": FROM, "ACTION": "alert", "SAID": "sent to the phone, grade 3 of 4"}
        real, say = room.find, room.diary
        with mock.patch.object(room, "find", lambda r, f, n: real(r, f, n, self.data)), mock.patch.object(room, "diary", lambda t, n: say(t, n, self.root)):
            for more in ({}, {"SAID": ""}, {"SAID": "", "REGION": "typed in"}):
                with mock.patch.dict(os.environ, env | more):
                    room.main(["diary"], NOW)
        d = json.loads(self.state.read_text("utf8"))
        self.assertEqual((len(d["log"]), d["tries"], d["log"][0]["text"]), (60, {"a": 1}, "3"))
        name = room.name("Middle East", FROM)
        self.assertEqual(d["log"][-3]["text"], f"Situation room: {name} sent to the phone, grade 3 of 4")
        self.assertIn(f"{name} failed", d["log"][-2]["text"])
        self.assertNotIn("typed in", d["log"][-1]["text"])

    def test_the_whole_command(self):
        out = self.root / "out"
        real, make = room.find, room.brief
        with mock.patch.object(room, "find", lambda r, f, n: real(r, f, n, self.data)), mock.patch.object(room, "brief", lambda e, n: make(e, n, self.root, self.data)), \
                mock.patch.dict(os.environ, {"REGION": "Middle East", "FROM": FROM, "GITHUB_OUTPUT": str(out)}), contextlib.redirect_stdout(io.StringIO()):
            room.main(["brief"], NOW)
        self.assertEqual(out.read_text("utf8"), f"said=has a folder in queue/ with its data: a piece is ordered, not made yet\nname={room.name('Middle East', FROM)}\n")

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_page_and_robot_give_an_event_the_same_name(self):
        given = [["Middle East", "2027-01-02T00:00+00:00"], ["Taiwan and East Asia", "2027-01-02T18:00+00:00"], ["Côte d'Ivoire (north)", "2026-12-31T06:00+00:00"]]
        js = f'import * as s from "{(room.ROOT / "desk" / "situation.js").as_uri()}"; console.log(JSON.stringify({json.dumps(given)}.map(x => s.folder(...x))))'
        self.assertEqual(json.loads(subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True).stdout), [room.name(*x) for x in given])

    def test_alert_and_diary_need_no_packages(self):
        code = "import sys; sys.modules.update(requests=None, PIL=None, numpy=None); import intel.room"
        subprocess.run([shutil.which("python3"), "-c", code], cwd=room.ROOT, check=True)

    def test_inputs_never_stand_in_a_script(self):
        text = (room.ROOT / ".github" / "workflows" / "room.yml").read_text("utf8")
        self.assertEqual(re.findall(r"^\s*(\w+): \$\{\{ inputs\.\w+ \}\}", text, re.M), ["ACTION", "REGION", "FROM", "THOUGHT", "MARK", "WHY", "FORECAST", "ANSWER"])
        self.assertEqual(text.count("inputs."), 14)  # those eight, and the six in the four conditions
        self.assertEqual(len(re.findall(r"^    if: .*inputs\.action", text, re.M)), 4)


if __name__ == "__main__":
    unittest.main()
