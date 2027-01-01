"""What is kept. data/osint/YYYY-MM.jsonl, public, one line per run: the signals, where each came from, and every failed call.
data/osint/state.json, public: when each collector last ran, and totals. .osint_state/, private, never in git: single ships."""
from __future__ import annotations

import json
import threading
from datetime import datetime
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


def load(folder=DATA, months=3):
    return [s for p in sorted(folder.glob("2*.jsonl"))[-months:] for x in p.read_text("utf8").splitlines() if x.strip() for s in unpack(json.loads(x))]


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
