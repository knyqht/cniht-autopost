import copy, io, json, re, tempfile, unittest, wave
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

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

    def think(self, talk, edit=False):
        """Stands in for the language model."""
        self.asked = talk
        c = talk[1]["content"]
        self.given = json.loads(c if isinstance(c, str) else c[0]["text"])
        n = len(self.given["files"])
        return json.dumps({"headline": "Written by robot", "points": ["Short point."], "lines": ["Robot line."] * n, "caption": "Robot caption."} | self.says)

    says = {}

    def make(self, reel=False, **k):
        a = {"type": "info", "headline": "Lights out", "context": "It was dark.", "show": True, "backs": [], "files": []} | k
        out = Path(tempfile.mkdtemp(dir=self.t))
        bad = desk.make(copy.deepcopy(a), reel, out, RECS, NOW, self.think)
        return bad, sorted(out.glob("slide-*")), (out / "caption.txt").read_text("utf8")

    def test_someone_elses_file_is_never_used(self):
        bad, slides, cap = self.make(files=[self.file("other", "NOT THIS")])
        self.assertEqual((bad, len(slides)), ([], 2)); self.assertNotIn("NOT THIS", cap)
    def test_unknown_owner_is_never_used(self):
        self.assertNotIn("NOT THIS", self.make(files=[self.file("", "NOT THIS")])[2])
    def test_without_a_statement_it_says_unverified(self):
        cap = self.make()[2]
        self.assertIn("Unverified", cap); self.assertNotIn("Test Office", cap)
    def test_ticked_statement_becomes_the_source(self):
        bad, slides, cap = self.make(backs=[URL])
        self.assertEqual((bad, len(slides)), ([], 3)); self.assertIn(f"Source: Test Office, {URL}", cap); self.assertNotIn("Unverified", cap)
    def test_unknown_statement_does_not_count(self): self.assertIn("Unverified", self.make(backs=["https://example.test/other"])[2])
    def test_credit_is_given(self): self.assertIn("Credit: A Person", self.make(files=[self.file("permission", "", "A Person")])[2])
    def test_overclaiming_is_held_back(self): self.assertTrue(self.make(headline="An attack is imminent")[0])
    def test_owner_words_may_say_none(self): self.assertEqual(self.make(headline="None of {this} is new.")[0], [])
    def test_meme_may_be_one_picture_and_joke(self):
        bad, slides, cap = self.make(type="meme", headline="Breaking: cat confirmed asleep \U0001F639", context="", files=[self.file()])
        self.assertEqual((bad, len(slides)), ([], 1)); self.assertIn("\U0001F639", cap); self.assertLessEqual(cap.count("#"), 5)
    def test_headline_alone_is_enough(self):
        bad, slides, _ = self.make(context=""); self.assertEqual((bad, len(slides)), ([], 1))
    def test_meme_of_words_alone(self): self.assertEqual(self.make(type="meme")[0], [])
    def test_hidden_photo_details_are_dropped(self):
        _, slides, _ = self.make(files=[self.file()])
        self.assertFalse(any(b"SECRET-PLACE" in p.read_bytes() for p in slides))
    def test_every_page_carries_only_its_own_credit(self):
        seen = []
        with mock.patch.object(design, "footer", lambda im, src, *a, **k: seen.append(src)):
            self.make(backs=[URL], files=[self.file("screenshot", "x")])
        self.assertEqual(seen, ["", "", "", "Test Office"])
    def test_longest_texts_stay_on_the_page(self):
        S, low = P.Size(False), []
        real = design.write
        with mock.patch.object(design, "write", lambda *a, **k: low.append(real(*a, **k)) or low[-1]):
            self.says = {"points": ["Other text " * 20] * 3, "lines": ["Other text " * 11], "caption": "Other text " * 80}
            self.make(headline="Word " * 24, files=[self.file("mine", "x")])
            self.make(type="meme", headline="Word " * 24, files=[self.file()])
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
                desk.make(a, True, self.t, RECS, NOW, self.think)
                self.assertEqual(len(r.call_args[0][1]), n)
    def drawn(self, **k):
        seen, real = [], design.write
        with mock.patch.object(design, "write", lambda im, xy, text, *a, **kk: seen.append(text) or real(im, xy, text, *a, **kk)):
            bad, _, cap = self.make(**k)
        self.assertEqual(bad, [])
        return " ".join(seen), cap
    def test_context_is_never_printed(self):
        for kind in ("meme", "info"):
            piece, cap = self.drawn(type=kind, headline="", context="PRIVATE note", files=[self.file("mine", "PRIVATE too")])
            self.assertNotIn("PRIVATE", piece + cap); self.assertIn("Written by robot", piece); self.assertIn("Robot caption.", cap)
            self.assertIn("PRIVATE note", self.asked[1]["content"]); self.assertIn("PRIVATE too", self.asked[1]["content"])
    def test_the_owners_headline_stays(self):
        piece, _ = self.drawn(type="meme", headline="My own joke")
        self.assertIn("My own joke", piece); self.assertNotIn("Written by robot", piece)
    def test_a_meme_can_be_the_picture_alone(self):
        piece, cap = self.drawn(type="meme", headline="", show=False, files=[self.file()])
        self.assertEqual(piece.strip(), ""); self.assertIn("Robot caption.", cap)
    def test_bad_words_from_the_writer_go_back(self):
        a = {"type": "info", "headline": "", "context": "The lights in the old harbour went out on Tuesday evening at 9.", "files": []}
        good = {"headline": "Harbour goes dark", "points": ["No light since 9."], "lines": [], "caption": "It was Tuesday."}
        for wrong in ({"headline": ""}, {"points": ["The lights in the old harbour went out on Tuesday."]}, {"points": ["17 people saw it."]}, {"caption": "War is imminent."},
                      {"points": []}, {"lines": ["one too many"]}, {"headline": "x" * 121}, {"caption": "Dark. #news"}, {"headline": "Dark \U0001F639"}):
            answers = iter([json.dumps(good | wrong), "no json", "```json\n" + json.dumps(good) + "\n```"])
            self.assertEqual(desk.words(a, [], True, lambda talk: next(answers)), good, wrong)
    def test_without_a_writer_the_job_is_held_and_nothing_leaks(self):
        with mock.patch("time.sleep"), self.assertRaises(desk.Held) as x:
            desk.words({"type": "meme", "headline": "", "context": "SECRET", "files": []}, [], True, mock.Mock(side_effect=RuntimeError))
        self.assertNotIn("SECRET", str(x.exception))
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
    def edited(self, look, **k):
        self.says = {"look": look, "reply": "Done."}
        a = {"type": "info", "headline": "", "context": "It was dark.", "show": True, "backs": [], "files": [], "edits": ["x"]} | k
        bad = desk.make(a, False, self.t, RECS, NOW, self.think)
        return bad, a["work"], sorted(self.t.glob("slide-*"))
    def test_a_word_gets_its_colour_and_the_rest_does_not(self):
        with design.look({"headline": {}, "text": {}, "words": [{"text": "two years", "color": "#ff4d5a", "how": "letters", "where": "headline"}]}):
            self.assertEqual({k: v[0] for k, v in design.marks("High in two years, Iran says", "headline").items()}, {2: "#ff4d5a", 3: "#ff4d5a"})
            self.assertEqual(design.marks("in two years", "text"), {})
        self.assertEqual((design.marks("two years", "headline"), design.LOOK), ({}, {}))
        self.assertEqual(design.spots("What Iran\u2019s navy did to Iran.", "iran"), [1, 5])
    def test_the_look_ends_with_the_piece(self):
        before = design.BG, design.INK, design.HOT
        bad, _, slides = self.edited({"background": "#ffffff"})
        self.assertEqual(bad, []); self.assertEqual((design.BG, design.INK, design.HOT), before)
        self.assertGreater(min(Image.open(slides[0]).getpixel((5, 5))), 245)
    def test_unreadable_colours_are_moved(self):
        for c, bg in (("#0c0d10", design.BG), ("#0000ff", design.BG), ("#ffe600", "#ffffff")):
            self.assertGreaterEqual(design.contrast(design.legible(c, bg), bg), 3)
        self.assertEqual(design.legible("#ff4d5a", design.BG), "#ff4d5a")
    def test_nonsense_from_the_model_is_dropped_and_told(self):
        bad, w, _ = self.edited({"words": [{"text": "not there", "color": "red"}, 7], "pace": "x", "times": [{"page": "page 9"}], "order": ["file 3"], "motion": [{"file": 5, "how": "draw"}], "headline": []})
        self.assertEqual((bad, w["look"]["words"], w["look"]["pace"], w["look"]["times"], w["look"]["order"], w["look"]["motion"]), ([], [], 1, [], [], []))
        self.assertIn("not there", w["reply"])
    def test_unverified_cannot_be_ordered_away(self):
        with mock.patch.object(P, "carousel") as c, mock.patch.object(check, "problems", return_value=[]):
            self.edited({"order": ["point 1"]})
        self.assertEqual(len(c.call_args[0][1]), 2)
    def test_an_animated_graph_is_not_given_away_on_the_cover(self):
        for how, there in (("draw", False), ("zoom in", True)):
            with mock.patch.object(P, "cover", wraps=P.cover) as c:
                self.edited({"motion": [{"file": 1, "how": how}]}, files=[self.file()])
            self.assertEqual(bool(c.call_args[0][6]), there)
    def test_a_change_keeps_what_was_there(self):
        _, old, _ = self.edited({"headline": {"size": "small"}}, backs=[URL])
        with mock.patch.object(desk, "words", wraps=desk.words) as w:
            bad, new, _ = self.edited(old["look"], backs=[URL], now=old, edits=["x", "y"])
        self.assertEqual((bad, new["said"], self.given["edits"], self.given["now"]["look"]), ([], old["said"], ["x", "y"], old["look"]))
        self.assertIn("exists already", self.asked[0]["content"])
    def test_edits_alone_add_no_words(self):
        self.assertEqual(desk.faults({"headline": "Mine", "points": [], "lines": [], "caption": ""}, {"type": "info", "headline": "Mine", "context": "", "files": []}, "{}"), [])
    def test_the_account_is_never_named(self):
        self.assertIn("it names the account", self.make(headline="By @Cniht")[0])
        seen = []
        with mock.patch.object(design, "footer", lambda im, src, handle, *a, **k: seen.append(handle)):
            self.make(backs=[URL], files=[self.file()])
        self.assertEqual(set(seen), {""})
    def graph(self, line="#1f77b4", fill="#cfe3f3"):
        im = Image.new("RGB", (600, 400), "white")
        d = ImageDraw.Draw(im)
        d.line((50, 200, 580, 200), fill="#dddddd", width=2); d.line((50, 350, 580, 350), fill="black", width=3)
        d.polygon([(60, 300), (570, 80), (570, 348), (60, 348)], fill=fill); d.line((60, 300, 570, 80), fill=line, width=5)
        return im
    def test_a_graph_is_drawn_from_left_to_right_and_ends_whole(self):
        im = self.graph()
        at = desk.moving(im, im.size, "draw")
        full, start, half, end = (np.asarray(x) for x in (im, at(0), at(.375), at(1)))
        self.assertTrue((end == full).all())
        self.assertTrue((start[100:340, 100:560].min(2) > 200).all())  # neither the line nor the pale area below it
        self.assertTrue((start[349:352, 60:570] == 0).mean() > .4)  # the axis stands from the start
        self.assertTrue((half[:, :250] == full[:, :250]).all()); self.assertFalse((half[:, 400:] == full[:, 400:]).all())
    def test_a_black_and_white_graph_appears_as_a_whole(self):
        im = self.graph("black", "#eeeeee")
        self.assertTrue((np.asarray(desk.moving(im, im.size, "draw")(0)) == 255).all())
    def test_every_motion_ends_well(self):
        im = self.graph()
        for how in desk.MOVES:
            at = desk.moving(im, (300, 200), how, 1, 0)
            self.assertEqual({at(t).size for t in (0, .5, 1)}, {(300, 200)})
            if how in ("draw", "grow", "zoom out", "fade"):
                self.assertLess(np.abs(np.asarray(at(1)).astype(int) - np.asarray(im.resize((300, 200), Image.LANCZOS))).mean(), 3, how)
    def store(self, order, edit=None, change=0):
        d, put = mock.Mock(), {}
        d.ask.return_value.json.return_value = {"key": "AAAA", "kind": "post", "change": change}
        d.get.side_effect = lambda key, i, n, parts, side="in": json.dumps(edit if side == "edit" else order).encode()
        d.put.side_effect = lambda key, i, n, data: put.__setitem__(n, data) or 1
        d.think.side_effect = lambda i, *talk: self.think(*talk)
        return d, put
    def test_a_change_is_stored_beside_the_old_piece(self):
        order = {"type": "info", "headline": "", "context": "It was dark.", "edits": "bigger", "show": True, "backs": [], "files": []}
        d, put = self.store(order)
        self.assertEqual(desk.job(d, "0" * 32, NOW, RECS), ("ready", "post"))
        first = json.loads(put[0]); self.assertEqual((first["edits"], [f["n"] for f in first["files"]]), (["bigger"], [1, 2]))
        d, put = self.store(order, {"edits": ["bigger", "red"], "now": first["work"]}, 1)
        self.assertEqual(desk.job(d, "0" * 32, NOW, RECS, 1), ("ready", "post"))
        self.assertEqual((sorted(put), json.loads(put[20])["edits"]), ([20, 21, 22], ["bigger", "red"]))
        self.assertEqual(desk.job(d, "0" * 32, NOW, RECS, 2)[0], None)  # an older order than the one listed
    def test_a_change_that_fails_keeps_the_piece(self):
        d, put = self.store({}, {}, 1)
        with mock.patch("sys.stdout", io.StringIO()):
            desk.job(d, "0" * 32, NOW, RECS, 1)
        self.assertEqual((put, d.ask.call_args[1]["json"]["kept"], d.ask.call_args[1]["json"]["state"]), ({}, True, "ready"))
    def test_a_second_change_in_one_run_is_made(self):
        d, lists = mock.Mock(), [[("a", 0)], [("a", 1)], [("a", 1)]]
        d.ask.side_effect = lambda *a: mock.Mock(json=lambda: [{"id": i, "state": "job", "change": c} for i, c in lists.pop(0)])
        with mock.patch.object(desk, "Desk", return_value=d), mock.patch.object(desk, "job", return_value=("ready", "post")) as job, mock.patch.object(desk.analyse, "load", return_value=[]), \
                mock.patch("autopost.__main__.notify"), mock.patch("sys.stdout", io.StringIO()), mock.patch.dict("os.environ", {"DESK_URL": "https://example.test", "DESK_ROBOT_KEY": "x", "GITHUB_EVENT_NAME": "schedule"}):
            desk.main()
        self.assertEqual([c[0][4] for c in job.call_args_list], [0, 1])
    def run_main(self, lists, states, event="workflow_dispatch"):
        """Runs the robot against a store that shows `lists` one after another (the last one stays), with a clock that only moves when it sleeps."""
        clock, lists, states = [0], list(lists), iter(states)
        d = mock.Mock()
        d.ask.side_effect = lambda *a: mock.Mock(json=lambda: [{"id": i, "state": "job"} for i in (lists.pop(0) if len(lists) > 1 else lists[0])])
        with mock.patch.object(desk, "Desk", return_value=d), mock.patch.object(desk, "job", side_effect=lambda *a: (next(states), "post")) as job, \
                mock.patch.object(desk.analyse, "load", return_value=[]), mock.patch("autopost.__main__.notify") as told, mock.patch("sys.stdout", io.StringIO()), \
                mock.patch.object(desk.time, "monotonic", lambda: clock[0]), mock.patch.object(desk.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), \
                mock.patch.dict("os.environ", {"DESK_URL": "https://example.test", "DESK_ROBOT_KEY": "x", "GITHUB_EVENT_NAME": event}):
            desk.main()
        return [c[0][1] for c in job.call_args_list], told.call_count, clock[0]
    def test_a_woken_run_waits_for_its_job(self):
        self.assertEqual(self.run_main([[], [], ["a"]], ["ready"]), (["a"], 1, 20))
        self.assertEqual(self.run_main([[]], []), ([], 0, desk.WAIT))
        self.assertEqual(self.run_main([[]], [], "schedule"), ([], 0, 0))
    def test_a_job_sent_meanwhile_is_made_and_none_twice(self):
        self.assertEqual(self.run_main([["a"], ["b", "a"]], ["ready", "failed"]), (["a", "b"], 2, 0))
    def test_a_job_that_is_not_there_yet_is_tried_again(self):
        self.assertEqual(self.run_main([["a"]], [None, "ready"]), (["a", "a"], 1, 10))
    def test_a_wiped_job_is_left_alone(self):
        d = mock.Mock()
        d.ask.side_effect = desk.Gone
        self.assertEqual(desk.job(d, "0" * 32, NOW, RECS)[0], None); self.assertEqual(d.ask.call_count, 1)


if __name__ == "__main__":
    unittest.main()
