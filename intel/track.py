"""How posts did, and which format to use next."""
import json
import random
from datetime import datetime, timedelta, timezone

from . import collect

FILE = collect.ROOT / "data" / "intel_results.json"
METRICS = "reach,likes,comments,saved,shares"


def fmt(name):
    return name.split("-")[0] if name.split("-")[0] in ("satellite", "news", "board") else "queue"


def load():
    return json.loads(FILE.read_text("utf8")) if FILE.exists() else {}


def update(ig, state, now=None):
    """Refresh each post once a day for 14 days. A failed reading keeps the old numbers and is never stored as zero."""
    now, res, bad = now or datetime.now(timezone.utc), load(), 0
    for name, p in state["posted"].items():
        old, at = res.get(name, {}), datetime.fromisoformat(p["at"])
        if not timedelta(hours=20) < now - at < timedelta(days=15):
            continue
        if old and now - datetime.fromisoformat(old["read_at"]) < timedelta(hours=20):
            continue
        try:
            d = ig._call("GET", f"{p['id']}/insights", metric=METRICS)["data"]
            res[name] = {x["name"]: x["values"][0]["value"] for x in d} | {"read_at": now.isoformat(timespec="seconds"), "format": fmt(name)}
        except Exception:
            bad += 1
    FILE.write_text(json.dumps(res, indent=1), "utf8")
    return bad


def score(res):
    """Sends count double: they are what carries a post to people who do not follow the account yet."""
    s = {}
    for r in res.values():
        if r.get("reach", 0) >= 20:
            s.setdefault(r["format"], []).append((2 * r.get("shares", 0) + r.get("saved", 0)) / r["reach"])
    return {k: sum(v) / len(v) for k, v in s.items()}


def order(formats, state, res, now):
    """Formats to try, best first. See ROBOT.md for the rule."""
    used = {f: max((p["at"] for n, p in state["posted"].items() if fmt(n) == f), default="") for f in formats}
    last = max(used, key=used.get) if any(used.values()) else None
    s, rng = score(res), random.Random(f"{now:%Y-%m-%d}")
    rest = sorted((f for f in formats if f != last), key=lambda f: used[f])
    if all(f in s for f in rest) and rng.random() < .7:
        rest.sort(key=lambda f: -s[f])
    return rest + ([last] if last else [])


def report(res, now):
    week = {n: r for n, r in res.items() if now - datetime.fromisoformat(r["read_at"]) < timedelta(days=8)}
    if not week:
        return "No results could be read this week."
    lines = [f"{n}: reached {r.get('reach', '?')}, sent {r.get('shares', '?')}, saved {r.get('saved', '?')}"
             for n, r in sorted(week.items(), key=lambda x: -x[1].get("reach", 0))[:6]]
    return "\n".join(lines)
