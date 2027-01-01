"""New clear satellite passes over priority places and how much changed between the last two. A change says "look here", not what happened."""
import json
from datetime import datetime, timedelta

import numpy as np

from .base import Collector, NoReading

CLEAR, SIDE, CHANGED = 20, 128, 4  # % cloud in the whole scene, pixels per side, robust deviations


def change_share(a, b):
    """Share of pixels that changed, after both pictures are brought to the same brightness and contrast."""
    def flat(x):
        x = np.asarray(x, float)
        x = x.mean(axis=0) if x.ndim == 3 else x
        m = np.median(x)
        return (x - m) / max(1.4826 * np.median(np.abs(x - m)), 1.0)
    d = flat(a) - flat(b)
    d -= np.median(d)
    return float((np.abs(d) > max(CHANGED * 1.4826 * np.median(np.abs(d)), 1.0)).mean())


def tasking_request(signals, threshold=4.0):
    """What a person could order from SkyFi or Planet, or None. Nothing is ever ordered here: a picture costs money."""
    strong = [s for s in signals if s.is_evidence and not s.is_fixture and s.z_score is not None and abs(s.z_score) >= threshold and s.geo.lat is not None]
    if len({s.family for s in strong}) < 2:
        return None
    top = max(strong, key=lambda s: abs(s.z_score) * s.confidence)
    return {"status": "needs_a_person", "place": top.geo.region, "lat": top.geo.lat, "lon": top.geo.lon, "because": sorted({f"{s.family}: {s.signal_type}" for s in strong})}


class SatelliteImagery(Collector):
    name, version, family = "satellite_imagery", "1.0", "imagery"
    kinds = {"stac": "stac"}

    def stac(self, src):
        out, failed = [], 0
        places = [p for p in self.ctx.geo.places.values() if p.imagery]
        for p in places:
            try:
                out += self.place(src, p)
            except NoReading:
                continue  # clouds: nothing to say about this place
            except Exception:
                failed += 1
        if failed == len(places):
            raise NoReading("no place could be read")
        return out

    def place(self, src, p):
        box = self.around(p)
        r = self.ctx.fetch.get(src["url"], {"collections": src["collection"], "bbox": ",".join(f"{x:.4f}" for x in box), "limit": 40,
                                            "datetime": f"{self.ctx.now - timedelta(days=45):%Y-%m-%dT00:00:00Z}/{self.ctx.now:%Y-%m-%dT%H:%M:%SZ}"})
        seen = {}
        for f in r.json()["features"]:  # neighbouring tiles of one pass count once
            q = f["properties"]
            if q.get("eo:cloud_cover") is not None:
                seen.setdefault(q["datetime"][:10], (q["datetime"], q["eo:cloud_cover"], f))
        clear = [x for _, x in sorted(seen.items(), reverse=True) if x[1] <= CLEAR]
        if not clear:
            raise NoReading("no clear pass")
        when, info = datetime.fromisoformat(clear[0][0]), {"cloud_percent": round(clear[0][1], 1), "scene": clear[0][2]["id"]}
        out = [self.signal(src, "clear_scene_age", p.geo, (self.ctx.now - when).total_seconds() / 86400, [r.provenance], at=when, unit="days", attributes=info)]
        if src.get("pixels") and len(clear) >= 2:
            (new, a), (old, b) = (self.pixels(x[2], box) for x in clear[:2])
            out.append(self.signal(src, "change_share", p.geo, change_share(new, old), [r.provenance, a, b], .5, at=when, unit="of the area",
                                   flags=("season_shadow_or_haze_possible",), attributes=info | {"compared_with": clear[1][2]["id"]}))
        return out

    @staticmethod
    def around(p):
        from math import cos, radians
        dx, dy = p.radius_km / (111.32 * cos(radians(p.lat))), p.radius_km / 110.57
        return p.lon - dx, p.lat - dy, p.lon + dx, p.lat + dy

    def pixels(self, scene, box):
        url = scene["assets"]["visual"]["href"]
        if self.ctx.dry:
            raw = self.ctx.fetch.fixture(url)
            x = np.array(json.loads(raw), float)
        else:
            from ...satellite import _read  # needs rasterio, so only loaded when used
            x = _read(url, box, (SIDE, SIDE))
            raw = x.tobytes()
            if (x.max(axis=0) == 0).mean() > .01:
                raise NoReading("part of the picture is missing")
        return x, self.ctx.fetch.record(url, raw)
