"""The situation room (desk/situation.js) works with the robot's own settings: python -m unittest tests.test_situation"""
import json
import shutil
import subprocess
import unittest

from desk.dev.rules import FAMILY, ROOT, text
from intel import arms
from intel.osint.config import PriorityGeo, Registry
from intel.osint.signal import Geo
from intel.osint.store import DATA, load


def node(code, given):
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", f'import * as s from "{(ROOT / "desk" / "situation.js").as_uri()}"; const x = {json.dumps(given)}; console.log(JSON.stringify({code}))'],
                                     capture_output=True, text=True, check=True).stdout)


class Rules(unittest.TestCase):
    def test_settings_are_current(self):
        self.assertEqual((ROOT / "desk" / "rules.json").read_text("utf8"), text(), "run: python desk/dev/rules.py")

    def test_every_source_has_the_family_it_gives(self):
        of = {s["id"]: FAMILY[s["collector"]] for s in Registry(env={}).sources}
        for s in load(DATA):
            if s.source in of:
                self.assertEqual(s.family, of[s.source], s.source)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class SameAsTheRobot(unittest.TestCase):
    def test_places(self):
        geo = PriorityGeo()
        places = [Geo("Pentagon", 38.871, -77.056), Geo("somewhere", 38.872, -77.05), Geo("Tehran", 35.7, 51.4), Geo("Bandar Abbas", 27.2, 56.3), Geo("US markets"), Geo("Worldwide"), *map(geo.region, geo.regions)]
        self.assertEqual(node("x.map(g => [s.home(g), s.weight(g)])", [[g.region] + ([g.lat, g.lon] if g.lat is not None else []) for g in places]), [[geo.home(g), geo.weight(g)] for g in places])

    def test_arms_classes(self):
        what = [r["what"] for r in arms.load()["rows"]]
        self.assertEqual(node("x.map(s.armsClass)", what), [arms.kind(w) for w in what])

    def test_hash_of_stored_signals(self):
        signals = {s.provenance_hash[:10] for s in load(DATA)[-60:]}
        line = (sorted(DATA.glob("2*.jsonl"))[-1]).read_text("utf8").splitlines()[-1]
        self.assertTrue(signals)
        self.assertEqual(node("x.signals.length === s.gather([x]).all.length", json.loads(line)), True)
