"""How long before an event each kind of evidence became unusual. One line per event in data/osint/lead_times.jsonl, and the spread of them once a month in lead_times_summary.json.

Events: US strikes in data/studies/strikes.json that carry a source (one the robot only found in news titles does not count until somebody added one), explosions at a nuclear test
site, and the first of a run of ship gaps. `basis` says what the times rest on: "press", days counted from news reports before the robot collected anything, or "readings", its own."""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from . import store

BEFORE, AFTER = timedelta(days=14), timedelta(hours=24)
PRESS = {"tankers": "air", "carrier": "sea", "airspace": "notice"}  # the signs in strikes.json that are evidence. "staff", the order to leave, is an official statement
when = datetime.fromisoformat


def region_of(country):
    from ..leads import STATES  # the same list of states as the live robot
    return STATES.get(country.lower().replace(" ", "-"), (None, None))[1]


def strikes(path):
    for c in store._json(path).get("cases", []):
        if c.get("src"):
            yield {"event": c["id"], "class": "us_strike", "region": region_of(c["country"]), "at": datetime.fromisoformat(c["day"]).replace(tzinfo=timezone.utc), "precision": "day",
                   "signs": {PRESS[k]: v["days"] * 24 for k, v in (c.get("signs") or {}).items() if v and k in PRESS}}


def explosions(folder, now):
    """Explosions near a nuclear test site, from the live robot's readings of the US earthquake list. Quarry blasts elsewhere are not events."""
    from ..alert import TEST_SITES
    from .config import km
    seen = set()
    for p in sorted(folder.glob("2*.jsonl"))[-2:]:
        for x in p.read_text("utf8").splitlines():
            d = json.loads(x)["signals"].get("quakes", {})
            for q in (d.get("data") or {}).get("explosions", []) if d.get("status") == "ok" else []:
                if q["id"] not in seen and any(km(q["lat"], q["lon"], *site[:2]) <= 120 for site in TEST_SITES.values()):
                    seen.add(q["id"])
                    yield {"event": f"explosion-{q['id']}", "class": "explosion", "region": None, "point": (q["lat"], q["lon"]), "at": when(q["at"]), "precision": "minute", "signs": {}}


def gaps(lines):
    """The first unusual count of silent ships in a region after three days without one."""
    last = {}
    for x in lines:
        for u in x.get("unusual", []):
            if u["t"] == "dark_gaps":
                at = when(u["at"])
                if u["r"] not in last or at - last[u["r"]] > timedelta(days=3):
                    yield {"event": f"gaps-{u['r'].lower().replace(' ', '-')}-{at:%Y-%m-%d}", "class": "dark_gap_cluster", "region": u["r"], "at": at, "precision": "minute", "signs": {}}
                last[u["r"]] = at


def measure(event, lines, now):
    """The records this event gives, or none while its last day is not over."""
    out, head = [], {"event": event["event"], "class": event["class"], "region": event["region"], "at": event["at"].isoformat(), "precision": event["precision"]}
    if event["signs"]:
        out.append(head | {"basis": "press", "lead_hours": event["signs"]})
    if now < event["at"] + AFTER or not lines or when(lines[0]["at"]) > event["at"]:
        return out
    first, read = {}, set()
    for x in lines:
        if event["at"] - BEFORE <= when(x["at"]) <= event["at"] + AFTER:
            read.update(x.get("ok", []))
            for u in x.get("unusual", []):
                if u["r"] == event["region"] and not u.get("d") and event["at"] - BEFORE <= when(u["at"]) and (u["f"] not in first or u["at"] < first[u["f"]]["at"]):
                    first[u["f"]] = u
    return [*out, head | {"basis": "readings", "days_of_history": min(14, (event["at"] - when(lines[0]["at"])).days), "sources_read": len(read),
                          "lead_hours": {f: round((event["at"] - when(u["at"])).total_seconds() / 3600, 1) for f, u in first.items()}, "first": {f: f"{u['s']}: {u['t']}" for f, u in first.items()}}]


def update(data, events, lines, now):
    """Adds what is new. A record is never changed once written, so the past cannot be made to look better."""
    path = data / "lead_times.jsonl"
    old = records(data)
    have = {(r["event"], r["basis"]) for r in old}
    new = [r for e in events if e["region"] for r in measure(e, lines, now) if (r["event"], r["basis"]) not in have]
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in new)
    return new


def records(data):
    p = data / "lead_times.jsonl"
    return [json.loads(x) for x in p.read_text("utf8").splitlines() if x.strip()] if p.exists() else []


def spread(rows):
    """class -> basis -> family -> how many events it came before, and the earliest, middle and latest lead in hours."""
    sets, of = defaultdict(list), defaultdict(int)
    for r in rows:
        of[r["class"], r["basis"]] += 1
        for f, h in r["lead_hours"].items():
            sets[r["class"], r["basis"], f].append(h)
    out = {}
    for (c, b, f), hs in sorted(sets.items()):
        out.setdefault(c, {}).setdefault(b, {"events": of[c, b], "families": {}})["families"][f] = {"n": len(hs), "most": max(hs), "median": median(hs), "least": min(hs)}
    return out
