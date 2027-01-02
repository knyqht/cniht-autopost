"""Share of aircraft that reported a poor navigation fix, per region and day (gpsjam.org). It rests on the same aircraft messages as `adsb.py`, so it belongs to the family `air`.
To switch on: gpsjam.org names no licence. Ask its maker (address on gpsjam.org/about), then set enabled = true in source_registry.toml."""
import csv
import io
import json
from datetime import timedelta, timezone, datetime

from ..config import HERE
from ..net import FetchError
from .base import Collector, NoReading

LEAST = 50  # aircraft in a region; fewer say nothing about a share


def coarse(cell):
    """The number of the larger cell (H3 resolution 3, about 100 km wide) that holds this one, from the bits of its name."""
    n = int(cell, 16)
    out = n >> 45 & 127
    for r in (1, 2, 3):
        out = out * 7 + (n >> 3 * (15 - r) & 7)
    return out


class NavigationInterference(Collector):
    name, version, family = "navigation_interference", "1.0", "air"
    kinds = {"gpsjam": "gpsjam"}

    def gpsjam(self, src):
        table = {k: set(v) for k, v in json.loads((HERE / "h3_regions.json").read_text("utf8"))["regions"].items()}
        for back in (1, 2):
            day = self.ctx.now - timedelta(days=back)
            try:
                r = self.ctx.fetch.get(f"{src['url']}{day:%Y-%m-%d}-h3_4.csv")
                break
            except FetchError:
                if back == 2:
                    raise
        rows = [(coarse(x["hex"]), int(x["count_good_aircraft"]), int(x["count_bad_aircraft"])) for x in csv.DictReader(io.StringIO(r.text))]
        if not rows:
            raise NoReading("empty file")
        out, at = [], datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc)
        for name in self.ctx.geo.regions:
            here = [x for x in rows if x[0] in table.get(name, ())]
            total = sum(g + b for _, g, b in here)
            if total < LEAST:
                continue
            bad = sum(max(0, b - 1) for _, _, b in here)  # one is taken off per cell, as the site itself does, against chance
            out.append(self.signal(src, "gps_jamming", self.ctx.geo.region(name), 100 * bad / total, [r.provenance], at=at, unit="% of aircraft",
                                   attributes={"cells_over_10_percent": sum(b > 1 and (b - 1) / (g + b) > .1 for _, g, b in here), "cells": len(here)}))
        if not out:
            raise NoReading("too few aircraft in every region")
        return out
