"""What changed since the run before, one line per run in data/osint/digest/YYYY-MM-DD.jsonl. The other automations read these lines and not the signals, because that is quick.

at       when the run began
ok, bad  the sources that were read, and those that were not, with the reason
new      kinds of signal from a place never seen before (left out on the very first run)
moved    readings that differ from the one before by more than three times the smallest spread that makes sense for their type
normal   baselines that moved by more than that smallest spread, old and new
unusual  readings far from normal: s source, t type, f family, r region, z, d True when a known doubt keeps it from counting
events   linked signals with their grade; up True when the grade is higher than at the run before
quiet, back  sources that stopped or began to answer
unverified  readings that were marked and not counted, each with the reason, see verify.py
missing, shifts, suspect  see shadow.py, contamination.py and anomaly.py"""
import json
from datetime import timedelta

from . import store
from .correlate import STATEMENTS
from .escalation import rank


def folder(data):
    return data / "digest"


def remembered(data):
    return store._json(folder(data) / "last.json")


def name(s):
    return f"{s.source}|{s.signal_type}|{s.geo.region}"


def compare(last, at, judged, status, events, window, rules):
    """The line for this run, and what to remember for the next. `last`: what the run before left, {} at the first."""
    flat = {src: what for st in status.values() for src, what in st.items() if what != "off"}
    ok, bad = sorted(k for k, v in flat.items() if v.startswith("ok")), {k: v for k, v in flat.items() if not v.startswith("ok")}
    values, normals, line = dict(last.get("values", {})), dict(last.get("normals", {})), {"at": at.isoformat(timespec="seconds"), "ok": ok, "bad": bad}
    new, moved, shifted, odd = [], [], [], []
    for s in judged:
        k, floor = name(s), rules.get(s.signal_type, {}).get("floor")
        if s.signal_type in STATEMENTS:
            continue  # statements are events of their own, not readings to compare
        if last and k not in values:
            new.append(k)
        elif floor and k in values and abs(s.observed_value - values[k]) > 3 * floor:
            moved.append([k, values[k], round(s.observed_value, 4)])
        values[k] = round(s.observed_value, 4)
        if floor and s.baseline_value is not None:
            if k in normals and abs(s.baseline_value - normals[k]) > floor:
                shifted.append([k, normals[k], round(s.baseline_value, 4)])
            if k not in normals or abs(s.baseline_value - normals[k]) > floor:
                normals[k] = round(s.baseline_value, 4)
        if window.unusual(s):
            odd.append({"s": s.source, "t": s.signal_type, "f": s.family, "r": window.geo.home(s.geo), "z": s.z_score, "at": s.timestamp.isoformat(timespec="minutes")} | ({} if window.counts(s) else {"d": True}))
    grades, was = {}, last.get("grades", {})
    rows = []
    for e in events:
        grades[e.region] = max(e.grade, grades.get(e.region, "watch"), key=rank)
        rows.append({"r": e.region, "from": e.start.isoformat(timespec="minutes"), "to": e.end.isoformat(timespec="minutes"), "grade": e.grade, "score": e.score, "f": {f: s.source for f, s in e.strongest.items()},
                     "claims": len(e.claims)} | ({"up": True} if rank(e.grade) > rank(was.get(e.region)) else {}))
    silent = {k for k in last.get("silent", []) if k not in ok} | set(bad)
    line |= {"new": new, "moved": moved, "normal": shifted, "unusual": odd, "events": rows, "quiet": sorted(silent - set(last.get("silent", []))), "back": sorted(set(last.get("silent", [])) - silent)}
    return line, last | {"values": values, "normals": normals, "grades": grades, "silent": sorted(silent)}


def write(data, at, line, memory):
    to = folder(data)
    to.mkdir(parents=True, exist_ok=True)
    with open(to / f"{at:%Y-%m-%d}.jsonl", "a", encoding="utf8", newline="\n") as f:
        f.write(json.dumps({k: v for k, v in line.items() if v not in ([], {})}, ensure_ascii=False, separators=(",", ":")) + "\n")
    store.State._put(to / "last.json", memory, 1)


def read(data, now, days):
    """The lines of the last days, oldest first."""
    first = f"{now - timedelta(days=days):%Y-%m-%d}"
    return [json.loads(x) for p in sorted(folder(data).glob("2*.jsonl")) if p.stem >= first for x in p.read_text("utf8").splitlines() if x.strip()]
