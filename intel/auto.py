"""Pieces the robot makes by itself, by format. Each maker fills a folder and returns a key for the state file, or raises Skip. Most are in unit.py."""
import json
import time
from datetime import datetime, timedelta

import requests

from . import collect, unit
from .unit import Skip, day

PLACES = json.loads((collect.ROOT / "data" / "places.json").read_text("utf8"))


def satellite(folder, now, state, handle):
    """Reel: the newest clear picture of the next place in line, the names of what it shows, and dated facts from named sources. It informs and never asks."""
    from . import pieces as P, satellite as S
    seen = state["posted"]
    if unit.used(state, "satellite-", .8, now):
        raise Skip("one a day is enough")
    order = sorted(PLACES, key=lambda p: max((v["at"] for k, v in seen.items() if k.startswith(f"satellite-{p['id']}-")), default=""))
    R = P.Size(True)
    W, H = R.W, R.H
    stop = time.monotonic() + 300  # a slow server must not hold up the hourly run
    for p in order:  # all of them: some places stay under cloud for weeks
        if time.monotonic() > stop:
            raise Skip("satellite server too slow")
        b = S.box(p["lat"], p["lon"], p["km"], H / W)
        try:
            a = S.newest_clear(b, f"{now - timedelta(14):%Y-%m-%d}", f"{now:%Y-%m-%d}")
        except requests.RequestException:
            continue
        if a and f"satellite-{p['id']}-{a['at'][:10]}" not in seen:
            break
    else:
        raise Skip("no clear satellite picture")
    at = datetime.fromisoformat(a["at"])
    big = S.picture(a, b, round(W * 1.15), round(H * 1.15))
    if S.hole(big) > .01:
        raise Skip(f"part of the {p['id']} picture is missing")
    src, date, facts = f"Copernicus Sentinel data {at.year}", day(at).upper(), [t for t, _ in p["facts"]]
    marks = [(m[0], *xy) for m, xy in zip(p["marks"], S.spots(a, b, [m[1:] for m in p["marks"]]))]
    P.reel(folder, [P.space(R, src, handle, big, date, p["name"], p["where"]), P.named(R, src, handle, big, date, marks),
                    P.points(R, "Sources: " + sources(p), handle, "WHY IT MATTERS", p["name"], facts)], R)
    (folder / "caption.txt").write_text(
        f"{p['name']}, seen from space on {day(at)}.\n{p['where']}.\n\n" + "\n".join(facts)
        + "\n\nEach dot in the picture is 10 metres wide, so only large things show.\n\n"
        f"Sources: {sources(p)}.\nContains modified Copernicus Sentinel data {at.year}.\n\n"
        "Send this to someone who follows the news. If you know this place, add to it in the comments.\n\n"
        "#osint #satellite #geopolitics #maps #worldnews", "utf8")
    return f"satellite-{p['id']}-{a['at'][:10]}"


def sources(place):
    """The names behind a place's facts, each once."""
    return ", ".join(dict.fromkeys(by for _, by in place["facts"]))


MAKERS = unit.MAKERS | {"satellite": satellite}
LAST = ("satellite",)


def order(state, now):
    """Forecasts and assessments first, then the other formats of the unit taking turns by how they did, then a satellite picture."""
    from . import track
    rest = track.order([f for f in unit.REST if f in MAKERS], state, track.load(), now)
    return [f for f in unit.FIRST if f in MAKERS] + rest + [f for f in LAST if f in MAKERS]
