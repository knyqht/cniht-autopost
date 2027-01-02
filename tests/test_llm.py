"""The line to the language model (intel/llm.py): caps, shapes, the audit and the replay. No network."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from intel import llm

NOW = datetime(2027, 1, 20, 12, 30, tzinfo=timezone.utc)
GOOD = {"hypotheses": [{"text": "one"}, {"text": "two"}]}
ASK = [{"role": "user", "content": "words of a newspaper"}]


class Line(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder, self.now, self.calls = Path(d.name) / "audit", NOW, 0

    def client(self, *answers, a_day=99, thought="202701201230-q", **k):
        answers = iter(answers)

        def door(step, messages, seconds):
            self.calls += 1
            a = next(answers, json.dumps(GOOD))
            if isinstance(a, Exception):
                raise a
            return a
        return llm.Client(door, thought, a_day, self.folder, lambda: self.now, **k)

    def lines(self):
        return [json.loads(x) for p in sorted(self.folder.glob("*")) for x in p.read_text("utf8").splitlines()]

    def test_an_answer_is_checked_and_written_down(self):
        self.assertEqual(self.client("Sure: " + json.dumps(GOOD | {"confidence": .97}))("frame", ASK), GOOD)  # a number nobody asked for is dropped
        (r,) = self.lines()
        self.assertEqual((r["outcome"], r["said"], r["response"], r["request"]), ("ok", GOOD, llm.digest(GOOD), llm.digest(ASK)))
        self.assertNotIn("newspaper", json.dumps(r))

    def test_other_shapes_are_no_answer(self):
        for step, bad in (("frame", "[]"), ("frame", "no"), ("frame", '{"hypotheses": "x"}'), ("frame", '{"hypotheses": [{}]}'), ("frame", json.dumps({"hypotheses": [{"text": "x" * 500}]})), ("frame", json.dumps({"hypotheses": [{"text": "x"}] * 300})),
                          ("weigh", '{"fits": [{"h": "H1", "e": "S1", "fit": 0.9}], "expects": []}'), ("weigh", '{"fits": [{"h": "H1", "e": "S1", "fit": "maybe"}], "expects": []}'),
                          ("weigh", '{"fits": [], "expects": [{"h": "H1", "see": "x", "way": "up", "days": true}]}'), ("doubt", None)):
            self.now += timedelta(hours=2)
            self.assertIsNone(self.client(bad, bad)(step, ASK), bad)
        self.assertEqual({r["outcome"].split(":")[0] for r in self.lines()}, {"wrong shape"})
        self.assertFalse([r for r in self.lines() if "said" in r])

    def test_one_bad_answer_is_asked_for_again(self):
        self.assertEqual(self.client("no")("frame", ASK), GOOD)
        self.assertEqual(self.calls, 2)

    def test_a_fault_is_none_and_never_an_error(self):
        for e in (llm.NoAnswer("x"), ValueError("x"), RuntimeError("https://secret.example"), KeyError("text")):
            self.now += timedelta(hours=2)
            self.assertIsNone(self.client(e, e)("frame", ASK))
        self.assertNotIn("secret", json.dumps(self.lines()))

    def test_a_door_that_is_shut_is_not_tried_again(self):
        c = self.client(llm.NotReady("the desk answered 429"))
        self.assertEqual((c("frame", ASK), c("look", ASK), self.calls, c.left()), (None, None, 1, 0))

    def test_four_calls_a_thought(self):
        with mock.patch.object(llm, "HOUR", 99):
            c = self.client()
            self.assertEqual([c("frame", ASK) is not None for _ in range(6)], [True] * 4 + [False] * 2)
        self.assertEqual(self.calls, 4)

    def test_the_hour_and_the_day_hold_across_runs(self):
        """Each run on GitHub begins with a fresh copy, so a new client must know the calls of the one before."""
        for _ in range(4):
            self.client()("frame", ASK)
        self.assertIsNone(self.client()("frame", ASK))
        self.now += timedelta(minutes=61)
        self.assertIsNotNone(self.client(a_day=5)("frame", ASK))
        self.assertIsNone(self.client(a_day=5)("frame", ASK))
        self.assertEqual(self.calls, 5)

    def test_the_hour_reaches_over_midnight(self):
        self.now = NOW.replace(hour=23, minute=50)
        for _ in range(4):
            self.client()("frame", ASK)
        self.now += timedelta(minutes=20)
        self.assertEqual(self.client().left(), 0)

    def test_a_broken_audit_does_not_open_the_cap(self):
        self.folder.mkdir()
        (self.folder / f"{NOW:%Y-%m-%d}.jsonl").write_text("<<<<<<<\n" * 4, "utf8")
        self.assertEqual(self.client().left(), 0)

    def test_no_time_left_no_call(self):
        self.assertIsNone(self.client(seconds=0)("frame", ASK))
        self.assertEqual(self.calls, 0)

    def test_stored_answers_come_back_unless_they_were_changed(self):
        self.client("no")("frame", ASK)
        self.assertEqual(llm.stored("202701201230-q", self.folder), {"frame": GOOD})
        self.assertEqual(llm.stored("202701201230-other", self.folder), {})
        p = next(self.folder.glob("*"))
        p.write_text(p.read_text("utf8").replace('"one"', '"won"'), "utf8")
        with self.assertRaises(ValueError):
            llm.stored("202701201230-q", self.folder)


class Door(unittest.TestCase):
    ENV = {"DESK_URL": "https://desk.example/", "DESK_ROBOT_KEY": "k"}

    def ask(self, status=200, body=None):
        with mock.patch.dict("os.environ", self.ENV), mock.patch.object(llm.requests, "post") as post:
            post.return_value.status_code, post.return_value.json.return_value = status, body or {}
            return llm.desk()("frame", ASK, 60), post

    def test_without_keys_there_is_no_door(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(llm.desk())

    def test_it_asks_for_one_step(self):
        text, post = self.ask(body={"step": "frame", "text": "{}"})
        self.assertEqual((text, post.call_args.kwargs["json"], post.call_args.kwargs["timeout"]), ("{}", {"step": "frame", "messages": ASK}, 60))

    def test_an_old_worker_or_an_empty_allowance_ends_the_run(self):
        for status, body in ((200, {"text": '{"worth": true}'}), (429, None), (400, None), (401, None)):
            with self.assertRaises(llm.NotReady):
                self.ask(status, body)
        with self.assertRaises(llm.NoAnswer) as e:
            self.ask(503)
        self.assertNotIsInstance(e.exception, llm.NotReady)


if __name__ == "__main__":
    unittest.main()
