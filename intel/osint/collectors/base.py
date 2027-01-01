"""What all collectors share. Each source is read on its own: a broken one gives "no reading" and the others go on."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..config import PriorityGeo, Registry
from ..net import FetchError, Fetcher
from ..signal import Signal


@dataclass
class Context:
    now: datetime
    dry: bool
    registry: Registry
    geo: PriorityGeo
    state: object
    fetch: Fetcher


class NoReading(Exception):
    """The source answered, but with nothing that can be trusted. Its text is shown in the report."""


class Collector:
    name = version = family = ""
    kinds: dict = {}  # kind of source in the registry -> name of the method that reads it

    def run(self, ctx):
        self.ctx, self.unmatched, out, status = ctx, [], [], {}  # unmatched: titles that fit no word list, shown with --unmatched
        for s in ctx.registry.of(self.name):
            on = ctx.registry.state(s)
            if on != "on":
                status[s["id"]] = on
                continue
            try:
                got = list(getattr(self, self.kinds[s["kind"]])(s))
                out += got
                status[s["id"]] = f"ok: {len(got)} signals"
            except (NoReading, FetchError) as e:
                status[s["id"]] = f"no reading: {e}"
            except Exception as e:  # a changed layout; only the type, because the text may quote the page
                status[s["id"]] = f"no reading: {type(e).__name__}"
        return out, status

    def signal(self, src, kind, geo, value, provenance, complete=1.0, at=None, **more):
        return Signal(src["id"], kind, self.family, geo, at or self.ctx.now, float(value), round(src["reliability"] * max(0.0, min(1.0, complete)), 3),
                      tuple(provenance), **more)
