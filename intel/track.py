"""How posts did, and which format to use next."""
import json
import random
from datetime import datetime, timedelta, timezone

from autopost.instagram import reason

from . import collect

FILE = collect.ROOT / "data" / "intel_results.json"
METRICS = "reach,likes,comments,saved,shares"


def fmt(name):
    return name.split("-")[0] if name.split("-")[0] in ("satellite", "news", "board", "alert", "outlook", "assess", "signs", "study", "arms", "fleet", "score", "scene", "event") else "queue"


def load():
    return json.loads(FILE.read_text("utf8")) if FILE.exists() else {}


def find(ig, state):
    """Pieces the owner posted by hand: match them by type and first caption line, newest first. True if anything changed."""
    want = {n: p for n, p in state["posted"].items() if "first" in p}
    if not want:
        return False
    media, new = ig._call("GET", f"{ig.uid}/media", fields="id,caption,media_type,timestamp", limit=25)["data"], False
    for p in want.values():
        kind = "VIDEO" if p["kind"] == "reel" else "CAROUSEL_ALBUM"
        for m in media:
            if m["media_type"] == kind and (m.get("caption") or "").strip().split("\n")[0].strip() == p["first"].strip():
                if p.get("id") != m["id"]:
                    p["id"], p["at"], new = m["id"], datetime.fromisoformat(m["timestamp"]).isoformat(), True
                break
    return new


def read(ig, media_id):
    """Full numbers need the instagram_business_manage_insights permission; without it only likes and comments can be read."""
    try:
        d = ig._call("GET", f"{media_id}/insights", metric=METRICS)["data"]
        return {x["name"]: x["values"][0]["value"] for x in d}
    except Exception:
        d = ig._call("GET", media_id, fields="like_count,comments_count")
        return {k: d[f] for k, f in (("likes", "like_count"), ("comments", "comments_count")) if f in d}


def update(ig, state, now=None):
    """Refresh each post once a day for 14 days. A failed reading keeps the old numbers and is never stored as zero."""
    now, res, bad = now or datetime.now(timezone.utc), load(), 0
    for name, p in state["posted"].items():
        if "id" not in p:  # handed over, not seen on Instagram yet
            continue
        old, at = res.get(name, {}), datetime.fromisoformat(p["at"])
        if not timedelta(hours=20) < now - at < timedelta(days=15):
            continue
        if old and now - datetime.fromisoformat(old["read_at"]) < timedelta(hours=20):
            continue
        try:
            got = read(ig, p["id"])
        except Exception as e:
            print("result not readable:", reason(e))
            bad += 1
            continue
        res[name] = got | {"read_at": now.isoformat(timespec="seconds"), "format": fmt(name)}
    FILE.write_text(json.dumps(res, indent=1), "utf8")
    return bad


def score(res):
    """Sends count double: they are what carries a post to people who do not follow the account yet.
    If no post has a reach figure, likes plus comments are compared instead."""
    s = {}
    if not any("reach" in r for r in res.values()):
        for r in res.values():
            if "likes" in r:
                s.setdefault(r["format"], []).append(r["likes"] + 2 * r.get("comments", 0))
        return {k: sum(v) / len(v) for k, v in s.items()}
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
    words = (("reach", "reached"), ("shares", "sent"), ("saved", "saved"), ("likes", "likes"), ("comments", "comments"))
    lines = [f"{n}: " + ", ".join(f"{w} {r[k]}" for k, w in words if k in r)
             for n, r in sorted(week.items(), key=lambda x: -x[1].get("reach", x[1].get("likes", 0)))[:6]]
    return "\n".join(lines)
