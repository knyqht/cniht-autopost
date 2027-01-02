"""Runs the collectors that are due, side by side. One that fails is reported and never stops another."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .collectors import ALL
from .collectors.base import Context
from .config import PriorityGeo, Registry
from .net import FIXTURES, Fetcher, Limiter
from .store import State, _json


@dataclass
class Report:
    at: datetime
    dry: bool
    signals: list = field(default_factory=list)
    status: dict = field(default_factory=dict)  # collector -> {source: "ok: 9 signals", "off", "no reading: why"}
    log: list = field(default_factory=list)
    unmatched: dict = field(default_factory=dict)  # collector -> market titles that fit no word list
    incidents: list = field(default_factory=list)  # rows for the ledger, and the (source, month) they make complete
    covered: list = field(default_factory=list)
    seconds: float = 0.0
    unverified: dict = field(default_factory=dict)  # source -> {why: how many of its signals cannot stand as they are}, see verify.py


class Memory(State):
    """State for a dry run: starts from the test files and is forgotten."""

    def __init__(self):
        d = _json(FIXTURES / "state.json")
        self.d, self.notes, self.lock = d["private"], d["public"], threading.Lock()

    def read(self, name):
        return self.d.get(name, {})

    def write(self, name, data):
        self.d[name] = data

    def commit(self):
        pass


def due(registry, state, now):
    """A little early is fine, because GitHub does not start on time; waiting for the full interval would skip every other run."""
    last = state.recall("runs")
    return [n for n, c in registry.collectors.items()
            if c["enabled"] and (n not in last or now - datetime.fromisoformat(last[n]) >= timedelta(minutes=c["every_minutes"] * .75))]


def run(only=None, dry=False, now=None, registry=None, geo=None, state=None, collectors=ALL, fetcher=Fetcher):
    if dry:
        now = now or datetime.fromisoformat(json.loads((FIXTURES / "manifest.json").read_text("utf8"))["now"])
    now = now or datetime.now(timezone.utc)
    registry, geo, state = registry or Registry(dry=dry), geo or PriorityGeo(), state or (Memory() if dry else State())
    if unknown := set(only or ()) - set(registry.collectors):
        raise ValueError(f"unknown collector: {sorted(unknown)}")
    began = time.monotonic()
    names, rep, limiter = only or (list(registry.collectors) if dry else due(registry, state, now)), Report(now, dry), Limiter()

    def one(name):
        c, log = collectors[name](), []
        try:
            got = c.run(Context(now, dry, registry, geo, state, fetcher(name, c.version, limiter, log, now, dry)))
            if left := getattr(c, "unmatched", None):
                rep.unmatched[name] = sorted(set(left))
            rep.incidents += getattr(c, "events", [])
            rep.covered += getattr(c, "complete", [])
            return name, *got, log
        except Exception as e:  # a fault in the collector itself
            return name, [], {"*": f"no reading: {type(e).__name__}"}, log

    with ThreadPoolExecutor(max(1, len(names))) as ex:
        for name, signals, status, log in ex.map(one, names):
            rep.signals += signals
            rep.status[name] = status
            rep.log += log
    # one that read nothing at all is tried again at the next run
    worked = [n for n in names if any(v.startswith("ok") for v in rep.status[n].values())]
    state.note("runs", state.recall("runs") | {n: now.isoformat() for n in worked})
    rep.seconds = round(time.monotonic() - began, 1)
    return rep
