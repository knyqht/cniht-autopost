"""The Android app (app/) keeps its own copy of a few of the robot's rules, because a phone cannot run Python. These tests fail when the two drift apart. No network."""
import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from intel import blocked, collect, forecast, leads
from intel.design import BG, HOT, INK, LINE, MUTE

APP = Path(__file__).parents[1] / "app"
RULES = (APP / "src/app/cniht/Rules.java").read_text("utf8")
WORLD = (APP / "web/world.js").read_text("utf8")
COUNTRIES = {c[0]: c[1] for c in json.loads(re.search(r"COUNTRIES = (\[.*?\]);\n", WORLD)[1])}
ANDROID = "{http://schemas.android.com/apk/res/android}"


def java(name):
    """The words of a pattern in Rules.java, which may be written in several pieces."""
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', re.search(name + r" = Pattern\.compile\((.*?), Pattern\.", RULES, re.S)[1])).replace("\\\\", "\\")


class App(unittest.TestCase):
    def test_leaves_out_the_same_places(self):
        self.assertEqual(java("NAMES"), blocked.NAMES.pattern)
        self.assertEqual({re.search(r'BLOCKED_REGION = "(.*?)"', RULES)[1]}, blocked.REGIONS)
        codes = set(re.findall(r'"([A-Z]{3})"', re.search(r"BLOCKED = .*", RULES)[0]))
        self.assertEqual({COUNTRIES[c].lower() for c in codes}, blocked.STATES - {"kashmir", "jammu-and-kashmir", "azad-kashmir"})

    def test_same_words_for_chances(self):
        self.assertEqual([(int(n), w) for n, w in re.findall(r'\{(\d+), "([a-z ]+)"\}', re.search(r"CHANCES = .*", RULES)[0])], list(forecast.WORDS))

    def test_knows_the_states_the_robot_watches(self):
        people = dict(re.findall(r'\{"([A-Z]{3})", "([^"]+)"\}', RULES[RULES.index("people = "):RULES.index("for (String[] p : people)")]))
        slug = {c: {"PSE": "gaza"}.get(c) or forecast.slug(n) for c, n in COUNTRIES.items()}
        self.assertEqual({slug[c]: p for c, p in people.items()}, {s: p for s, (p, _) in leads.STATES.items() if not blocked.state(s)})

    def test_reads_the_regions_of_the_robot(self):
        self.assertIn(re.search(r'BLOCKED_REGION = "(.*?)"', RULES)[1], collect.REGIONS)

    def test_looks_like_the_reels(self):
        css = (APP / "web/style.css").read_text("utf8")
        for name, colour in (("bg", BG), ("ink", INK), ("mute", MUTE), ("line", LINE), ("medium", HOT)):
            self.assertIn(f"--{name}: {colour};", css)

    def test_asks_for_little(self):
        m = ET.parse(APP / "AndroidManifest.xml").getroot()
        self.assertEqual({p.get(ANDROID + "name").rsplit(".", 1)[1] for p in m.iter("uses-permission")}, {"INTERNET", "ACCESS_NETWORK_STATE", "POST_NOTIFICATIONS", "RECEIVE_BOOT_COMPLETED"})
        self.assertEqual([x.get(ANDROID + "name") for x in m.find("application") if x.get(ANDROID + "exported") == "true"], [".Main"])

    def test_the_page_loads_nothing_from_outside(self):
        page = (APP / "web/index.html").read_text("utf8")
        self.assertIn("default-src 'none'", page)
        for f in (*(APP / "web").glob("*.js"), APP / "web/index.html"):
            t = f.read_text("utf8")
            self.assertNotRegex(t, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|\bfetch\(|XMLHttpRequest|WebSocket", f.name)
            self.assertEqual(set(re.findall(r"https?://[\w.-]+", t)) - {"http://www.w3.org"}, set(), f.name)

    def test_holds_no_key(self):
        self.assertEqual([p.name for p in APP.rglob("*") if p.suffix in (".jks", ".keystore", ".p12", ".pem", ".key", ".apk")], [])


if __name__ == "__main__":
    unittest.main()
