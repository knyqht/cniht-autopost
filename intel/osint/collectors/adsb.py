"""Military aircraft per region, and how many countries' forces are in one region at once; tankers that circle, watchers that hold a station, emergency codes.
Only counts leave this file. Single aircraft are remembered in .osint_state/ alone, for 12 hours, so circling and holding are only read on a computer that keeps that folder."""
import tomllib
from collections import Counter

from ... import blocked
from ...collect import ROLES
from ..config import HERE, km
from .base import Collector, NoReading

STALE = 300  # seconds since the last position
MIN = 60_000  # a minute in milliseconds
REMEMBER, BREAK = 720 * MIN, 75 * MIN  # how long an aircraft is remembered; a longer silence than this ends its track
# role -> (types, farthest from the middle of its track in km, minutes it must stay, name of the signal)
STAYS = {"tanker": (ROLES["tanker"], 50, 90, "tanker_orbit"), "watcher": ({"P8", "Q4", "RQ4", "U2", "E8", "R135"}, 100, 180, "isr_loiter")}
EMERGENCY = {"7500": "hijack", "7600": "radio failure", "7700": "emergency"}
NATIONS = tomllib.loads((HERE / "national_blocks.toml").read_text("utf8"))["national_blocks"]


class AdsbMilitary(Collector):
    name, version, family = "adsb_military", "1.0", "air"
    kinds = {"adsblol": "adsblol", "opensky": "opensky"}

    def areas(self):
        return [(k, v) for k, v in self.ctx.geo.regions.items() if k not in blocked.REGIONS]

    def operator(self, code, only_military):
        """The country whose military address block holds this code, or None. In a feed that holds only military aircraft the country's whole block will do."""
        blocks = self.ctx.registry.collectors[self.name].get("military_blocks")
        if not blocks:
            raise NoReading("military_blocks is missing from source_registry.toml")
        try:
            n = int(code, 16)  # a code with ~ in front is no real address, so it names no country
        except (ValueError, TypeError):
            return None
        return next((c for table in (blocks, NATIONS if only_military else {}) for c, ranges in table.items() for a, b in ranges if int(a, 16) <= n <= int(b, 16)), None)

    def adsblol(self, src):
        r = self.ctx.fetch.get(src["url"])
        rows = [(self.operator(a.get("hex"), True), a.get("t"), a["lat"], a["lon"]) for a in r.json().get("ac") or []
                if a.get("lat") is not None and a.get("t") != "TWR" and a.get("seen_pos", STALE + 1) <= STALE]  # the feed holds military aircraft only
        out = self.count(src, rows, [r.provenance], True)
        fresh = [a for a in r.json()["ac"] if a.get("lat") is not None and a.get("t") != "TWR" and a.get("seen_pos", STALE + 1) <= STALE]
        return out + self.emergencies(src, fresh, [r.provenance]) + self.stays(src, [(a["hex"], a.get("t"), a["lat"], a["lon"]) for a in fresh if a.get("alt_baro") != "ground"], [r.provenance])

    def emergencies(self, src, fresh, proofs):
        """Aircraft sending an emergency code, per region, with the code and the kind of aircraft, never which one. One alone is usually a technical fault."""
        out = []
        for name, (s, w, n, e) in self.areas():
            here = [a for a in fresh if s <= a["lat"] <= n and w <= a["lon"] <= e]
            if not here:
                continue  # nobody heard: nothing can be said
            odd = [a for a in here if str(a.get("squawk")) in EMERGENCY]
            kinds = Counter(next((k for k, types in ROLES.items() if a.get("t") in types), "other") for a in odd)
            out.append(self.signal(src, "squawk_event", self.ctx.geo.region(name), len(odd), proofs, unit="aircraft",
                                   attributes={"codes": dict(Counter(EMERGENCY[str(a["squawk"])] for a in odd)), "roles": dict(kinds)}))
        return out

    def stays(self, src, rows, proofs):
        """Tankers that circle and watchers that hold a station. rows: (address, type, lat, lon) in the air now."""
        name, now = f"tracks-{src['id']}", int(self.ctx.now.timestamp() * 1000)
        old, known, held = self.ctx.state.read(name), {}, {}
        for code, t, la, lo in rows:
            role = next((k for k, v in STAYS.items() if t in v[0]), None)
            if not role:
                continue
            was = old.get("tracks", {}).get(code, {})
            pts = [p for p in was.get("pts", []) if now - p[0] <= REMEMBER]
            pts = pts if pts and now - pts[-1][0] <= BREAK else []
            if not pts or now > pts[-1][0]:
                pts = [*pts, [now, la, lo]]
            _, reach, least, _ = STAYS[role]
            stay = None
            for i in range(len(pts) - 2):  # the longest stretch up to now inside one circle; two sightings could be a flight out and back
                part = pts[i:]
                mid = sum(p[1] for p in part) / len(part), sum(p[2] for p in part) / len(part)
                if all(km(*mid, *p[1:]) <= reach for p in part):
                    stay = (now - part[0][0]) // MIN
                    break
            known[code] = {"role": role, "pts": pts, "held": stay is not None and stay >= least}
            if known[code]["held"]:
                held[code] = role, la, lo, stay
        self.ctx.state.write(name, {"at": now, "tracks": known})
        if not old or now - old["at"] > BREAK:
            return []  # without a recent earlier look nothing can be said about staying
        out, before = [], {c: k for c, k in old["tracks"].items() if k["held"]}
        for region, (s, w, n, e) in self.areas():
            inside = lambda la, lo: s <= la <= n and w <= lo <= e
            for role, (types, _, _, kind) in STAYS.items():
                if not any(t in types and inside(la, lo) for _, t, la, lo in rows) and not any(k["role"] == role and inside(*k["pts"][-1][1:]) for k in before.values()):
                    continue
                here = {c: x for c, x in held.items() if x[0] == role and inside(x[1], x[2])}
                gone = [c for c, k in before.items() if k["role"] == role and c not in held and inside(*k["pts"][-1][1:])]
                out.append(self.signal(src, kind, self.ctx.geo.region(region), len(here), proofs, complete=.9, unit="aircraft",
                                       attributes={"longest_minutes": max((x[3] for x in here.values()), default=0), "began": len(set(here) - set(before)), "ended": len(gone)}))
        return out

    def opensky(self, src):
        reg, proofs, seen = self.ctx.registry, [], {}
        token = self.ctx.fetch.ask("POST", src["token_url"], data={"grant_type": "client_credentials", "client_id": reg.secret("OPENSKY_CLIENT_ID"),
                                                                   "client_secret": reg.secret("OPENSKY_CLIENT_SECRET")}).json()["access_token"]
        r = self.ctx.fetch.get(src["url"], headers={"Authorization": f"Bearer {token}"})
        proofs.append(r.provenance)
        d = r.json()
        for s in d.get("states") or []:  # 0 address, 3 time of position, 5 longitude, 6 latitude
            who = self.operator(s[0], False)
            if who and s[6] is not None and s[3] and d["time"] - s[3] <= STALE:
                seen[s[0]] = (who, None, s[6], s[5])
        if not d.get("states"):
            raise NoReading("empty feed")
        return self.count(src, list(seen.values()), proofs, False)

    def count(self, src, rows, proofs, typed):
        if not rows:
            raise NoReading("empty feed")
        out = []
        for name, (s, w, n, e) in self.areas():
            here = [(who, t) for who, t, la, lo in rows if s <= la <= n and w <= lo <= e]
            by, geo = Counter(who for who, _ in here if who), self.ctx.geo.region(name)
            # nothing heard can also mean nobody is listening there
            sure = dict(flags=() if here else ("zero_may_be_no_coverage",), complete=1.0 if here else .4)
            roles = {k: sum(t in types for _, t in here) for k, types in ROLES.items()} if typed else {}
            more = {"operator_unknown": len(here) - sum(by.values()), "roles": {k: v for k, v in roles.items() if v}}
            out.append(self.signal(src, "military_aircraft", geo, len(here), proofs, unit="aircraft", attributes=more, **sure))
            if typed:
                out.append(self.signal(src, "tanker_aircraft", geo, roles["tanker"], proofs, unit="aircraft", **sure))
            # an address outside the listed blocks can belong to one more country, so the number is then a minimum
            short = {"flags": ("at_least",)} if len(here) > sum(by.values()) else {}
            out.append(self.signal(src, "operator_convergence", geo, len(by), proofs, unit="countries", attributes={"operators": dict(by.most_common())}, **sure | short))
        return out
