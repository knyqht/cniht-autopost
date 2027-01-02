"""The two settings files. source_registry.toml: what is read and how. priority_geo.toml: which places count most."""
from __future__ import annotations

import os
import re
import tomllib
from collections import Counter
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from ..collect import REGIONS
from .signal import Geo

HERE = Path(__file__).parent
GATE = "when terms_confirmed"  # as `enabled` of a source: it is on from the first run after the owner has quoted the terms in terms_note and set terms_confirmed = true


def km(a, b, c, d):
    """Distance between two points, in kilometres."""
    a, b, c, d = map(radians, (a, b, c, d))
    return 12742 * asin(sqrt(sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2))


class Registry:
    def __init__(self, path=HERE / "source_registry.toml", env=os.environ, dry=False):
        d = tomllib.loads(Path(path).read_text("utf8"))
        self.collectors, self.sources, self.env, self.dry = d["collectors"], d["sources"], env, dry
        self.baselines, self.gone = d["baselines"], d.get("gone", {})
        self.refused = d.get("refused", {})
        if wrong := self.faults():
            raise ValueError("source_registry.toml: " + "; ".join(wrong))
        for s in self.sources:
            if s["enabled"] == GATE:
                own = self.entry(s)
                s |= {"gate": GATE, "enabled": own["terms_confirmed"]} | ({"terms": "confirmed by the owner, see terms_note"} if own["terms_confirmed"] else {})

    def entry(self, s):
        """The entry whose terms hold for this source: its own, or the one named by `terms_of`."""
        return next((x for x in self.sources if x.get("id") == s.get("terms_of")), s)

    def faults(self):
        """Everything wrong with the sources at once, in words."""
        out = [f"{n} sources share the id {i}" for i, n in Counter(s.get("id") for s in self.sources).items() if n > 1]
        for s in self.sources:
            name = s.get("id", "a source without an id")
            if s.get("collector") not in self.collectors:
                out.append(f"{name}: unknown collector")
            if not 0 < s.get("reliability", 0) <= 1 or not s.get("terms"):
                out.append(f"{name}: reliability or terms missing")
            if (sure := s.get("terms_confirmed", False)) not in (True, False) or not isinstance(s.get("terms_note", ""), str):
                out.append(f"{name}: terms_confirmed is true or false, and terms_note is text")
            elif sure and not s.get("terms_note", "").strip():
                out.append(f"{name}: terms_confirmed is true, but terms_note does not quote the clause that was read")
            if s.get("enabled") == GATE:
                own = self.entry(s)
                if not isinstance(own.get("terms_confirmed"), bool):
                    out.append(f"{name}: it waits for terms_confirmed, which is not there")
                elif own["terms_confirmed"] and "NOT ALLOWED" in s.get("terms", ""):
                    out.append(f"{name}: confirmed, but its terms do not allow it")
                elif own["terms_confirmed"] and not s.get("attribution"):
                    out.append(f"{name}: on without the credit its terms ask for")
            elif s.get("enabled"):
                if re.search("NOT READ|NOT ALLOWED", s.get("terms", "")):
                    out.append(f"{name}: on, but its terms were not read or do not allow it")
                if not s.get("attribution"):
                    out.append(f"{name}: on, but without the credit its cards must show")
                if "example.org" in s.get("url", "") or any(re.match(r"venue-", str(v.get("id", ""))) for v in s.get("venues", [])):
                    out.append(f"{name}: on, but it still holds placeholders")
        return out

    def of(self, collector):
        return [s for s in self.sources if s["collector"] == collector]

    def state(self, s):
        """on, off, or which key is missing. A dry run tries every source, because it needs no key and reads no site."""
        if self.dry:
            return "on"
        if not s["enabled"]:
            return "off"
        lacking = [k for k in s.get("secrets", []) if not self.env.get(k)]
        return f"no key: {', '.join(lacking)}" if lacking else "on"

    def secret(self, name):
        return "dry-run" if self.dry else self.env.get(name, "")


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    lat: float
    lon: float
    weight: float
    radius_km: float
    region: str
    imagery: bool = False

    @property
    def geo(self):
        return Geo(self.name, self.lat, self.lon)


class PriorityGeo:
    def __init__(self, path=HERE / "priority_geo.toml"):
        d = tomllib.loads(Path(path).read_text("utf8"))
        self.places = {p["id"]: Place(**p) for p in d["places"]}
        self.default = d["default_weight"]
        self.regions = {**REGIONS, **{r["name"]: tuple(r["box"]) for r in d.get("regions", [])}}  # south, west, north, east
        self.region_weight = d["region_weights"]
        self.inside = {r["name"]: r["inside"] for r in d.get("regions", []) if "inside" in r}
        if unknown := {p.region for p in self.places.values()} | set(self.region_weight):
            if unknown := unknown - set(self.regions):
                raise ValueError(f"unknown region: {sorted(unknown)}")

    def region(self, name):
        s, w, n, e = self.regions[name]
        return Geo(name, round((s + n) / 2, 3), round((w + e) / 2, 3))

    def home(self, geo):
        """The wide region a place belongs to, so that signals about one area meet. Names that are no region, such as "US markets", stay by themselves."""
        name = next((p.region for p in self.places.values() if p.name == geo.region), geo.region)
        if name not in self.regions and geo.lat is not None:
            size = lambda b: (b[2] - b[0]) * (b[3] - b[1])
            hold = [(size(b), r) for r, b in self.regions.items() if b[0] <= geo.lat <= b[2] and b[1] <= geo.lon <= b[3]]
            name = min(hold)[1] if hold else name
        return self.inside.get(name, name)

    def weight(self, geo):
        """The highest weight of the region or of any place whose circle holds this point."""
        found = [self.region_weight.get(geo.region, self.default)]
        for p in self.places.values():
            if geo.region == p.name or geo.region not in self.regions and geo.lat is not None and km(geo.lat, geo.lon, p.lat, p.lon) <= p.radius_km:
                found.append(p.weight)
        return max(found)
