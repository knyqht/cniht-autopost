"""What is kept. data/osint/YYYY-MM.jsonl, public, one line per run: the signals, where each came from, and every failed call.
data/osint/state.json, public: when each collector last ran, and totals. heartbeat.json, public: whether all is well. .osint_state/, private, never in git: single ships."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

from .signal import Geo, Provenance, Signal

ROOT = Path(__file__).resolve().parents[2]
DATA, PRIVATE = ROOT / "data" / "osint", ROOT / ".osint_state"
PLAIN = ("source", "signal_type", "family", "observed_value", "confidence", "baseline_value", "z_score", "unit")


def pack(report):
    """One run in one line. A payload many signals rest on is written once; what is empty is left out."""
    proofs, rows = {}, []
    for s in report.signals:
        d = {k: v for k in PLAIN if (v := getattr(s, k)) not in (None, "")}
        d["observed_value"] = round(s.observed_value, 5)
        d["geo"] = [s.geo.region] + ([s.geo.lat, s.geo.lon] if s.geo.lat is not None else [])
        d["p"] = [proofs.setdefault(p, len(proofs)) for p in s.provenance]
        if s.timestamp != report.at:
            d["timestamp"] = s.timestamp.isoformat()
        if s.direction != "unknown":
            d["direction"] = s.direction
        if s.flags:
            d["flags"] = s.flags
        if a := {k: v for k, v in s.attributes.items() if v not in ({}, [], None)}:
            d["attributes"] = a
        rows.append(d)
    return {"at": report.at.isoformat(), "proofs": [[p.url, p.fetched_at.isoformat(timespec="seconds"), p.collector, p.version, p.payload_sha256, p.size] for p in proofs],
            "signals": rows, "failed": [x for x in report.log if "sha256" not in x], "status": {k: v for st in report.status.values() for k, v in st.items() if not v.startswith("ok") and v != "off"}}


def unpack(d):
    when = datetime.fromisoformat
    proofs = [Provenance(u, when(t), c, v, h, n) for u, t, c, v, h, n in d["proofs"]]
    return [Signal(**{k: s[k] for k in (*PLAIN, "direction", "attributes") if k in s}, geo=Geo(*s["geo"]), timestamp=when(s.get("timestamp", d["at"])), flags=tuple(s.get("flags", ())),
                   provenance=tuple(proofs[i] for i in s["p"])) for s in d["signals"]]


def save(report, folder=DATA):
    """Readings from test files never reach the real store."""
    if report.dry or any(s.is_fixture for s in report.signals):
        raise ValueError("a dry run is never stored")
    line = json.dumps(pack(report), ensure_ascii=False, separators=(",", ":")) + "\n"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{report.at:%Y-%m}.jsonl", "a", encoding="utf8", newline="\n") as f:
        f.write(line)


def load(folder=DATA, since=None):
    """Every stored signal, or only those of runs since a time. By date and not by number of files: 60 days can touch four months."""
    month, day = (f"{since:%Y-%m}", f"{since:%Y-%m-%d}") if since else ("", "")
    return [s for p in sorted(folder.glob("2*.jsonl")) if p.stem >= month for x in p.read_text("utf8").splitlines()
            if x.strip() and x[7:17] >= day for s in unpack(json.loads(x))]  # each line begins {"at":"2027-01-01


def beat(report, folder=DATA):
    """heartbeat.json, public: when the last run finished, and for each source when it was last read and when it last gave each kind of signal; `failed`: how many times in a row it could not be read.
    Returns the kinds a source gave for the first time, so that a change in what it sends is noticed."""
    old, at, now = _json(folder / "heartbeat.json").get("sources", {}), report.at.isoformat(timespec="seconds"), {}
    seen, new = {}, []
    for s in report.signals:
        seen.setdefault(s.source, {}).setdefault(s.signal_type, []).append(s)
    for st in report.status.values():
        for src, what in st.items():
            if what == "off" or src == "*":  # *: the whole collector failed; its sources then simply grow old
                continue
            if what.startswith("no key") and not old.get(src, {}).get("ok"):  # it waits for its key and is no fault; one that had its key and lost it is
                continue
            was, ok = old.get(src, {}), what.startswith("ok")
            kinds = was.get("kinds", {}) | {k: at for k in seen.get(src, {})}
            new += [f"{src}: {k}" for k in kinds if k not in was.get("kinds", {})]
            now[src] = {"since": was.get("since", at), "ok": at if ok else was.get("ok"), "status": what, "kinds": kinds} | ({"failed": was.get("failed", 0) + 1} if what.startswith("no reading") else {})
    gone = {s for st in report.status.values() for s, what in st.items() if what == "off"}
    State._put(folder / "heartbeat.json", {"at": at, "seconds": report.seconds, "sources": {k: v for k, v in (old | now).items() if k not in gone}}, 1)
    return new


SILENT, UNREAD, GONE = timedelta(hours=3), timedelta(hours=26), timedelta(days=7)  # GitHub starts an hourly job up to 2.1 hours late (measured); two readers run every 12 hours


OCCASIONAL = {"official_claim", "feed_coverage", "baseline_shift", "exercise_announcement", "telegram_mention", "cyber_incident", "rail_movement", "refugee_flow", "conflict_deaths"}  # officials may well say nothing for a week, receivers seldom go quiet, clouds can last, and UNHCR and UCDP count monthly


def health(now, on, folder=DATA, gated=()):
    """What is wrong, as {short name: words}. Empty when all is well. `on`: the sources that are switched on. `gated`: those that switch themselves on (`probe` in the registry). One failure of these is only
    written down; from the second in a row it is a fault, because the owner has just done their part and waits for it to work."""
    d, when = _json(folder / "heartbeat.json"), datetime.fromisoformat
    if not d:
        return {"run": "The collecting has never finished a run."}
    out = {}
    if now - when(d["at"]) > SILENT:
        out["run"] = f"The last finished run was {(now - when(d['at'])).total_seconds() / 3600:.0f} hours ago."
    for src, x in sorted((k, x) for k, x in d["sources"].items() if k in on):
        if "run" not in out and now - when(x["ok"] or x["since"]) > UNREAD:
            out[src] = f"{src} could not be read for over a day ({x['status']})."
        elif "run" not in out and src in gated and x.get("failed", 0) > 1:
            out[src] = f"{src} is switched on and failed {x['failed']} times in a row ({x['status']})."
        elif "run" not in out:
            for k, t in x["kinds"].items():
                if k not in OCCASIONAL and now - when(t) > GONE:
                    out[f"{src} {k}"] = f"{src} is read but has given no {k} for a week."
    return out


def _json(path):
    try:
        return json.loads(path.read_text("utf8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


class State:
    """What a collector must remember. `read` and `write`: private. `recall` and `note`: public, totals only, and kept only when the run is saved."""

    def __init__(self, private=PRIVATE, public=DATA / "state.json"):
        self.private, self.public, self.lock, self.notes = private, public, threading.Lock(), _json(public)

    def read(self, name):
        return _json(self.private / f"{name}.json")

    def write(self, name, data):
        self._put(self.private / f"{name}.json", data)

    def recall(self, name):
        return self.notes.get(name, {})

    def note(self, name, data):
        with self.lock:
            self.notes[name] = data

    def commit(self):
        self._put(self.public, self.notes, 1)

    @staticmethod
    def _put(path, data, indent=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_suffix(".new")
        new.write_text(json.dumps(data, separators=(",", ":"), indent=indent, sort_keys=True), "utf8", newline="\n")
        new.replace(path)
