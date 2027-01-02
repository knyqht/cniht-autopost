"""Once a month: how far each source earned the trust that source_registry.toml gives it. data/osint/source_reliability.json holds a recommendation; the owner changes the registry or not.

up        share of its readings that worked
breaks    days in the last 30 on which its layout could not be read (a fault in the reply, not a site that was down)
together  share of its unusual readings that met another kind of evidence. Shown, and used only upwards: a source that stands alone may simply be first"""
import re
from collections import defaultdict
from datetime import datetime, timedelta

from . import store

LEAST_DAYS, LEAST_RUNS, LEAST_ODD, PRIOR = 14, 20, 10, 5
BROKE = re.compile(r"^no reading: \w*(Error|Exception)$")  # the name of a fault alone; a site that was down gives a sentence


def measure(lines, registry):
    seen = defaultdict(lambda: {"ok": 0, "bad": 0, "days": set(), "broke": set(), "odd": 0, "met": 0})
    events = [(e["r"], e["from"], e["to"], e["f"]) for x in lines for e in x.get("events", []) if len(e["f"]) > 1]
    for x in lines:
        day = x["at"][:10]
        for s in x.get("ok", []):
            seen[s]["ok"] += 1
            seen[s]["days"].add(day)
        for s, why in x.get("bad", {}).items():
            if why.startswith("no reading"):
                seen[s]["bad"] += 1
                seen[s]["days"].add(day)
                if BROKE.match(why):
                    seen[s]["broke"].add(day)
        for u in x.get("unusual", []):
            at = datetime.fromisoformat(u["at"])
            seen[u["s"]]["odd"] += 1
            seen[u["s"]]["met"] += any(r == u["r"] and datetime.fromisoformat(a) <= at < datetime.fromisoformat(b) and set(f) - {u["f"]} for r, a, b, f in events)
    out = {}
    for s in registry.sources:
        if not s["enabled"]:
            continue
        d, now = seen[s["id"]], s["reliability"]
        runs = d["ok"] + d["bad"]
        row = {"now": now, "runs": runs, "days": len(d["days"]), "up": round(d["ok"] / runs, 3) if runs else None, "breaks": len(d["broke"]), "together": round(d["met"] / d["odd"], 2) if d["odd"] >= LEAST_ODD else None}
        if len(d["days"]) < LEAST_DAYS or runs < LEAST_RUNS:
            row["recommended"], row["why"] = None, "learning: too little history"
        else:
            new = now * (.5 + .5 * row["up"]) * (.9 if row["breaks"] else 1) + (.05 if (row["together"] or 0) >= .5 else 0)
            row["recommended"] = round(min(.95, max(.05, new)), 2)
            row["why"] = "keep" if abs(row["recommended"] - now) < .03 else f"read {row['up']:.0%} of the time, {row['breaks']} days with a broken layout"
        out[s["id"]] = row
    return out


def trust(lines, registry, now):
    """{source: 0 to 1} for sources that did not work on some of the last 30 days. Unlike the recommendation above it is used at once, in correlate.py, and only ever downwards: a source that breaks counts less
    until it has worked for a while, and one that works counts as the registry says. The middle of a beta distribution that begins with PRIOR good days, so one bad day is no verdict."""
    good, bad, since = defaultdict(set), defaultdict(set), (now - timedelta(days=30)).isoformat()
    for x in lines:
        if x["at"] >= since:
            for s in x.get("ok", []):
                good[s].add(x["at"][:10])
            for s, why in x.get("bad", {}).items():
                if BROKE.match(why):  # a site that was down says nothing about the readings it gave
                    bad[s].add(x["at"][:10])
    return {s: round((PRIOR + len(good[s] - bad[s])) / (PRIOR + len(good[s] | bad[s])), 3) for s in sorted(bad) if any(r["id"] == s and r["enabled"] for r in registry.sources)}


def update(data, lines, registry, now):
    d = measure(lines, registry)
    store.State._put(data / "source_reliability.json", {"at": now.isoformat(timespec="minutes"), "note": "A recommendation. Nothing reads it: change source_registry.toml to accept it.", "sources": d}, 1)
    return {k: v for k, v in d.items() if v["recommended"] is not None and v["why"] != "keep"}
