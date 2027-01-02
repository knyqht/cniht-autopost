"""What must not wait for the next normal piece. Rules: intel/ROBOT.md.

`find` looks for a new US strike, an explosion at a nuclear test site, a change on an official list, refuelling planes gathering, and leads that many news sites
carry at once. News alone never makes a piece: the last two finders only say where to look, and the piece is an assessment from several sources (`unit.at_once`) or nothing.
"""
import re
from datetime import datetime, timedelta, timezone
from math import cos, hypot, radians
from statistics import median
from urllib.parse import urlparse

from . import analyse, blocked, calls, forecast, leads, unit, watch
from .statement import data, force_series, slug, topic

FRESH, STRONG, MANY = timedelta(hours=12), 4.0, 12  # MANY: sites that carry one lead about the Pentagon, the CIA or another US service
TEST_SITES = {"North Korea's nuclear test site": (41.28, 129.08), "China's nuclear test site": (41.6, 88.8), "Russia's nuclear test site": (73.4, 54.8)}
when = datetime.fromisoformat


def struck(recs, now):
    """Many news sites say the US struck a state, and hardly any did in the week before."""
    if x := forecast.struck(recs, now):
        yield {"key": f"strike-{x[0]}", "topic": x[0], "country": x[0], "sites": x[2], "since": x[1], "make": unit.struck}


def explosion(recs, now):
    """The earthquake list calls something an explosion, close to where nuclear weapons were tested. Mining blasts elsewhere never count."""
    look = lambda r: {x["id"]: x for x in d["explosions"] if isinstance(x, dict)} if (d := data(r, "quakes")) else None
    cur, old = look(recs[-1]) or {}, [x for r in recs[:-1] if now - when(r["at"]) > FRESH and (x := look(r)) is not None]
    for i, x in cur.items():
        for name, (la, lo) in TEST_SITES.items():
            if hypot(x["lat"] - la, (x["lon"] - lo) * cos(radians(la))) * 111 < 120 and old and all(i not in o for o in old):
                yield {"key": "explosion-" + slug(i), "place": name, "quake": x, "make": unit.explosion}


def changed(recs, now):
    """An official list says something it did not say before: embassy staff leave, the highest travel warning, or a new flight ban."""
    w, fresh = watch.load(), lambda x: x.get("seen") and now - when(x["seen"]) < FRESH
    for c, rows in w["travel"].items():
        new, old = rows[-1], rows[-2] if len(rows) > 1 else {"level": 0, "staff": ""}
        if fresh(new) and now - when(new["day"] + "T00:00+00:00") < timedelta(days=10) and (new["staff"] and not old["staff"] or new["level"] == 4 > old["level"]):  # an old warning under a new name is no change
            yield {"key": f"travel-{c}", "topic": c, "country": c, "by": "US State Department", **unit.told(new, bool(new["staff"] and not old["staff"])), "make": unit.changed}
    for c, x in w["flights"].items():
        for i, r in x["notices"].items():
            before = [y for j, y in x["notices"].items() if j != i and (not y.get("gone") or now - when(y["gone"]) < timedelta(days=60))]
            if fresh(r) and not r.get("rule") and (not before or r["area"] == "all" and all(y["area"] == "part" for y in before)):  # a renewal is no news
                yield {"key": f"flights-{c}", "topic": c, "country": c, "by": "US aviation regulator FAA", **unit.grounded(x["name"], i, r), "make": unit.changed}


def gathering(recs, now):
    """Refuelling planes far above normal in one region, in two different readings in a row. It came before each of the last strikes."""
    for r in analyse.judge(recs, now):
        if not r["key"].startswith("tanker:") or r["state"] != "up" or r["z"] < STRONG or now - (at := when(r["at"])) > timedelta(hours=2):
            continue
        before = next(b for b in analyse.judge([x for x in recs if when(x["at"]) < at], now) if b["key"] == r["key"])
        if before["state"] == "up":
            yield {"key": "tankers-" + slug(r["key"][7:]), "region": r["key"][7:], "row": r, "make": unit.gathering}


def lead(recs, now):
    """One finding about the Pentagon, the CIA or another US service that many sites carry."""
    for g in leads.recent(recs, now, 12):
        if g["us"] and g["n"] >= MANY:
            yield {"key": f"assess-{g['country'] or slug(g['key'])}", "topic": g["country"], "country": g["country"], "groups": [g], "make": unit.at_once}


def fighting(recs, now):
    """News about military force in one country jumps far above what is usual there, in two readings in a row. Where to look, never a piece by itself."""
    cur = data(recs[-1], "force")
    if not cur or now - (at := when(cur["until"])) > timedelta(hours=3):
        return
    for c, d in sorted(cur["countries"].items(), key=lambda x: -x[1]["n"]):
        if d["n"] < 8 or c == "United States":  # it is named in most stories as the one acting, not as the place
            continue
        s = [(t, v) for t, v in force_series(recs, c) if t <= at and at - t <= timedelta(days=14)]
        past = [v for t, v in s if at - t > timedelta(hours=3)]
        if len(past) < 150:
            continue
        m = median(past)
        spread = max(1.4826 * median(abs(v - m) for v in past), 1.5)
        recent = [v for t, v in s if timedelta(hours=3) < at - t <= timedelta(hours=48)]
        before = [v for t, v in s if t < at][-1]
        if d["n"] < (4 if m < 3 else 3) * (m + 1) or (d["n"] - m) / spread < STRONG or before < 2 * (m + 1) or d["n"] <= 1.25 * max(recent, default=0):
            continue  # the last test keeps a story that goes on for days from coming back every day
        t = topic(c) or slug(c)
        items = [{"t": c, "u": u, "s": urlparse(u).netloc.removeprefix("www."), "n": 1, "us": False} for u in d.get("links", ())]
        yield {"key": f"assess-{t}", "topic": t, "country": t, "since": at, "groups": [{"country": t, "n": d["n"], "us": False, "first": recs[-1]["at"], "key": t, "items": items}], "make": unit.at_once}


FINDERS = (struck, explosion, changed, gathering, lead, fighting)  # most important first


def find(recs, state, now, a_day):
    """The first event worth a look that was not used already, as (name, event), or None. `a_day`: how many alerts 24 hours may hold."""
    if not recs:
        return None
    past = {n: when(p["at"]) for n, p in state["posted"].items() if n.startswith("alert-")}
    if sum(now - t < timedelta(hours=24) for t in past.values()) >= a_day:
        return None
    today = [n for n, t in past.items() if now - t < timedelta(hours=24)]
    for f in FINDERS:
        try:
            for e in f(recs, now):
                if blocked.event(e):
                    continue
                name = f"alert-{e['key']}-{now:%Y-%m-%d}"
                about = re.compile(rf"-({re.escape(e.get('topic') or e['key'])}|{re.escape(e['key'])})-20\d\d-")
                same = [n for n in today if about.search(n) and (f is not struck or "-strike-" in n)]  # one alert per country a day; a strike always goes out
                if not same and state["tries"].get(name, 0) < 3:
                    if e.get("make") is unit.at_once and calls.free(state, now) < calls.PIECE:  # it is not given up: the next run looks again
                        print("alert waits, too few calls of the language model are free:", name)
                        continue
                    return name, e
        except Exception as x:  # one broken reading must not hide the others
            print("alert check broke:", f.__name__, type(x).__name__, x)
    return None


def build(e, state, now, folder, handle):
    """Make the piece. Raises `unit.Skip` when a closer look finds too little."""
    e["make"](e, folder, now.astimezone(timezone.utc), handle, state)
