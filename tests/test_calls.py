"""The day's calls of the language model (intel/calls.py), and what the log may say about Instagram. No network."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from autopost.instagram import Instagram, PublishError, reason
from intel import alert, brain, calls, collect, llm, mind, run, track, unit

CFG = {"timezone": "Asia/Kolkata", "post_at": ["07:30", "13:30", "19:30"], "alerts_a_day": 6, "live": True, "autopost": False, "handle": "", "api_version": "v23.0"}
utc = lambda h, m=0, d=2: datetime(2027, 1, d, h, m, tzinfo=timezone.utc)
local = lambda *a: utc(*a).astimezone(ZoneInfo("Asia/Kolkata"))


class Calls(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.audit = Path(t.name)
        p = mock.patch.object(llm, "AUDIT", self.audit)
        p.start()
        self.addCleanup(p.stop)
        self.state = {"posted": {}, "tries": {}}

    def spend(self, n, now):
        for _ in range(n):
            calls.count(self.state, now)

    def test_the_cap_is_the_one_of_the_desk(self):
        js = (collect.ROOT / "desk" / "worker.js").read_text("utf8")
        self.assertEqual(int(re.search(r"\bCALLS = (\d+)", js)[1]), calls.CALLS)
        self.assertLessEqual(calls.PIECE * len(CFG["post_at"]), calls.CALLS)

    def test_times_still_to_come_before_the_count_begins_anew(self):
        for at, n in ((local(0, 20), 3), (local(1, 59), 3), (local(2), 2), (local(7, 59), 2), (local(8), 1), (local(14), 0), (local(18, 30), 0), (local(23, 59), 0)):
            self.assertEqual(run.to_come(at, CFG), n, at)

    def test_night_alerts_leave_enough_for_every_normal_piece(self):
        """2 January 2027: two alerts at 01:25 UTC took about 12 calls, and the pieces of 08:00 and 14:00 found none."""
        calls.keep(self.state, utc(1, 25), run.to_come(local(1, 25), CFG))
        self.assertEqual(unit.rounds(self.state, utc(1, 25)), 2)
        self.spend(4, utc(1, 25))
        with self.assertRaisesRegex(unit.Skip, "0 of 16 a day, 12 are kept"):
            unit.rounds(self.state, utc(1, 26))
        for h in (2, 8, 14):
            calls.keep(self.state, utc(h), run.to_come(local(h), CFG))
            self.assertEqual(unit.rounds(self.state, utc(h)), 2, h)
            self.spend(4, utc(h))
        self.assertEqual(calls.free(self.state, utc(15)), 0)
        self.assertEqual(calls.free(self.state, utc(0, 1, 3)), 16)  # a new day

    def test_what_a_piece_did_not_need_is_free_for_the_next(self):
        calls.keep(self.state, utc(14), 0)
        self.assertEqual((calls.free(self.state, utc(14)), unit.rounds(self.state, utc(14)), unit.rounds(self.state, utc(14), 5)), (16, 3, 5))

    def test_the_mind_counts_too(self):
        (self.audit / "2027-01-02.jsonl").write_text('{"at": "2027-01-02T00:30:00+00:00"}\n' * 4, "utf8")
        self.assertEqual((calls.free(self.state, utc(3)), calls.free(self.state, utc(3, 0, 3))), (12, 16))

    def test_the_mind_waits_while_the_calls_are_kept(self):
        (self.audit / "data").mkdir()
        for made, a_day in ((4, 0), (0, 4)):
            (self.audit / "data" / "intel_state.json").write_text(json.dumps({"calls": {"day": f"{datetime.now(timezone.utc):%Y-%m-%d}", "made": made, "kept": 12}}), "utf8")
            (self.audit / "intel.toml").write_text("think_a_day = 1\n", "utf8")
            with mock.patch.object(collect, "ROOT", self.audit), mock.patch.object(mind, "hourly", return_value="x") as h, mock.patch.object(llm, "desk", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                mind.main(["--cycle"])
            self.assertEqual(h.call_args[0], (None, a_day))

    def test_an_alert_that_needs_the_model_waits_and_the_others_do_not(self):
        asks, plain = {"key": "assess-iran", "topic": "iran", "country": "iran", "make": unit.at_once}, {"key": "travel-oman", "topic": "oman", "country": "oman", "make": unit.changed}
        with mock.patch.object(alert, "FINDERS", (lambda *a: iter([asks, plain]),)), mock.patch.object(alert.blocked, "event", return_value=False), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIs(alert.find([1], self.state, utc(1), 6)[1], asks)
            calls.keep(self.state, utc(1), 3)
            self.spend(4, utc(1))
            self.assertIs(alert.find([1], self.state, utc(1), 6)[1], plain)
            self.assertEqual(self.state["tries"], {})  # not given up
            calls.keep(self.state, utc(14), 0)
            self.assertIs(alert.find([1], self.state, utc(14), 6)[1], asks)
        self.assertIn("alert waits", out.getvalue())

    def test_every_call_is_counted_and_the_word_of_the_desk_is_final(self):
        answers = [mock.Mock(status_code=s, json=lambda: {"text": "t"}) for s in (200, 503, 200, 429)]
        with mock.patch.dict("os.environ", {"DESK_URL": "https://desk/", "DESK_ROBOT_KEY": "k"}, clear=True), mock.patch.object(brain.requests, "Session") as s, mock.patch.object(brain.time, "sleep"):
            s.return_value.post.side_effect = answers
            think = brain.desk(partial(calls.count, self.state, utc(3)))
            think([]); think([])
            self.assertEqual(self.state["calls"]["made"], 3)
            with self.assertRaisesRegex(RuntimeError, "429"):
                think([])
        self.assertEqual(calls.free(self.state, utc(3)), 0)

    def test_a_run_keeps_calls_for_the_piece_that_is_due_and_then_gives_them_to_it(self):
        seen = []
        state = {"posted": {"study-x": {"zip": "z", "at": "2027-01-01T14:00:00+00:00"}}, "tries": {}, "last_day": "2027-01-02 07:30", "last_report": ""}
        for live in (True, False):
            with tempfile.TemporaryDirectory() as t, mock.patch.object(run, "STATE", Path(t) / "s.json"), mock.patch.object(run.collect, "run"), mock.patch.object(run.collect, "save"), mock.patch.object(run, "upkeep", return_value=[]), \
                    mock.patch.object(run, "client", side_effect=PublishError("x")), mock.patch.object(run, "pictures"), mock.patch.object(run, "on_request"), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(run, "instant", side_effect=lambda s, *a: seen.append(("alert", s["calls"]["kept"]))), mock.patch.object(run, "make", side_effect=lambda t, n, s, c: seen.append(("piece", s["calls"]["kept"]))):
                run.STATE.write_text(json.dumps(state), "utf8")
                run.main(CFG | {"live": live}, local(8, 30))
                seen.append(json.loads(run.STATE.read_text("utf8"))["calls"]["kept"])
        self.assertEqual(seen, [("alert", 8), ("piece", 4), 4, 0])


class WhyInstagramRefuses(unittest.TestCase):
    """The log of this repo is public, so it gets numbers and words of our own."""
    SECRET = "IGAAsecret"

    def refused(self, status, body):
        with mock.patch("autopost.instagram.requests.request", return_value=mock.Mock(status_code=status, content=b"x", text=str(body), json=lambda: body)), self.assertRaises(PublishError) as e:
            Instagram("178414", self.SECRET, "v23.0")._call("GET", "178414/media")
        return e.exception

    def test_the_numbers_are_told_and_nothing_else(self):
        e = self.refused(400, {"error": {"message": f"Error validating access token {self.SECRET} of 178414", "type": self.SECRET, "code": 190, "error_subcode": 463, "fbtrace_id": "A1b"}})
        self.assertEqual(reason(e), "PublishError, status 400, code 190, subcode 463 (the key IG_ACCESS_TOKEN is no longer valid)")
        self.assertEqual(reason(self.refused(403, {"error": {"code": 10}})), "PublishError, status 403, code 10 (a permission is missing)")

    def test_an_answer_of_another_shape_gives_no_words_away(self):
        for body in ({"error": self.SECRET}, {"error": {"code": self.SECRET, "error_subcode": [self.SECRET]}}, {"error": {"code": True}}, {"error": None}, {}):
            self.assertEqual(reason(self.refused(500, body)), "PublishError, status 500")
        self.assertEqual(reason(ValueError(self.SECRET)), "ValueError")
        self.assertEqual(reason(PublishError(self.SECRET)), "PublishError")

    def test_both_lines_of_the_log_say_why(self):
        ig, e = mock.Mock(), PublishError(self.SECRET, "status 400, code 190")
        ig._call.side_effect = e
        with tempfile.TemporaryDirectory() as t, mock.patch.object(track, "FILE", Path(t) / "r.json"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(track.update(ig, {"posted": {"news-a": {"id": "1", "at": "2027-01-01T00:00:00+00:00"}}}, utc(12)), 1)
        self.assertEqual(out.getvalue(), "result not readable: PublishError, status 400, code 190\n")


if __name__ == "__main__":
    unittest.main()
