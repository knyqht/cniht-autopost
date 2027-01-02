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
        self.events, self.complete = [], []  # rows for the ledger of incidents, and the months they make complete (ledger.py)
        for s in ctx.registry.of(self.name):
            on = ctx.registry.state(s)
            if on != "on":
                if s.get("probe") and ctx.state.recall("probe-" + s["id"]):
                    ctx.state.note("probe-" + s["id"], {})  # switched off again: the next time it is on it is tried anew
                status[s["id"]] = on
                continue
            try:
                if s.get("probe"):
                    self.probe(s)
                got = list(getattr(self, self.kinds[s["kind"]])(s))
                out += got
                status[s["id"]] = f"ok: {len(got)} signals"
            except (NoReading, FetchError) as e:
                status[s["id"]] = f"no reading: {e}"
            except Exception as e:  # a changed layout; only the type, because the text may quote the page
                status[s["id"]] = f"no reading: {type(e).__name__}"
        return out, status

    def key(self, src):
        """The header that carries its key, if it needs one."""
        return {src["header"]: self.ctx.registry.secret(src["secrets"][0])} if src.get("header") else {}

    def probe(self, src):
        """One request, never repeated, before a source that was switched on by its key or its confirmed terms is read for the first time. If it fails, the source is not read in this run and is tried
        again in the next. store.beat counts the failures, and from the second in a row store.health tells the owner."""
        name = "probe-" + src["id"]
        if self.ctx.state.recall(name):
            return
        try:
            if src["probe_has"] not in self.ctx.fetch.ask("GET", src["probe"], headers=self.key(src), tries=1).text:
                raise NoReading("the reply is not what it should be")
        except (NoReading, FetchError) as e:
            raise NoReading(f"{src['id']}_probe_failed: {e}") from None
        self.ctx.state.note(name, {"passed": self.ctx.now.isoformat(timespec="seconds")})

    def signal(self, src, kind, geo, value, provenance, complete=1.0, at=None, **more):
        return Signal(src["id"], kind, self.family, geo, at or self.ctx.now, float(value), round(src["reliability"] * max(0.0, min(1.0, complete)), 3),
                      tuple(provenance), **more)
