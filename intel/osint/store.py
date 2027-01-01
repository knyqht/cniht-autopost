"""Signals and the provenance log, one line each in monthly files, and the collectors' private memory (.osint_state/, never in git)."""
from __future__ import annotations

import json
from pathlib import Path

from .signal import Signal

ROOT = Path(__file__).resolve().parents[2]
DATA, PRIVATE = ROOT / "data" / "osint", ROOT / ".osint_state"


def _append(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)


def save(report, folder=DATA):
    """Readings from test files never reach the real store."""
    if report.dry or any(s.is_fixture for s in report.signals):
        raise ValueError("a dry run is never stored")
    month = f"{report.at:%Y-%m}"
    _append(folder / f"signals-{month}.jsonl", (s.to_dict() for s in report.signals))
    _append(folder / f"provenance-{month}.jsonl", report.log)


def load(folder=DATA, months=3):
    return [Signal.from_dict(json.loads(x)) for p in sorted(folder.glob("signals-*.jsonl"))[-months:] for x in p.read_text("utf8").splitlines() if x]


class State:
    """What a collector must remember between runs."""

    def __init__(self, folder=PRIVATE):
        self.folder = folder

    def read(self, name):
        p = self.folder / f"{name}.json"
        try:
            return json.loads(p.read_text("utf8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def write(self, name, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        new = self.folder / f"{name}.new"
        new.write_text(json.dumps(data, separators=(",", ":")), "utf8")
        new.replace(self.folder / f"{name}.json")
