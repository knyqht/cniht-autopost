"""The only way the mind (intel/mind.py) reaches a language model: counted, checked and written down. It asks the model behind the desk (desk/worker.js), no other.

An answer that does not have the exact shape of its step (desk/steps.json, which the worker uses too) is no answer. Whatever goes wrong, the caller gets None and never an error.
Every call that went out is one line in data/mind/audit/YYYY-MM-DD.jsonl: the hash of what was asked (never the words: they may be a newspaper's), and the checked answer with its hash.
The caps are counted from those lines, because they are saved with the readings. A count in .osint_state/ would begin at zero at every run on GitHub and hold nothing back.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from . import collect

AUDIT = collect.ROOT / "data" / "mind" / "audit"
STEPS = json.loads((collect.ROOT / "desk" / "steps.json").read_text("utf8"))
THOUGHT, HOUR = 4, 4  # calls one thought may take, and calls in any 60 minutes. The worker has a cap of its own, 16 a day, which the assessments share
LONG, MANY = 400, 200  # characters in one text, items in one list: more is no answer but a flood
TYPES = {"object": dict, "array": list, "string": str, "integer": int}


class NoAnswer(Exception):
    """Why there is no answer, in words that may stand in a public log."""


class NotReady(NoAnswer):
    """The model cannot be asked in this run at all, so asking again would only use up calls."""


def wrong(x, shape, at="answer"):
    """The first thing in x that does not fit its shape, in words, or None."""
    if not isinstance(x, TYPES[shape["type"]]) or isinstance(x, bool):
        return f"{at} is no {shape['type']}"
    if shape["type"] == "object":
        if lacking := [k for k in shape["required"] if k not in x]:
            return f"{at} lacks {', '.join(lacking)}"
        return next((w for k in shape["required"] if (w := wrong(x[k], shape["properties"][k], k))), None)
    if shape["type"] == "array":
        return f"{at} is too long" if len(x) > MANY else next((w for v in x if (w := wrong(v, shape["items"], at))), None)
    if shape["type"] == "string" and len(x) > LONG:
        return f"{at} is too long"
    return f"{at} is not one of the choices" if "enum" in shape and x not in shape["enum"] else None


def only(x, shape):
    """A fitting answer without anything that was not asked for, such as a number for how sure the model feels."""
    if shape["type"] == "object":
        return {k: only(x[k], shape["properties"][k]) for k in shape["required"]}
    return [only(v, shape["items"]) for v in x] if shape["type"] == "array" else x


def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def rows(day, folder=None):
    """The lines of one day. One that cannot be read still counts as a call: a broken file must not open the cap."""
    p, out = (folder or AUDIT) / f"{day:%Y-%m-%d}.jsonl", []
    for x in p.read_text("utf8").splitlines() if p.exists() else []:
        try:
            out.append(json.loads(x))
        except ValueError:
            out.append({"at": datetime.combine(day, datetime.max.time(), timezone.utc).isoformat()})
    return out


def stored(thought, folder=None):
    """{step: answer} of an earlier thought, for a replay. It reads files and can ask no model. ValueError when an answer is not the one that was written down."""
    at, out = datetime.strptime(thought[:8], "%Y%m%d").date(), {}
    for r in [*rows(at, folder), *rows(at + timedelta(days=1), folder)]:
        if r.get("thought") == thought and r["outcome"] == "ok":
            if digest(r["said"]) != r["response"]:
                raise ValueError(f"the stored answer was changed: {r['step']}")
            out[r["step"]] = r["said"]
    return out


class Client:
    """One thought's line to the model: client(step, messages) -> the checked answer, or None."""

    def __init__(self, door, thought, a_day, folder=None, clock=lambda: datetime.now(timezone.utc), seconds=200):
        self.door, self.thought, self.a_day, self.folder, self.clock = door, thought, a_day, folder or AUDIT, clock
        self.made, self.end, self.shut = 0, time.monotonic() + seconds, False

    def left(self):
        """How many calls may still go out now: the smallest of what the thought, the hour and the day leave."""
        now = self.clock()
        today, before = rows(now.date(), self.folder), rows(now.date() - timedelta(days=1), self.folder)
        hour = sum(now - datetime.fromisoformat(r["at"]) < timedelta(hours=1) for r in [*before, *today])
        return 0 if self.shut else max(0, min(THOUGHT - self.made, HOUR - hour, self.a_day - len(today)))

    def __call__(self, step, messages):
        for _ in range(2):  # once more if the answer has the wrong shape. It is paid from the same budget
            seconds = self.end - time.monotonic()
            if self.left() < 1 or seconds < 5:
                return None
            self.made, said, outcome = self.made + 1, None, "ok"
            try:
                text = self.door(step, messages, seconds)
                said = json.loads(text[text.index("{"):text.rindex("}") + 1])
                if why := wrong(said, STEPS[step]):
                    said, outcome = None, f"wrong shape: {why}"
                else:
                    said = only(said, STEPS[step])
            except NoAnswer as e:
                outcome, self.shut = f"no answer: {e}", isinstance(e, NotReady)
            except (ValueError, TypeError, AttributeError, RecursionError):
                said, outcome = None, "wrong shape: no JSON"
            except Exception as e:  # its text could name the address
                outcome = f"no answer: {type(e).__name__}"
            self.note(step, messages, said, outcome)
            if said is not None:
                return said
        return None

    def note(self, step, messages, said, outcome):
        now = self.clock()
        row = {"at": now.isoformat(timespec="seconds"), "thought": self.thought, "step": step, "request": digest(messages), "outcome": outcome}
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / f"{now:%Y-%m-%d}.jsonl", "a", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(row | ({"response": digest(said), "said": said} if said is not None else {}), ensure_ascii=False) + "\n")


def desk():
    """The model behind the desk, asked for one step, or None where the keys are not set."""
    e, url = os.environ, os.environ.get("DESK_URL", "").strip().rstrip("/")
    if not url or not e.get("DESK_ROBOT_KEY"):
        return None
    head = {"x-robot-key": e["DESK_ROBOT_KEY"]} | {h: e[k] for h, k in (("CF-Access-Client-Id", "DESK_ACCESS_ID"), ("CF-Access-Client-Secret", "DESK_ACCESS_SECRET")) if e.get(k)}

    def door(step, messages, seconds):
        try:
            r = requests.post(url + "/api/assess", json={"step": step, "messages": messages}, headers=head, timeout=min(170, seconds), allow_redirects=False)
        except requests.RequestException as x:  # its text would name the address, and the log is public
            raise NoAnswer(f"the desk could not be reached: {type(x).__name__}") from None
        if r.status_code != 200:
            raise (NoAnswer if r.status_code == 503 else NotReady)(f"the desk answered {r.status_code}")
        got = r.json()
        if got.get("step") != step:  # a worker from before desk/steps.json answers with an assessment
            raise NotReady("the desk does not know the steps yet: deploy desk/worker.js")
        return got["text"]
    return door
