"""Read public signals and append one timestamped record per run to data/signals/YYYY-MM.jsonl.

Rules: a source that fails or is silent gives status "no reading", never zero. Every reading keeps its own time and
source. Aircraft and ships are only ever stored as regional counts: no names, call signs or positions.
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "data" / "signals"
UA = {"User-Agent": "Mozilla/5.0 (compatible; signal-log/1.0)"}
TIMEOUT = 15
WEEK_POINTS = 140  # of 168 hours

# name: (south, west, north, east)
REGIONS = {
    "Caribbean and Florida": (15, -90, 31, -65),
    "Middle East": (12, 32, 40, 64),
    "Eastern Europe": (43, 14, 60, 42),
    "Taiwan and East Asia": (15, 110, 46, 146),
    "Washington DC": (38.3, -77.8, 39.5, -76.3),
}
ROLES = {
    "tanker": {"K35R", "K35T", "K35E", "B762", "A332", "KC10", "K46"},
    "surveillance": {"P8", "R135", "E3TF", "E3CF", "E7", "Q4", "RQ4", "E8", "U2", "E2", "P3"},
    "airlift": {"C17", "C5M", "C130", "C30J", "A400"},
    "command": {"E4", "E6", "B742"},
    "drone": {"Q4", "Q9", "MQ9", "RQ4", "Q1", "HRON"},  # most military drones do not broadcast, so 0 is not "none"
}
TOPICS = {"Cuba": "cuba (strike OR military)", "Iran": "iran (strike OR military)",
          "Taiwan": "taiwan (strike OR military)", "Ukraine": "ukraine (strike OR military)"}


def get(url, **params):
    r = requests.get(url, params=params or None, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def page_text(raw):
    raw = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", raw)
    return re.sub(r"(\s*\|\s*)+", " | ", html.unescape(re.sub(r"<[^>]+>", " | ", raw)))


def pizza():
    """Crowd levels near the Pentagon (pentagonpizzaalert.com, which allows automated readers)."""
    t = page_text(get("https://pentagonpizzaalert.com/").content.decode("utf8"))
    m = re.search(r"\|\s*(\d+)\s*\|\s*/\s*\|\s*(\d+)\s*\|\s*reporting", t)
    at = re.search(r"live\s*\|\s*·\s*\|\s*([A-Z]{3} [A-Z]{3} \d+ \d\d:\d\d ET)", t)
    seg = t[t.find("Eleven venues, by distance"):]
    seg = seg[:seg.find("no reading")]
    venues = {n.strip(): (None if v == "—" else int(v.rstrip("%")))
              for n, v in re.findall(r"\|\s*([^|]+?)\s*\|\s*[\d.]+ MI\s*\|\s*(—|\d+%)", seg)}
    if not venues or not m:
        raise ValueError("page layout changed")
    return {"reporting": int(m[1]), "of": int(m[2]), "reading_time": at[1] if at else None, "venues": venues}


def aircraft():
    ac = get("https://api.adsb.lol/v2/mil").json().get("ac") or []
    if not ac:
        raise ValueError("empty feed")
    out = {r: {k: 0 for k in ROLES} | {"all": 0} for r in REGIONS}
    for a in ac:
        la, lo = a.get("lat"), a.get("lon")
        if la is None or a.get("t") in (None, "TWR"):
            continue
        for r, (s, w, n, e) in REGIONS.items():
            if s <= la <= n and w <= lo <= e:
                out[r]["all"] += 1
                for k, types in ROLES.items():
                    out[r][k] += a["t"] in types
    return {"worldwide": len(ac), "regions": out}


def news():
    """Share of world news coverage for one topic. Each answer covers the past 7 days, so one topic per hourly run
    (GDELT is slow and limits requests) still records all of them without gaps."""
    name = list(TOPICS)[int(time.time() // 3600) % len(TOPICS)]
    r = requests.get("https://api.gdeltproject.org/api/v2/doc/doc", headers=UA, timeout=25,
                     params={"query": TOPICS[name], "mode": "timelinevol", "format": "json", "timespan": "7d"})
    r.raise_for_status()
    if not r.text.lstrip().startswith("{"):
        raise ValueError(r.text.strip()[:120])
    d = r.json()["timeline"][0]["data"]
    end = d[-1]["date"]
    since = f"{datetime.strptime(end, '%Y%m%dT%H%M%SZ') - timedelta(hours=6):%Y%m%dT%H%M%SZ}"
    new = [x["value"] for x in d if x["date"] > since]
    if len(new) < 4:
        raise ValueError("too few recent points")
    # the source sometimes has holes: an average over a patchy week would mislead, so it is left empty
    week = round(sum(x["value"] for x in d) / len(d), 4) if len(d) >= WEEK_POINTS else None
    return {"topic": name, "last_6h": round(sum(new) / len(new), 4), "week_mean": week, "points": len(d), "until": end}


def ships():
    """Moving ships in the northern Baltic and Gulf of Finland (Fintraffic open AIS feed, CC BY 4.0)."""
    h = UA | {"Digitraffic-User": "signal-log", "Accept-Encoding": "gzip"}
    base = "https://meri.digitraffic.fi/api/ais/v1/"
    with ThreadPoolExecutor(2) as ex:
        a, b = ex.map(lambda p: requests.get(base + p, headers=h, timeout=TIMEOUT), ("locations", "vessels"))
    a.raise_for_status(), b.raise_for_status()
    kind = {v["mmsi"]: v.get("shipType") or 0 for v in b.json()}
    out = {"seen": 0, "moving": 0, "tankers_moving": 0, "tankers_stopped": 0}
    for f in a.json()["features"]:
        p = f["properties"]
        if time.time() * 1000 - p["timestampExternal"] > 3.6e6:
            continue
        moving, tanker = 1 < p["sog"] < 60, 80 <= kind.get(p["mmsi"], 0) <= 89
        out["seen"] += 1
        out["moving"] += moving
        out["tankers_moving"] += tanker and moving
        out["tankers_stopped"] += tanker and not moving
    if not out["seen"]:
        raise ValueError("no fresh positions")
    return out


def quakes():
    f = get("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson").json()["features"]
    return {"count": len(f), "explosions": [x["properties"]["place"] for x in f
                                            if "explosion" in (x["properties"].get("type") or "")]}


def advisories():
    """Countries on US State Department level 4 (do not travel)."""
    x = get("https://travel.state.gov/_res/rss/TAsTWs.xml").content.decode("utf8", "ignore")
    items = re.findall(r"<title>([^<]+?)\s*-\s*Level (\d)", x)
    if not items:
        raise ValueError("feed layout changed")
    return {"level4": sorted({html.unescape(n).strip() for n, l in items if l == "4"}), "countries": len(items)}


def official():
    x = get("https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx", ContentType=1, Site=945, max=10).content
    x = x.decode("utf8", "ignore")
    it = re.findall(r"<item>[\s\S]*?<title>\s*([\s\S]*?)\s*</title>[\s\S]*?<link>\s*([\s\S]*?)\s*</link>", x)
    if not it:
        raise ValueError("feed layout changed")
    return {"latest": [{"title": html.unescape(a), "url": b} for a, b in it[:5]]}


SOURCES = {
    "pizza": (pizza, "Pentagon Pizza Alert / Google Popular Times"),
    "aircraft": (aircraft, "adsb.lol (ODbL)"),
    "ships": (ships, "Fintraffic / digitraffic.fi (CC BY 4.0)"),
    "news": (news, "GDELT Project"),
    "quakes": (quakes, "US Geological Survey"),
    "advisories": (advisories, "US State Department"),
    "official": (official, "US Department of War"),
}


def run():
    def one(item):
        name, (fn, src) = item
        t = time.time()
        for attempt in range(1 if name == "news" else 2):  # news is slow and is asked again next hour anyway
            if attempt:
                time.sleep(2)
            try:
                d = fn()
                return name, {"status": "ok", "source": src, "secs": round(time.time() - t, 1), "data": d}
            except Exception as e:
                err = f"{type(e).__name__}: {e}"[:160]
        return name, {"status": "no reading", "source": src, "error": err}
    with ThreadPoolExecutor(len(SOURCES)) as ex:
        sig = dict(ex.map(one, SOURCES.items()))
    return {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "signals": sig}


def save(rec):
    STORE.mkdir(parents=True, exist_ok=True)
    with open(STORE / f"{rec['at'][:7]}.jsonl", "a", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    r = run()
    if "--dry" not in sys.argv:
        save(r)
    print(json.dumps(r, indent=1, ensure_ascii=False))
