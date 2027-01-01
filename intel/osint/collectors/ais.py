"""Ships in watched waters: silent gaps, loitering and port calls. Single ships are only remembered in .osint_state/, for 72 hours."""
from collections import Counter
from datetime import datetime

from ..config import km
from ..signal import Geo
from .base import Collector, NoReading

H = 3_600_000  # an hour in the feed's milliseconds
GAP, FORGET, NEAR_KM, LOITER = 6 * H, 72 * H, 5, 8 * H
AT_REST = {1, 5, 6}  # at anchor, moored, aground


def heard_around(p, heard, reach=25):
    """True when ships are heard now on all four sides of this point, within `reach` km. Otherwise it lies at the edge of reception."""
    return len({(q[0] > p[0], q[1] > p[1]) for q in heard if km(*p, *q) <= reach}) == 4


class AisVessels(Collector):
    name, version, family = "ais_vessels", "1.0", "sea"
    kinds = {"digitraffic": "digitraffic", "digitraffic_ports": "ports"}
    HEAD = {"Digitraffic-User": "signal-log", "Accept-Encoding": "gzip"}

    def digitraffic(self, src):
        a, b = (self.ctx.fetch.get(src["url"] + p, headers=self.HEAD) for p in ("locations", "vessels"))
        kind = {v["mmsi"]: v.get("shipType") or 0 for v in b.json()}
        rows = []
        for f in a.json()["features"]:
            p, (lon, lat) = f["properties"], f["geometry"]["coordinates"][:2]
            if p["sog"] < 102.3:  # 102.3 means unknown
                rows.append((str(p["mmsi"]), p["timestampExternal"], lat, lon, p["sog"], p.get("navStat"), 80 <= kind.get(p["mmsi"], 0) <= 89))
        return self.judge(src, rows, [a.provenance, b.provenance])

    def judge(self, src, rows, proofs):
        """rows: (ship, time in ms, lat, lon, speed in knots, status, is a tanker). Works for any feed brought into this shape."""
        now = int(self.ctx.now.timestamp() * 1000)
        fresh = sum(now - r[1] <= H for r in rows)
        if not fresh:
            raise NoReading("no fresh positions")
        name = f"ais-{src['id']}"
        old, known, out = self.ctx.state.recall(name), self.ctx.state.read(name), []
        before, remembers = old.get("fresh"), bool(known)  # on GitHub single ships are not remembered, so loitering is not read there
        since = (now - old["at"]) / H if old else None
        for ship, t, lat, lon, sog, nav, tanker in rows:
            k = known.get(ship)
            if k and k["t"] >= t:
                continue
            # `a` is where the ship began to stay near one spot, unless it lies at anchor or in port
            stay = k and k.get("a") and nav not in AT_REST and km(lat, lon, *k["a"][1:]) <= NEAR_KM
            known[ship] = {"t": t, "p": [lat, lon], "v": sog, "k": tanker, "a": k["a"] if stay else None if nav in AT_REST else [t, lat, lon]}
        known = {s: k for s, k in known.items() if now - k["t"] <= FORGET}
        self.ctx.state.write(name, known)
        self.ctx.state.note(name, {"at": now, "fresh": fresh})
        heard = [k["p"] for k in known.values() if now - k["t"] <= H]
        for region in src["regions"]:
            geo, (s, w, n, e) = self.ctx.geo.region(region), self.ctx.geo.regions[region]
            here = [k for k in known.values() if s <= k["p"][0] <= n and w <= k["p"][1] <= e]
            live = [k for k in here if now - k["t"] <= H]
            out.append(self.signal(src, "vessels_moving", geo, sum(k["v"] > 1 for k in live), proofs, unit="ships", attributes={"tankers": sum(k["k"] and k["v"] > 1 for k in live)}))
            if since is None or since > 12:
                continue  # without a recent earlier look nothing can be said about silence or staying
            lost = [k for k in here if GAP <= now - k["t"] <= 48 * H and k["v"] > 3]
            dark = [k for k in lost if heard_around(k["p"], heard)]  # the others have most likely sailed out of range
            stay = [k for k in live if k.get("a") and k["t"] - k["a"][0] >= LOITER]
            if before and fresh < before * .6:  # the receivers went quiet, not the ships
                out.append(self.signal(src, "feed_coverage", geo, fresh / before, proofs, complete=.5, unit="of last run", flags=("coverage_drop",)))
            else:
                out.append(self.signal(src, "dark_gaps", geo, len(dark), proofs, complete=.6, unit="ships", flags=("gap_is_not_proof_of_switching_off",),
                                       attributes={"tankers": sum(k["k"] for k in dark), "lost_at_edge_of_reception": len(lost) - len(dark)}))
            if remembers:
                out.append(self.signal(src, "loitering", geo, len(stay), proofs, complete=.7, unit="ships", attributes={"tankers": sum(k["k"] for k in stay)}))
        return out

    def ports(self, src):
        r = self.ctx.fetch.get(src["url"], headers=self.HEAD)
        calls = r.json()["portCalls"]
        if not calls:
            raise NoReading("empty list")
        ago = lambda c: (self.ctx.now - datetime.fromisoformat(c["portCallTimestamp"])).total_seconds() / 3600
        n = Counter(c["portToVisit"] for c in calls if 0 <= ago(c) <= 24)
        return [self.signal(src, "port_calls", Geo(p["name"], p["lat"], p["lon"]), n[p["code"]], [r.provenance], unit="calls in 24 h") for p in src["ports"]]
