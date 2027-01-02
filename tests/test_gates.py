"""Sources that switch themselves on: UCDP when its key is there, GDELT when the owner has confirmed its terms. Whole runs of `python -m intel.osint --save` against a made-up network, in a folder of their own.
The flag is set in a copy of the registry, so these tests hold whatever the real one says."""
import contextlib
import io
import itertools
import json
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel.osint import __main__ as cli
from intel.osint import config, ledger, net, runner, store, terms
from intel.osint.config import Registry

TEXT, FIX = (config.HERE / "source_registry.toml").read_text("utf8"), net.FIXTURES
GDELT, CLAUSE = ("gdelt", "gdelt-translated"), "GDELT may be used for any purpose without fee, if it is named. (invented)"


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir, self.calls, self.down = Path(t.name) / "osint", [], False
        self.toml = Path(t.name) / "registry.toml"

    def registry(self, flag=False, token=False, note=None, **k):
        """What the owner can change, and nothing else: the flag with its note, and the key."""
        text = re.sub(r"(?m)^terms_confirmed = \w+\nterms_note = '''.*?'''", lambda m: f"terms_confirmed = {str(flag).lower()}\nterms_note = '''{(CLAUSE if flag else '') if note is None else note}'''", TEXT, flags=re.S)
        self.toml.write_text(text, "utf8")
        return Registry(self.toml, env={"UCDP_TOKEN": "SESAME"} if token else {}, **k)

    def answer(self, method, url, headers=None, **k):
        """The network."""
        self.calls.append(url)
        r = mock.Mock(status_code=self.down or 200, headers={}, content=b"")
        if "gdeltproject.org/gdeltv2/lastupdate" in url:
            r.content = f"1 x http://data.gdeltproject.org/gdeltv2/{datetime.now(timezone.utc):%Y%m%d%H%M%S}{'.translation' if 'translation' in url else ''}.export.CSV.zip".encode()
        elif url.endswith(".zip"):
            r.content = (FIX / ("gdelt_translated.zip" if "translation" in url else "gdelt_events.zip")).read_bytes()
        elif "ucdpapi" in url:
            r.status_code = r.status_code if headers.get("x-ucdp-access-token") == "SESAME" else 429
            r.content = (FIX / "ucdp.json").read_bytes()
        return r

    def run_(self, reg):
        """One run as osint.yml starts it. Returns the heartbeat of the sources that have one."""
        self.calls.clear()
        with mock.patch.object(cli, "Registry", lambda *a, **k: reg), mock.patch.object(runner, "Registry", lambda *a, **k: reg), mock.patch.object(net.Limiter, "wait"), contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(net.Fetcher.__init__, "__defaults__", tuple(self.answer if x is net.requests.request else x for x in net.Fetcher.__init__.__defaults__)):
            cli.main(["--only", "conflict_reports", "--save", "--quiet"], self.dir)
        self.said = out.getvalue()
        return store._json(self.dir / "heartbeat.json").get("sources", {})

    def alerts(self, reg):
        """One look of intel.yml: what it sends to the phone."""
        with mock.patch.object(cli, "Registry", lambda *a, **k: reg), mock.patch("autopost.__main__.notify") as n, contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--health"], self.dir)
        return [c.args[1] for c in n.call_args_list]

    def hosts(self):
        return {"ucdp" for u in self.calls if "ucdpapi" in u} | {"gdelt" for u in self.calls if "gdeltv2" in u}


class Everything(Case):
    def test_every_combination(self):
        """The owner sets the key or the flag, or both, or neither. The next run does the rest."""
        for token, flag in itertools.product((False, True), repeat=2):
            with self.subTest(token=token, flag=flag):
                self.setUp()
                reg, want = self.registry(flag, token), {k for k, on in (("ucdp", token), *((g, flag) for g in GDELT)) if on}
                beat = self.run_(reg)
                self.assertEqual({k for k, x in beat.items() if x["status"].startswith("ok")}, want)
                self.assertEqual(self.hosts(), ({"ucdp"} if token else set()) | ({"gdelt"} if flag else set()), "one that is off is not even asked")
                self.assertEqual(self.alerts(reg), [])
                self.assertEqual(ledger.file(self.dir).exists(), token, "its incidents reach the ledger by themselves")
                # the same with sites that refuse, from the beginning
                self.setUp()
                self.down, reg = 503, self.registry(flag, token)  # an answer that other calls do repeat
                beat = self.run_(reg)
                self.assertEqual({k: (x["ok"], x["failed"]) for k, x in beat.items()}, {k: (None, 1) for k in want})
                for k in want:
                    self.assertIn(f"{k}_probe_failed", beat[k]["status"])
                self.assertEqual(len([u for u in self.calls if "about.html" not in u]), len(want), "one test call each, and nothing is tried twice")
                self.assertEqual(len([u for u in self.calls if "about.html" in u]), not flag, "the page with the terms is looked at while the flag waits")
                self.assertEqual(self.alerts(reg), [], "the first failure is only written down")
                beat = self.run_(reg)
                self.assertEqual({x["failed"] for x in beat.values()}, {2} if want else set())
                told = self.alerts(reg)
                self.assertEqual((len(told), {k for k in want if f"{k} is switched on and failed 2 times" in " ".join(told)}), (bool(want), want))
                self.run_(reg)
                self.assertEqual(self.alerts(reg), [], "told once, not at every run")
                self.down = False
                self.assertEqual({k for k, x in self.run_(reg).items() if x["status"].startswith("ok") and "failed" not in x}, want, "and it goes on by itself when the site is back")

    def test_a_dry_run_says_what_would_be_on_and_calls_nobody(self):
        for token, flag in itertools.product((False, True), repeat=2):
            reg = self.registry(flag, token)
            with mock.patch.object(cli, "Registry", lambda *a, **k: reg), mock.patch("requests.request", side_effect=AssertionError("network")), contextlib.redirect_stdout(io.StringIO()) as out:
                cli.main(["--dry-run", "--quiet", "--only", "conflict_reports"], self.dir)
            said = dict(re.findall(r"gate ([\w-]+): (.+)", out.getvalue()))
            self.assertEqual({k: v.startswith("would be read") for k, v in said.items()}, {"ucdp": token, "gdelt": flag, "gdelt-translated": flag})
            self.assertFalse(self.dir.exists())


class Ucdp(Case):
    def test_the_key_is_all_it_takes_and_is_never_shown(self):
        self.assertEqual(self.run_(self.registry()), {})
        reg = self.registry(token=True)
        self.assertEqual(self.run_(reg)["ucdp"]["status"][:2], "ok")
        self.assertEqual(sum("pagesize=1" in u and "page=" not in u.replace("pagesize=", "") for u in self.calls), 1, "one probe")
        self.run_(reg)
        self.assertFalse([u for u in self.calls if u.endswith("?pagesize=1")], "and only at the first time")
        everything = self.said + "".join(p.read_text("utf8") for p in self.dir.rglob("*.json*"))
        self.assertNotIn("SESAME", everything)
        rows, months = ledger.load(ledger.file(self.dir))
        self.assertEqual((len(rows), len(months)), (3, 6))

    def test_a_key_that_comes_back_is_tried_anew(self):
        on, off = self.registry(token=True), self.registry()
        self.run_(on)
        self.run_(off)
        self.assertEqual(self.hosts(), set())
        self.run_(on)
        self.assertTrue([u for u in self.calls if u.endswith("?pagesize=1")])

    def test_a_ledger_that_breaks_loses_no_month(self):
        reg = self.registry(token=True)
        with mock.patch.object(ledger, "add", side_effect=OSError("disk")):
            self.run_(reg)
        self.assertEqual((store._json(self.dir / "state.json")["ucdp"], "the ledger broke" in self.said), ({}, True))
        self.run_(reg)
        self.assertEqual(len(ledger.load(ledger.file(self.dir))[0]), 3)

    def test_months_that_are_not_out_do_not_stand_in_the_way(self):
        now, usual = datetime.now(timezone.utc), self.answer
        ago = lambda i: divmod(now.year * 12 + now.month - 1 - i, 12)
        fresh = {f"/{ago(i)[0] % 100}.0.{ago(i)[1] + 1}?" for i in (1, 2, 3, 4)}

        def late(method, url, **k):
            r = usual(method, url, **k)
            r.status_code = 404 if any(f in url for f in fresh) else r.status_code
            return r
        self.answer = late
        self.run_(self.registry(token=True))
        self.assertEqual(len(store._json(self.dir / "state.json")["ucdp"]), 3)


class Gdelt(Case):
    def test_a_flag_without_the_clause_is_refused(self):
        for note in ("", "  \n "):
            with self.assertRaisesRegex(ValueError, "gdelt: terms_confirmed is true, but terms_note does not quote"):
                self.registry(True, note=note)
        with self.assertRaisesRegex(ValueError, "true or false"):
            self.registry("'yes'", note="x")

    def test_every_source_may_carry_the_two_lines(self):
        def with_(**lines):
            r = self.registry()
            r.sources = [s | lines if s["id"] == "firms" else s for s in r.sources]
            return "; ".join(r.faults())
        self.assertEqual(with_(terms_confirmed=True, terms_note=CLAUSE), "")
        self.assertIn("firms: terms_confirmed is true", with_(terms_confirmed=True, terms_note=""))

    def test_terms_that_forbid_it_cannot_be_confirmed_away(self):
        reg = self.registry()
        reg.sources = [s | {"enabled": config.GATE, "terms": "NOT ALLOWED: x", "terms_confirmed": True, "terms_note": "x"} if s["id"] == "gdelt" else s for s in reg.sources]
        self.assertIn("gdelt: confirmed, but its terms do not allow it", "; ".join(reg.faults()))

    def test_its_readings_stand_once_it_is_on(self):
        """verify.py marks readings of a source whose terms were not read. The flag must reach it too."""
        self.run_(self.registry(True))
        self.assertNotIn("unverified", self.said)

    def test_the_old_reading_of_titles_is_not_touched(self):
        """collect.py and leads.py read GDELT by themselves and know no flag. Whether they go on is for the owner."""
        for p in ("collect.py", "leads.py"):
            self.assertNotIn("terms_confirmed", (store.ROOT / "intel" / p).read_text("utf8"))


class TermsPage(Case):
    def look(self, reg, text, now, fail=False):
        asked = []

        class Ask:
            def ask(self, method, url, tries=3):
                asked.append((url, tries))
                if fail:
                    raise net.FetchError("down")
                return mock.Mock(text=text)
        return terms.look(reg, self.state, Ask(), now, terms.file(self.dir)), asked

    def test_once_a_week_and_it_switches_nothing_on(self):
        self.state, now, reg = store.State(self.dir / "a", self.dir / "state.json"), datetime(2027, 1, 2, tzinfo=timezone.utc), self.registry()
        gone, back = "<p>our free daily newsletters</p><script>x = 'without fee'</script>", "<p>available for <b>unlimited and unrestricted use</b> for any academic, commercial, or governmental use of any kind without fee.</p>"
        self.assertEqual(self.look(reg, gone, now), ([], [("https://www.gdeltproject.org/about.html", 1)]))
        self.assertEqual(self.look(reg, back, now + timedelta(days=6)), ([], []), "not before a week is over")
        self.assertEqual(self.look(reg, back, now + timedelta(days=7), fail=True)[0], [])
        self.assertEqual(self.look(reg, back, now + timedelta(days=8))[1], [], "a failure is not tried again")
        new, _ = self.look(reg, back, now + timedelta(days=14))
        self.assertEqual([x["notice"] for x in new], ["gdelt_terms_page_back"])
        self.assertEqual(self.look(reg, back, now + timedelta(days=21))[0], [], "written down once")
        self.assertEqual(len(terms.file(self.dir).read_text("utf8").splitlines()), 1)
        self.assertEqual([s["enabled"] for s in reg.sources if s["id"] in GDELT], [False, False])

    def test_once_confirmed_nobody_looks(self):
        self.state = store.State(self.dir / "a", self.dir / "state.json")
        self.assertEqual(self.look(self.registry(True), "", datetime(2027, 1, 2, tzinfo=timezone.utc))[1], [])


if __name__ == "__main__":
    unittest.main()
