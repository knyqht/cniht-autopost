"""New clear satellite passes over priority places and how much changed between the last two. A change says "look here", not what happened."""
import json
from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np

from ..config import Place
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


def backscatter_change(a, b, decibels=3):
    """Share of the area whose echo became at least twice as strong or weak, after both pictures are brought to the same level."""
    d = 20 * (np.log10(np.maximum(np.asarray(a, float), 1)) - np.log10(np.maximum(np.asarray(b, float), 1)))  # the numbers are amplitudes, so 20 and not 10
    return float((np.abs(d - np.median(d)) >= decibels).mean())


def tasking_request(signals, threshold=4.0):
    """What a person could order from SkyFi or Planet, or None. Nothing is ever ordered here: a picture costs money."""
    strong = [s for s in signals if s.is_evidence and not s.is_fixture and s.z_score is not None and abs(s.z_score) >= threshold and s.geo.lat is not None]
    if len({s.family for s in strong}) < 2:
        return None
    top = max(strong, key=lambda s: abs(s.z_score) * s.confidence)
    return {"status": "needs_a_person", "place": top.geo.region, "lat": top.geo.lat, "lon": top.geo.lon, "because": sorted({f"{s.family}: {s.signal_type}" for s in strong})}


class SatelliteImagery(Collector):
    name, version, family = "satellite_imagery", "1.0", "imagery"
    kinds = {"stac": "stac", "stac_sar": "radar", "stac_rail": "rail"}

    def stac(self, src, places=None):
        out, failed = [], 0
        places = places or [p for p in self.ctx.geo.places.values() if p.imagery]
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

    def rail(self, src):
        """The same comparison of two clear pictures, over freight yards near a border. Trains come and go every day, so only a large change says anything."""
        return [replace(s, signal_type="rail_movement") for s in self.stac(src, [Place(**y, weight=1.0) for y in src["yards"]]) if s.signal_type == "change_share"]

    def radar(self, src):
        """How much of a place reflects radar differently than 12 days or so before. Radar sees at night and through clouds. Both pictures come from the same orbit, or angles alone would differ."""
        out, failed, places = [], 0, [p for p in self.ctx.geo.places.values() if p.imagery]
        for p in places:
            try:
                box = self.around(p)
                r = self.ctx.fetch.get(src["url"], {"bbox": ",".join(f"{x:.4f}" for x in box), "limit": 30,
                                                    "datetime": f"{self.ctx.now - timedelta(days=45):%Y-%m-%dT00:00:00Z}/{self.ctx.now:%Y-%m-%dT%H:%M:%SZ}"})
                orbits = {}
                for f in sorted(r.json()["features"], key=lambda f: f["properties"]["datetime"], reverse=True):
                    days = orbits.setdefault(f["properties"]["sat:relative_orbit"], {})
                    days.setdefault(f["properties"]["datetime"][:10], f)
                pair = next(([*d.values()][:2] for d in orbits.values() if len(d) > 1), None)  # the orbit seen last comes first
                if not pair:
                    continue
                (new, a), (old, b) = (self.echoes(f, box) for f in pair)
                at = datetime.fromisoformat(pair[0]["properties"]["datetime"])
                out.append(self.signal(src, "sar_change", p.geo, backscatter_change(new, old), [r.provenance, a, b], .5, at=at, unit="of the area", flags=("speckle_or_wind_possible",),
                                       attributes={"scene": pair[0]["id"], "compared_with": pair[1]["id"]}))
            except Exception:
                failed += 1
        if not out:
            raise NoReading("no place could be read" if failed else "no two passes of one orbit")
        return out

    def echoes(self, scene, box):
        url = scene["assets"]["vv"]["href"].replace("s3://sentinel-s1-l1c/", "https://sentinel-s1-l1c.s3.amazonaws.com/")
        if self.ctx.dry:
            raw = self.ctx.fetch.fixture(url)
            return np.array(json.loads(raw), float), self.ctx.fetch.record(url, raw)
        import rasterio
        from rasterio.enums import Resampling
        from rasterio.vrt import WarpedVRT
        from rasterio.windows import from_bounds
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tiff", GDAL_HTTP_TIMEOUT="40"), rasterio.open(url) as f:
            points, crs = f.gcps
            with WarpedVRT(f, src_crs=crs, crs="EPSG:4326", resampling=Resampling.average) as v:
                x = v.read(1, window=from_bounds(*box, v.transform), out_shape=(SIDE, SIDE), resampling=Resampling.average)
        if (x == 0).mean() > .01:
            raise NoReading("part of the picture is missing")
        return x, self.ctx.fetch.record(url, x.tobytes())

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
