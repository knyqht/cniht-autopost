"""Heat seen by weather satellites (NASA FIRMS): how many hot spots a region had in the last 24 hours. A strike can show here, and so can a burning field or a gas flare."""
import csv
import io
from datetime import datetime, timedelta, timezone

from .base import Collector, NoReading


class ThermalHotspots(Collector):
    name, version, family = "thermal_hotspots", "1.0", "thermal"
    kinds = {"firms_thermal": "firms"}

    def firms(self, src):
        r = self.ctx.fetch.get(src["url"])
        rows = []
        for x in csv.DictReader(io.StringIO(r.text)):
            at = datetime.strptime(x["acq_date"] + x["acq_time"].zfill(4), "%Y-%m-%d%H%M").replace(tzinfo=timezone.utc)
            if x["confidence"] not in ("low", "l") and timedelta(0) <= self.ctx.now - at <= timedelta(hours=30):
                rows.append((float(x["latitude"]), float(x["longitude"]), float(x["frp"]), x["daynight"] == "N", at))
        if not rows:
            raise NoReading("no fresh hot spots in the file")
        out = []
        for name, (s, w, n, e) in self.ctx.geo.regions.items():
            here = [x for x in rows if s <= x[0] <= n and w <= x[1] <= e]
            places = {(round(x[0], 1), round(x[1], 1)) for x in here}  # one fire gives many points; a place is about 10 km wide
            # dated by the newest pass that saw something: the file comes hours after it, and a strike must meet what else happened then, not what happens when the file is read
            out.append(self.signal(src, "thermal_cluster", self.ctx.geo.region(name), len(places), [r.provenance], at=max((x[4] for x in here), default=None), unit="places in 24 h", flags=("fire_or_flare_possible",),
                                   attributes={"points": len(here), "at_night": sum(x[3] for x in here), "strongest_mw": round(max((x[2] for x in here), default=0), 1)}))
        return out
