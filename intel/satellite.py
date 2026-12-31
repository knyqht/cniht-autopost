"""Sentinel-2 pictures (free Copernicus data, 10 m per pixel) for a place and date range.

python -m intel.satellite LAT LON KM FROM TO     lists passes with the share of cloud over that exact area
Credit line required on every use: "Contains modified Copernicus Sentinel data <year>".
"""
from __future__ import annotations

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from math import cos, radians

import numpy as np
import rasterio
import requests
from PIL import Image
from rasterio.enums import Resampling
from rasterio.warp import transform, transform_bounds
from rasterio.windows import from_bounds

API = "https://earth-search.aws.element84.com/v1/search"
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="90", GDAL_HTTP_MAX_RETRY="2",
           CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif")
CLOUDY = (3, 8, 9, 10)  # scene classes: cloud shadow, cloud (medium, high), thin cirrus


def box(lat, lon, km, ratio=1.0):
    """West, south, east, north around a point; km is the width and ratio is height / width."""
    dx, dy = km / 2 / (111.32 * cos(radians(lat))), km * ratio / 2 / 110.57
    return lon - dx, lat - dy, lon + dx, lat + dy


def _read(url, bbox, size=None, how=Resampling.cubic):
    with rasterio.Env(**ENV), rasterio.open(url) as f:
        w = from_bounds(*transform_bounds("EPSG:4326", f.crs, *bbox), f.transform)
        shape = None if size is None else (f.count, size[1], size[0])
        return f.read(window=w, out_shape=shape, resampling=how, boundless=True, fill_value=0)


def _look(x, bbox):
    try:
        c = _read(x["assets"]["scl"]["href"], bbox, how=Resampling.nearest)[0]
        empty = float((c <= 1).mean())  # 0 = no data, 1 = defective: both leave black holes
        cloud = float(np.isin(c, CLOUDY).sum() / max(1, (c > 1).sum()))
    except Exception as e:
        print("skipped", x["id"], type(e).__name__, file=sys.stderr)
        return None
    return {"id": x["id"], "at": x["properties"]["datetime"][:16], "cloud": round(cloud, 3), "empty": round(empty, 3),
            "url": x["assets"]["visual"]["href"]}


def passes(bbox, start, end, limit=20):
    r = requests.post(API, timeout=20, json={"collections": ["sentinel-2-l2a"], "bbox": bbox, "limit": limit,
                      "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z"})
    r.raise_for_status()

    with ThreadPoolExecutor(6) as ex:
        return sorted(filter(None, ex.map(lambda x: _look(x, bbox), r.json()["features"])), key=lambda p: p["at"])


def newest_clear(bbox, start, end, cloud=.05, tries=12):
    """Newest pass that is clear over the exact area. Reads four at a time, newest first, and stops at the first hit."""
    r = requests.post(API, timeout=20, json={"collections": ["sentinel-2-l2a"], "bbox": bbox, "limit": 60,
                      "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z", "query": {"eo:cloud_cover": {"lt": 60}},
                      "fields": {"include": ["id", "properties.datetime", "assets.scl.href", "assets.visual.href"]}})
    r.raise_for_status()
    todo = sorted(r.json()["features"], key=lambda x: x["properties"]["datetime"], reverse=True)[:tries]
    with ThreadPoolExecutor(4) as ex:
        for i in range(0, len(todo), 4):
            hit = clear([p for p in ex.map(lambda x: _look(x, bbox), todo[i:i + 4]) if p], cloud)
            if hit:
                return max(hit, key=lambda p: p["at"])
    return None


def clear(ps, cloud=.1):
    return [p for p in ps if p["cloud"] <= cloud and p["empty"] < .01]


def hole(im):
    """Share of pure black in a picture: real ground and water are never exactly zero, missing data always is."""
    return float((np.asarray(im).max(2) == 0).mean())


def picture(p, bbox, w, h):
    a = _read(p["url"], bbox, (w, h))
    return Image.fromarray(np.moveaxis(a[:3], 0, -1).astype("uint8"))


def spots(p, bbox, points):
    """Where points (latitude, longitude) stand in that picture, as shares of its width and height. The pass's id names its map grid, as in S2B_40RDR_..."""
    zone, band = re.match(r"[^_]+_(\d+)([A-Z])", p["id"]).groups()
    grid = f"EPSG:32{6 if band >= 'N' else 7}{int(zone):02d}"
    w, s, e, n = transform_bounds("EPSG:4326", grid, *bbox)
    return [((x - w) / (e - w), (n - y) / (n - s)) for x, y in zip(*transform("EPSG:4326", grid, *zip(*((lon, lat) for lat, lon in points))))]


if __name__ == "__main__":
    la, lo, km = map(float, sys.argv[1:4])
    for p in passes(box(la, lo, km), *sys.argv[4:6]):
        print(p["at"], p["id"], "cloud", p["cloud"], "empty", p["empty"])
