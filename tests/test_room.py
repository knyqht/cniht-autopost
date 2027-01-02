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

from intel import check, room, run
from intel.osint import runner, store
from intel.osint.signal import Geo
from tests.test_osint import NOW, sig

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

    def test_a_folder_the_robot_passes_over(self):
        e = self.find()
        room.brief(e, NOW, self.root, self.data)
        folder = self.root / "queue" / e["name"]
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["caption-to-write.txt", "event.json"])
        d = json.loads((folder / "event.json").read_text("utf8"))
        self.assertEqual((d["region"], d["grade"], d["readings"][1]["signals"][0]["provenance_hash"], d["readings"][1]["counted"], d["readings"][0]["counted"]), ("Middle East", 3, self.reading.provenance_hash, True, False))
        (self.root / "queue" / "zz").mkdir()
        (self.root / "queue" / "zz" / "caption.txt").write_text("x", "utf8")
        with mock.patch.object(run, "QUEUE", self.root / "queue"):  # an approved piece behind it is still found
            self.assertEqual(run.next_piece({"posted": {}, "tries": {}}, {}).name, "zz")
        with self.assertRaises(FileExistsError):
            room.brief(e, NOW, self.root, self.data)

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
        self.assertEqual(out.read_text("utf8"), f"said=has a folder in queue/ with its data, no piece yet\nname={room.name('Middle East', FROM)}\n")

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
        self.assertEqual(re.findall(r"^\s*(\w+): \$\{\{ inputs\.\w+ \}\}", text, re.M), ["ACTION", "REGION", "FROM"])
        self.assertEqual(text.count("inputs."), 5)  # those three, and the two conditions


if __name__ == "__main__":
    unittest.main()
