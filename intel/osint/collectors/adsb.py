"""Military aircraft per region, and how many countries' forces are in one region at once. Only counts leave this file."""
import tomllib
from collections import Counter

from ...collect import ROLES
from ..config import HERE
from .base import Collector, NoReading

STALE = 300  # seconds since the last position
NATIONS = tomllib.loads((HERE / "national_blocks.toml").read_text("utf8"))["national_blocks"]


class AdsbMilitary(Collector):
    name, version, family = "adsb_military", "1.0", "air"
    kinds = {"adsblol": "adsblol", "opensky": "opensky"}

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
        return self.count(src, rows, [r.provenance], True)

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
        for name, (s, w, n, e) in self.ctx.geo.regions.items():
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
