"""What the owner sets off in the situation room (desk/situation.js), run by .github/workflows/room.yml. Nothing here posts, and no language model is asked.

python -m intel.room alert    a phone alert about one event of grade 3 or 4, to NTFY_TOPIC
python -m intel.room brief    a folder in queue/ with the event's data, for an event that has no piece: an order for one, which intel/run.py takes up
python -m intel.room mark     the owner's word on one thought of the mind, data/mind/marks.jsonl: THOUGHT and MARK in the environment, and WHY if it was wrong. It changes no weight and no answer; the next thoughts about that region are told
python -m intel.room settle   the owner's answer to a forecast the record does not settle clearly, data/forecast_answers.jsonl: FORECAST and ANSWER in the environment
python -m intel.room diary    one line in the diary, data/intel_state.json. Only while intel.yml is not running: it would lose its readings over a conflict

REGION and FROM in the environment name the event. They are only looked up: everything that is sent or stored is read from data/osint/ again.
Alert, mark, settle and diary need the standard library only, so that the phone does not wait for an installation."""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

from . import blocked
from .osint import digest, escalation, store

ROOT = store.ROOT
WORDS = ("one kind of evidence", "two kinds of evidence", "three kinds of evidence and an official statement", "four kinds of evidence from four sites")  # as in desk/situation.js
WAIT = "caption-to-write.txt"  # never caption.txt: intel/run.py would take the folder for an approved piece
FRESH = timedelta(hours=48)  # an event that ended longer ago makes no piece: what is reported now would be about something else. The same in desk/situation.js
PLACEHOLDER = """CAPTION TO BE WRITTEN

This folder holds the data of one event (event.json) and is an order for a piece about it. The robot makes the piece at its next normal time, if a judgement holds up, and hands it over as a zip. It is not stored here.
Put caption.txt here only together with reel.mp4 or slide-1.jpg, slide-2.jpg and so on: from then on it counts as an approved piece instead.
"""


def when(t):
    return datetime.fromisoformat(t).astimezone(timezone.utc)


def name(region, start):
    """The event's own name, the same as `folder` in desk/situation.js."""
    return f"event-{re.sub('[^a-z0-9]+', '-', region.lower()).strip('-')}-{when(start):%Y-%m-%d-%H%M}"


def find(region, start, now, data=store.DATA):
    """The event as the newest run saw it, with every unusual reading in its hours. LookupError when the digest does not have it."""
    lines, event = digest.read(data, now, 9), None
    for d in lines:
        for e in d.get("events", []):
            if e["r"] == region and when(e["from"]) == when(start):
                event = e | {"seen": d["at"]}
    if not event:
        raise LookupError("this event is not in data/osint/digest/")
    odd = {}
    for d in lines:
        for u in d.get("unusual", []):
            if u["r"] == region and when(event["from"]) <= when(u["at"]) < when(event["to"]):
                odd[u["s"], u["t"], u["at"]] = u
    n = escalation.rank(event["grade"]) + 1 if "grade" in event else 2 if len(event["f"]) > 1 else 1
    return event | {"n": n, "name": name(region, event["from"]), "unusual": sorted(odd.values(), key=lambda u: -abs(u["z"]))}


def posted(root=ROOT):
    return store._json(root / "data" / "intel_state.json").get("posted", {})


def message(e, piece):
    """(title, text) of the phone alert."""
    counted = [u for u in e["unusual"] if not u.get("d")]
    top = f"{counted[0]['z']:+.2f}, {counted[0]['f']} {counted[0]['t']}, {counted[0]['s']}, read {when(counted[0]['at']):%d %b %H:%M} UTC" if counted else "NO DATA in the digest"
    url = piece.get("zip") if isinstance(piece, dict) else None
    return f"Event, grade {e['n']} of 4: {e['r']}", "\n".join([
        f"{e['r']}, {when(e['from']):%d %b %Y %H:%M} to {when(e['to']):%d %b %H:%M} UTC",
        f"Grade {e['n']} of 4: {WORDS[e['n'] - 1]}" if e["n"] else "Grade not known",
        "Kinds of evidence: " + ", ".join(f"{f} ({s})" for f, s in e["f"].items()),
        f"Strongest z-score: {top}",
        f"Official statements beside it, not counted: {e.get('claims', 0)}",
        f"Brief: {url or 'no brief yet'}",
        f"As read on {when(e['seen']):%d %b %Y %H:%M} UTC, data/osint/digest/"])


def alert(e, root=ROOT):
    """A failure is an error: the diary must not say that something was sent when it was not."""
    if e["n"] < 3:
        raise ValueError(f"grade {e['n']} of 4 is too low for an alert")
    title, text = message(e, piece := posted(root).get(e["name"]))
    head = {"Title": title, "Tags": "rotating_light", "Priority": "high"} | ({"Click": piece["zip"]} if isinstance(piece, dict) and piece.get("zip") else {})
    to = f"{os.environ.get('NTFY_SERVER') or 'https://ntfy.sh'}".rstrip("/") + "/" + os.environ["NTFY_TOPIC"]
    with urllib.request.urlopen(urllib.request.Request(to, data=text.encode("utf8"), headers=head, method="POST"), timeout=20) as r:
        r.read()
    return f"sent to the phone, grade {e['n']} of 4"


def brief(e, now, root=ROOT, data=store.DATA):
    """queue/NAME/event.json and a placeholder for the caption. Never over something that is there."""
    from .osint.config import PriorityGeo, Registry  # needs the packages of requirements.lock
    if e["r"] in blocked.REGIONS:
        raise ValueError("the robot makes nothing about this region")
    if now - when(e["to"]) > FRESH:
        raise ValueError("the event ended more than 48 hours ago, which is too long for a piece")
    to, geo = root / "queue" / e["name"], PriorityGeo()
    if to.exists() or e["name"] in posted(root):
        raise FileExistsError("there is a folder or a piece for this event already")
    at = lambda s: s.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    kept, private = {}, {s["id"] for s in Registry().sources if s.get("analysis_only")}  # licences without commercial use: never in a piece
    for s in store.load(data, when(e["from"]) - timedelta(days=1)):  # a reading can be stored by a run of the day before or after
        kept.setdefault((s.source, s.signal_type, geo.home(s.geo), at(s)), []).append(s)

    def reading(u):
        found = kept.get((u["s"], u["t"], e["r"], f"{when(u['at']):%Y-%m-%dT%H:%M}"), [])
        return {"source": u["s"], "signal_type": u["t"], "family": u["f"], "at": u["at"], "z_score": u["z"], "counted": not u.get("d", False),
                "signals": [{"place": s.geo.region, "unit": s.unit, "confidence": s.confidence, "flags": list(s.flags), "provenance_hash": s.provenance_hash, "urls": [p.url for p in s.provenance],
                             "fetched_at": s.provenance[0].fetched_at.isoformat()} | ({} if s.attributes.get("role") == "prior_shift" else {"observed_value": s.observed_value}) for s in found]}  # a market's price is never passed on
    body = {"made": now.isoformat(timespec="seconds"), "region": e["r"], "from": e["from"], "to": e["to"], "grade": e["n"], "grade_means": WORDS[e["n"] - 1] if e["n"] else "not known", "score": e["score"],
            "families": e["f"], "official_statements_beside_it": e.get("claims", 0), "seen": e["seen"], "read_from": "data/osint/digest/", "readings": [reading(u) for u in e["unusual"] if u["s"] not in private]}
    to.mkdir(parents=True)
    (to / "event.json").write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", "utf8", newline="\n")
    (to / WAIT).write_text(PLACEHOLDER, "utf8", newline="\n")
    return "has a folder in queue/ with its data: a piece is ordered, not made yet"


MARKS = ("useful", "not useful", "wrong")  # as in desk/situation.js
WHY = ("it mixes up who did what", "it is about something older", "its sources do not say it", "it takes a claim for a finding", "another explanation was right")  # the rule a wrong brief broke. Fixed words, as in desk/situation.js
ANSWERS = ("yes", "no", "nobody can say")


def mark(thought, word, now, root=ROOT, why=""):
    """One line in data/mind/marks.jsonl, only ever added to: the last one about a thought counts. Nothing that was typed in gets there, for the file is public: that is why a reason is one of WHY and no free text."""
    path = root / "data" / "mind" / "briefs.jsonl"
    if word not in MARKS:
        raise ValueError("no such mark")
    if why and (why not in WHY or word != "wrong"):
        raise ValueError("no such reason, or a reason for something that was not wrong")
    if not any(json.loads(x)["id"] == thought and "held" not in json.loads(x) for x in (path.read_text("utf8").splitlines() if path.exists() else [])):
        raise LookupError("there is no brief of this thought")
    with open(path.with_name("marks.jsonl"), "a", encoding="utf8", newline="\n") as f:
        f.write(json.dumps({"at": now.isoformat(timespec="seconds"), "thought": thought, "mark": word} | ({"why": why} if why else {})) + "\n")


def settle(forecast, answer, now, root=ROOT):
    """One line in data/forecast_answers.jsonl, for a forecast that waits for it. intel/forecast.py takes it up at the next run."""
    f = store._json(root / "data" / "forecasts.json").get(forecast)
    if answer not in ANSWERS:
        raise ValueError("no such answer")
    if not f or not f.get("waits") or f.get("outcome") is not None or f.get("void"):
        raise LookupError("no forecast of this name waits for an answer")
    with open(root / "data" / "forecast_answers.jsonl", "a", encoding="utf8", newline="\n") as out:
        out.write(json.dumps({"at": now.isoformat(timespec="seconds"), "forecast": forecast, "answer": answer}) + "\n")


def diary(text, now, root=ROOT):
    """As `note` in intel/run.py, which cannot be used here because it needs every package. The same shape and the same length."""
    path = root / "data" / "intel_state.json"
    state = json.loads(path.read_text("utf8"))  # a file that cannot be read is an error, never begun anew
    state["log"] = (state.get("log", []) + [{"at": now.isoformat(timespec="seconds"), "text": text[:400]}])[-60:]
    path.write_text(json.dumps(state, indent=1), "utf8")


def main(argv=None, now=None):
    (what,), now = argv or sys.argv[1:], now or datetime.now(timezone.utc)
    if what == "mark":
        return mark(os.environ["THOUGHT"], os.environ["MARK"], now, why=os.environ.get("WHY", ""))
    if what == "settle":
        return settle(os.environ["FORECAST"], os.environ["ANSWER"], now)
    region, start = os.environ["REGION"], os.environ["FROM"]
    if what == "diary":
        try:
            who = find(region, start, now)["name"]
        except (LookupError, ValueError):
            who = "an event that is not known"  # the diary is public: nothing that was typed in gets there
        return diary(f"Situation room: {who} " + (os.environ.get("SAID") or f"failed, {'phone alert' if os.environ.get('ACTION') == 'alert' else 'folder in queue/'} not made. See the run of room.yml on GitHub"), now)
    e = find(region, start, now)
    said = {"alert": lambda: alert(e), "brief": lambda: brief(e, now)}[what]()
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a", encoding="utf8") as f:
            f.write(f"said={said}\nname={e['name']}\n")
    print(e["name"], said)


if __name__ == "__main__":
    main()
