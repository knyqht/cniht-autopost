"""Ships in watched waters: silent gaps, loitering, two ships lying side by side, and port calls. Single ships are only remembered in .osint_state/, for 72 hours."""
from collections import Counter
from datetime import datetime, timedelta

from ..config import km
from ..signal import Geo
from .base import Collector, NoReading

H = 3_600_000  # an hour in the feed's milliseconds
GAP, FORGET, NEAR_KM, LOITER = 6 * H, 72 * H, 5, 8 * H
AT_REST = {1, 5, 6}  # at anchor, moored, aground
BESIDE_KM, SLOW = .5, 2  # two ships this close and this slow may be passing cargo from one to the other


def heard_around(p, heard, reach=25):
    """True when ships are heard now on all four sides of this point, within `reach` km. Otherwise it lies at the edge of reception."""
    return len({(q[0] > p[0], q[1] > p[1]) for q in heard if km(*p, *q) <= reach}) == 4


def side_by_side(live):
    """Pairs of ships with at least one tanker, slow and close together, neither moored nor aground. live: {ship: what is known of it}"""
    grid, out = {}, set()
    for s, k in live.items():
        if k["v"] < SLOW and k.get("n") not in (5, 6):
            cell = int(k["p"][0] * 100), int(k["p"][1] * 50)
            for x in (-1, 0, 1):
                for y in (-1, 0, 1):
                    out |= {"|".join(sorted((s, o))) for o in grid.get((cell[0] + x, cell[1] + y), []) if (k["k"] or live[o]["k"]) and km(*k["p"], *live[o]["p"]) <= BESIDE_KM}
            grid.setdefault(cell, []).append(s)
    return out


class AisVessels(Collector):
    name, version, family = "ais_vessels", "1.0", "sea"
    kinds = {"digitraffic": "digitraffic", "digitraffic_ports": "ports", "gfw_ais": "fishing_watch", "gfw_viirs": "night_lights"}
    listed, lists_read = set(), False
    HEAD = {"Digitraffic-User": "signal-log", "Accept-Encoding": "gzip"}

    def digitraffic(self, src):
        a, b = (self.ctx.fetch.get(src["url"] + p, headers=self.HEAD) for p in ("locations", "vessels"))
        kind = {v["mmsi"]: v.get("shipType") or 0 for v in b.json()}
        rows = []
        for f in a.json()["features"]:
            p, (lon, lat) = f["properties"], f["geometry"]["coordinates"][:2]
            if p["sog"] < 102.3:  # 102.3 means unknown
                rows.append((str(p["mmsi"]), p["timestampExternal"], lat, lon, p["sog"], p.get("navStat"), 80 <= kind.get(p["mmsi"], 0) <= 89))
        known = {n for k, v in self.ctx.state.read("sanctioned-ships").items() for n in v}  # written by records.py, private: ship numbers of the sanctions lists
        self.lists_read, self.listed = bool(known), {str(v["mmsi"]) for v in b.json() if str(v.get("imo")) in known or str(v["mmsi"]) in known}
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
            known[ship] = {"t": t, "p": [lat, lon], "v": sog, "k": tanker, "n": nav, "a": k["a"] if stay else None if nav in AT_REST else [t, lat, lon]}
        known = {s: k for s, k in known.items() if now - k["t"] <= FORGET}
        self.ctx.state.write(name, known)
        self.ctx.state.note(name, {"at": now, "fresh": fresh})
        pairs, was = side_by_side({s: k for s, k in known.items() if now - k["t"] <= H}), self.ctx.state.read(f"pairs-{src['id']}")
        pairs = {p: was[p] if p in was and since is not None and since <= 3 else now for p in pairs}  # since when they lie together
        self.ctx.state.write(f"pairs-{src['id']}", pairs)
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
                met = [p.split("|") for p, t in pairs.items() if now - t >= H and s <= known[p.split("|")[0]]["p"][0] <= n and w <= known[p.split("|")[0]]["p"][1] <= e]
                risk = sum(bool(self.listed & set(p)) for p in met)
                out.append(self.signal(src, "sts_event", geo, len(met), proofs, complete=.6, unit="pairs of ships", flags=("sanctions_risk",) if risk else (),
                                       attributes={"both_tankers": sum(known[a]["k"] and known[b]["k"] for a, b in met), "on_a_sanctions_list": risk if self.lists_read else "no list read"}))
        return out

    # Global Fishing Watch: written from its documents and never tried. Its terms allow non-commercial use only, which is what the owner states (2 January 2027).
    # It is on and waits for a key from globalfishingwatch.org/our-apis/tokens, as the secret GFW_TOKEN.
    def watch(self, src, data, body, **more):
        days = f"{self.ctx.now - timedelta(days=5):%Y-%m-%d},{self.ctx.now - timedelta(days=4):%Y-%m-%d}"  # its data comes about four days late
        r = self.ctx.fetch.ask("POST", src["url"] + "4wings/report", {"datasets[0]": data, "date-range": days, "spatial-resolution": "LOW", "temporal-resolution": "ENTIRE", "format": "JSON"} | more,
                               headers={"Authorization": f"Bearer {self.ctx.registry.secret('GFW_TOKEN')}"}, body=body)
        entries = r.json()["entries"]
        if not entries:
            raise NoReading("empty answer")
        return [x for e in entries for rows in e.values() for x in rows or []], r.provenance

    def areas(self, src):
        for a in src["areas"]:
            s, w, n, e = a["box"]
            yield Geo(a["name"], round((s + n) / 2, 2), round((w + e) / 2, 2)), {"geojson": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}}

    def fishing_watch(self, src):
        """Ships present, and ships that stopped sending on the open sea, per area. Its own analysis of gaps, so no single ship is remembered here."""
        at, out = self.ctx.now - timedelta(days=5), []
        for geo, body in self.areas(src):
            rows, proof = self.watch(src, src["presence"], body)
            out.append(self.signal(src, "vessels_moving", geo, sum(x.get("vesselIDs") or 1 for x in rows), [proof], at=at, unit="ships"))
            r = self.ctx.fetch.ask("POST", src["url"] + "events", {"limit": 1000, "offset": 0}, headers={"Authorization": f"Bearer {self.ctx.registry.secret('GFW_TOKEN')}"},
                                   body={"datasets": [src["gaps"]], "startDate": f"{at:%Y-%m-%d}", "endDate": f"{at + timedelta(days=1):%Y-%m-%d}", "geometry": body["geojson"]})
            out.append(self.signal(src, "dark_gaps", geo, len(r.json()["entries"]), [r.provenance], complete=.7, at=at, unit="ships", flags=("gap_is_not_proof_of_switching_off",)))
        return out

    def night_lights(self, src):
        """Ships seen from space, and the share of them that sent no position."""
        out = []
        for geo, body in self.areas(src):
            rows, proof = self.watch(src, src["detections"], body, **{"group-by": "MATCHED"})
            n = lambda yes: sum(x["detections"] for x in rows if bool(x.get("matched")) is yes)
            dark, sending = n(False), n(True)
            out.append(self.signal(src, "dark_vessel_density", geo, dark, [proof], complete=.6, at=self.ctx.now - timedelta(days=5), unit="ships", flags=("small_boats_need_not_send",),
                                   attributes={"share_that_sent": round(sending / (dark + sending), 2) if dark + sending else None}))
        return out

    def ports(self, src):
        r = self.ctx.fetch.get(src["url"], headers=self.HEAD)
        calls = r.json()["portCalls"]
        if not calls:
            raise NoReading("empty list")
        ago = lambda c: (self.ctx.now - datetime.fromisoformat(c["portCallTimestamp"])).total_seconds() / 3600
        n = Counter(c["portToVisit"] for c in calls if 0 <= ago(c) <= 24)
        return [self.signal(src, "port_calls", Geo(p["name"], p["lat"], p["lon"]), n[p["code"]], [r.provenance], unit="calls in 24 h") for p in src["ports"]]
