"""How busy public places near a priority location are, as one average. Google is never read directly: its terms forbid it."""
from statistics import mean
from zoneinfo import ZoneInfo

from ...collect import pizza_page
from ..config import km
from .base import Collector, NoReading

LEAST = 3  # one or two places say nothing about an area


class ProximityActivity(Collector):
    name, version, family = "proximity_activity", "1.0", "proximity"
    kinds = {"pizza_tracker": "tracker", "besttime": "besttime", "json_number": "number"}

    def hour(self, src):
        """Crowds late at night mean more, so the local hour goes with the reading."""
        h = self.ctx.now.astimezone(ZoneInfo(src["timezone"])).hour
        return {"local_hour": h, "late_night": h >= 22 or h < 5}

    def tracker(self, src):
        r, place = self.ctx.fetch.get(src["url"]), self.ctx.geo.places[src["place"]]
        d = pizza_page(r.text)
        v = [x for x in d["venues"].values() if x]  # the tracker writes 0 when it has no data
        if len(v) < LEAST:
            raise NoReading(f"only {len(v)} of {len(d['venues'])} places report")
        return [self.signal(src, "venue_busyness", place.geo, mean(v), [r.provenance], complete=len(v) / len(d["venues"]), unit="% full",
                            attributes={"reporting": len(v), "of": len(d["venues"])} | self.hour(src))]

    def besttime(self, src):
        place = self.ctx.geo.places[src["place"]]
        near = [v for v in src["venues"] if km(v["lat"], v["lon"], place.lat, place.lon) <= src["radius_km"]]
        live, usual, proofs = [], [], []
        for v in near:
            r = self.ctx.fetch.ask("POST", src["url"], {"api_key_private": self.ctx.registry.secret("BESTTIME_KEY"), "venue_id": v["id"]})
            a = r.json().get("analysis") or {}
            proofs.append(r.provenance)
            if a.get("venue_live_busyness_available") and a.get("venue_forecasted_busyness_available"):
                live.append(a["venue_live_busyness"])
                usual.append(a["venue_forecasted_busyness"])
        if len(live) < LEAST:
            raise NoReading(f"only {len(live)} of {len(near)} places report")
        now, normal = mean(live), mean(usual)
        # the source gives its own normal for this hour, but no spread, so there is no z-score yet
        return [self.signal(src, "venue_busyness", place.geo, now, proofs, complete=len(live) / len(near), unit="% of peak", baseline_value=normal,
                            direction="flat" if abs(now - normal) < 10 else "up" if now > normal else "down",
                            attributes={"reporting": len(live), "of": len(near)} | self.hour(src))]

    def number(self, src):
        """One number from any JSON address, such as how full a car park is: `path` in the registry says where it stands."""
        r = self.ctx.fetch.get(src["url"])
        x = r.json()
        for step in src["path"].split("."):
            x = x[int(step)] if isinstance(x, list) else x[step]
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise NoReading("not a number")
        return [self.signal(src, src["signal_type"], self.ctx.geo.places[src["place"]].geo, x, [r.provenance], unit=src.get("unit", ""), attributes=self.hour(src))]
