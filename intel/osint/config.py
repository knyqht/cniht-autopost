"""The two settings files. source_registry.toml: what is read and how. priority_geo.toml: which places count most."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

from ..collect import REGIONS
from .signal import Geo

HERE = Path(__file__).parent


def km(a, b, c, d):
    """Distance between two points, in kilometres."""
    a, b, c, d = map(radians, (a, b, c, d))
    return 12742 * asin(sqrt(sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2))


class Registry:
    def __init__(self, path=HERE / "source_registry.toml", env=os.environ, dry=False):
        d = tomllib.loads(Path(path).read_text("utf8"))
        self.collectors, self.sources, self.env, self.dry = d["collectors"], d["sources"], env, dry
        ids = [s["id"] for s in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("two sources share an id")
        for s in self.sources:
            if s["collector"] not in self.collectors:
                raise ValueError(f"{s['id']}: unknown collector")
            if not 0 < s["reliability"] <= 1 or not s.get("terms"):
                raise ValueError(f"{s['id']}: reliability or terms missing")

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
        if unknown := {p.region for p in self.places.values()} | set(self.region_weight):
            if unknown := unknown - set(self.regions):
                raise ValueError(f"unknown region: {sorted(unknown)}")

    def region(self, name):
        s, w, n, e = self.regions[name]
        return Geo(name, round((s + n) / 2, 3), round((w + e) / 2, 3))

    def weight(self, geo):
        """The highest weight of the region or of any place whose circle holds this point."""
        found = [self.region_weight.get(geo.region, self.default)]
        for p in self.places.values():
            if geo.region == p.name or geo.region not in self.regions and geo.lat is not None and km(geo.lat, geo.lon, p.lat, p.lon) <= p.radius_km:
                found.append(p.weight)
        return max(found)
