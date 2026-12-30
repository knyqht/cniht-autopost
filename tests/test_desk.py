import copy, io, json, re, tempfile, unittest, wave
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from intel import check, desk, design, pieces as P, sounds

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
PAGE = (Path(__file__).parent.parent / "desk" / "index.html").read_text("utf8")
URL = "https://example.test/statement"
RECS = [{"at": NOW.isoformat(), "signals": {"official": {"status": "ok", "data": {"action": [
    {"by": "Test Office", "title": "Lights at the harbour", "text": "The lights were out.", "url": URL, "at": NOW.isoformat()}]}}}}]


class Desk(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        ex = Image.Exif()
        ex[0x010E] = "SECRET-PLACE"
        Image.new("RGB", (800, 600), "#336699").save(self.t / "a.jpg", exif=ex)

    def file(self, whose="mine", context="", credit=""):
        return {"n": 1, "parts": 1, "type": "image/jpeg", "whose": whose, "credit": credit, "context": context, "sound": True, "path": self.t / "a.jpg"}

    def make(self, reel=False, **k):
        a = {"type": "info", "headline": "Lights out", "context": "It was dark.", "show": True, "backs": [], "files": []} | k
        out = Path(tempfile.mkdtemp(dir=self.t))
        bad = desk.make(copy.deepcopy(a), reel, out, RECS, NOW)
        return bad, sorted(out.glob("slide-*")), (out / "caption.txt").read_text("utf8")

    def test_someone_elses_file_is_never_used(self):
        bad, slides, cap = self.make(files=[self.file("other", "NOT THIS")])
        self.assertEqual((bad, len(slides)), ([], 3)); self.assertNotIn("NOT THIS", cap)
    def test_unknown_owner_is_never_used(self):
        self.assertNotIn("NOT THIS", self.make(files=[self.file("", "NOT THIS")])[2])
    def test_without_a_statement_it_says_unverified(self):
        cap = self.make()[2]
        self.assertIn("Unverified", cap); self.assertNotIn("Test Office", cap)
    def test_ticked_statement_becomes_the_source(self):
        bad, slides, cap = self.make(backs=[URL])
        self.assertEqual((bad, len(slides)), ([], 4)); self.assertIn(f"Source: Test Office, {URL}", cap); self.assertNotIn("Unverified", cap)
    def test_unknown_statement_does_not_count(self): self.assertIn("Unverified", self.make(backs=["https://example.test/other"])[2])
    def test_credit_is_given(self): self.assertIn("Credit: A Person", self.make(files=[self.file("permission", "", "A Person")])[2])
    def test_overclaiming_is_held_back(self): self.assertTrue(self.make(context="An attack is imminent.")[0])
    def test_owner_words_may_say_none(self): self.assertEqual(self.make(context="None of {this} is new.")[0], [])
    def test_meme_may_be_one_picture_and_joke(self):
        bad, slides, cap = self.make(type="meme", context="Breaking: cat confirmed asleep \U0001F639", files=[self.file()])
        self.assertEqual((bad, len(slides)), ([], 1)); self.assertIn("\U0001F639", cap); self.assertLessEqual(cap.count("#"), 5)
    def test_meme_of_words_alone(self): self.assertEqual(self.make(type="meme")[0], [])
    def test_hidden_photo_details_are_dropped(self):
        _, slides, _ = self.make(files=[self.file()])
        self.assertFalse(any(b"SECRET-PLACE" in p.read_bytes() for p in slides))
    def test_every_page_carries_only_its_own_credit(self):
        seen = []
        with mock.patch.object(design, "footer", lambda im, src, *a, **k: seen.append(src)):
            self.make(backs=[URL], files=[self.file("screenshot", "x")])
        self.assertEqual(seen, ["", "", "", "Test Office", "Test Office"])
    def test_longest_texts_stay_on_the_page(self):
        S, low = P.Size(False), []
        real = design.write
        with mock.patch.object(design, "write", lambda *a, **k: low.append(real(*a, **k)) or low[-1]):
            self.make(headline="Word " * 24, context="Some words " * 109, files=[self.file("mine", "Some words " * 27)])
            self.make(type="meme", context="Some words " * 109, files=[self.file()])
        self.assertLess(max(low), S.H - 100)
    def test_sound_sits_at_its_page(self):
        sounds.track(self.t / "s.wav", 3, [0], (), [(1.5, np.full(48000, 9, "<i2"))])
        with wave.open(str(self.t / "s.wav")) as w:
            s = np.frombuffer(w.readframes(-1), "<i2")
        self.assertEqual((len(s), s[:72000].any(), s[72000:120000].all(), s[120000:].any()), (144000, False, True, False))
    def test_a_reel_has_no_closing_page(self):
        with mock.patch.object(P, "reel") as r:
            for backs, n in (([], 2), ([URL], 3)):
                a = {"type": "info", "headline": "Lights out", "context": "It was dark.", "show": True, "backs": backs, "files": []}
                desk.make(a, True, self.t, RECS, NOW)
                self.assertEqual(len(r.call_args[0][1]), n)
    def test_page_and_robot_share_their_lists(self):
        words = re.search(r"const BANNED = /\\b\((.*)\)\\b/i", PAGE)[1]
        self.assertEqual(words, check.BANNED)
        text = "ok ₹ € … “x” é İ \U0001F639 हिन्दी 中"
        self.assertEqual(desk.drawable(text), "ok ₹ € … “x” é İ")
    def test_a_broken_job_prints_nothing_private(self):
        d, out = mock.Mock(), io.StringIO()
        d.ask.return_value.json.return_value = {"key": "AAAA", "kind": "post"}
        d.get.side_effect = ValueError("SECRET words of the owner")
        with mock.patch("sys.stdout", out):
            state, _ = desk.job(d, "0" * 32, NOW, RECS)
        self.assertEqual(state, "failed"); self.assertNotIn("SECRET", out.getvalue() + str(d.ask.call_args))


if __name__ == "__main__":
    unittest.main()
