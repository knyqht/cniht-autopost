"""Runs the collectors that are due, side by side. One that fails is reported and never stops another."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .collectors import ALL
from .collectors.base import Context
from .config import PriorityGeo, Registry
from .net import FIXTURES, Fetcher, Limiter
from .store import State


@dataclass
class Report:
    at: datetime
    dry: bool
    signals: list = field(default_factory=list)
    status: dict = field(default_factory=dict)  # collector -> {source: "ok: 9 signals", "off", "no reading: why"}
    log: list = field(default_factory=list)


class Memory(State):
    """State for a dry run: starts from the test files and is forgotten."""

    def __init__(self):
        self.d = json.loads((FIXTURES / "state.json").read_text("utf8"))

    def read(self, name):
        return self.d.get(name, {})

    def write(self, name, data):
        self.d[name] = data


def due(registry, state, now):
    last = state.read("runs")
    return [n for n, c in registry.collectors.items()
            if c["enabled"] and (n not in last or now - datetime.fromisoformat(last[n]) >= timedelta(minutes=c["every_minutes"] - 2))]


def run(only=None, dry=False, now=None, registry=None, geo=None, state=None, collectors=ALL, fetcher=Fetcher):
    if dry:
        now = now or datetime.fromisoformat(json.loads((FIXTURES / "manifest.json").read_text("utf8"))["now"])
    now = now or datetime.now(timezone.utc)
    registry, geo, state = registry or Registry(dry=dry), geo or PriorityGeo(), state or (Memory() if dry else State())
    if unknown := set(only or ()) - set(registry.collectors):
        raise ValueError(f"unknown collector: {sorted(unknown)}")
    names, rep, limiter = only or (list(registry.collectors) if dry else due(registry, state, now)), Report(now, dry), Limiter()

    def one(name):
        c, log = collectors[name](), []
        try:
            return name, *c.run(Context(now, dry, registry, geo, state, fetcher(name, c.version, limiter, log, now, dry))), log
        except Exception as e:  # a fault in the collector itself
            return name, [], {"*": f"no reading: {type(e).__name__}"}, log

    with ThreadPoolExecutor(max(1, len(names))) as ex:
        for name, signals, status, log in ex.map(one, names):
            rep.signals += signals
            rep.status[name] = status
            rep.log += log
    state.write("runs", state.read("runs") | {n: now.isoformat() for n in names})
    return rep
