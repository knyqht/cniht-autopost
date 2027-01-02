"""The internet measured from outside: which watched countries dropped off it, and for how long. And attacks as researchers list them.
To switch on `ioda`: ask the Internet Intelligence Lab at Georgia Tech whether this use is allowed, then set enabled = true in source_registry.toml. `eurepoc` may not be used: non-commercial only."""
import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from ..signal import Geo
from .base import Collector, NoReading


class CyberOutages(Collector):
    name, version, family = "cyber_outages", "1.0", "cyber"
    kinds = {"ioda_outage": "ioda", "eurepoc": "incidents"}

    def ioda(self, src):
        until = int(self.ctx.now.timestamp())
        since = until - 86400
        ask = lambda what, **more: self.ctx.fetch.get(src["url"] + what, {"from": since, "until": until, "limit": 2000} | more)
        r = ask("outages/events", entityType="country", format="codf")
        d = r.json()
        if d.get("error") or not isinstance(d.get("data"), list):
            raise NoReading("the answer holds no list")
        if not d["data"]:
            raise NoReading("no outage anywhere on earth, which is not believable")
        by = defaultdict(lambda: defaultdict(float))  # country -> way of measuring -> hours in the last day
        for x in d["data"]:
            hours = (min(until, x["start"] + x["duration"]) - max(since, x["start"])) / 3600
            if hours > 0:
                by[x["location"].split("/")[1]][x["datasource"]] += hours
        out = []
        for code, (name, lat, lon) in src["countries"].items():
            ways, proofs, nets = by.get(code, {}), [r.provenance], None
            if ways:
                a = ask("outages/summary", entityType="asn", relatedTo=f"country/{code}")
                proofs.append(a.provenance)
                nets = len(a.json()["data"])
            hours = min(24, sorted(ways.values())[-2] if len(ways) > 1 else max(ways.values(), default=0))  # what two ways of measuring agree on
            out.append(self.signal(src, "internet_outage", Geo(name, lat, lon), hours, proofs, complete=1 if len(ways) != 1 else .5, unit="hours in 24 h",
                                   flags=("single_provider_outage_possible",) if len(ways) == 1 else (), attributes={"measured_by": sorted(ways), "networks_hit": nets}))
        return out

    def incidents(self, src):
        """Incidents that began in the last 90 days, per pair of countries."""
        r = self.ctx.fetch.get(src["url"])
        n, newest = defaultdict(int), None
        for x in csv.DictReader(io.StringIO(r.text)):
            at = datetime.fromisoformat(x["start_date"]).replace(tzinfo=timezone.utc)
            newest = max(at, newest or at)
            if timedelta(0) <= self.ctx.now - at <= timedelta(days=90):
                n[x["initiator_country"] or "unknown", x["receiver_country"]] += 1
        if newest is None or self.ctx.now - newest > timedelta(days=120):
            raise NoReading("the list is empty or old")
        return [self.signal(src, "cyber_incident", Geo(b), k, [r.provenance], unit="in 90 days", attributes={"blamed_on": a}) for (a, b), k in sorted(n.items())]
