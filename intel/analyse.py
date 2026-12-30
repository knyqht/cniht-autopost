"""Compare the newest reading of each signal with its own history.

A signal is only called up or down when it has at least 14 earlier days at a similar hour, is at least 3 robust
standard deviations from normal, and has moved by a minimum amount. Otherwise it is normal, "learning" or "no reading".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from statistics import median

from .collect import REGIONS, STORE, TOPICS

MIN_DAYS, MIN_Z, MAX_AGE_H = 14, 3.0, 6


def _pizza(d):
    v = [x for x in d["venues"].values() if x]  # the tracker says 0 means no data, not an empty room
    return sum(v) / len(v) if len(v) >= 3 else None  # one or two venues say nothing about the area


# key: (label, unit, smallest change that matters, source key, reader)
SIGNALS = {"pizza": ("Places near the Pentagon", "% full", 15, "pizza", _pizza)}
for _r in REGIONS:
    if _r != "Washington DC":
        SIGNALS[f"tanker:{_r}"] = (f"Refuel planes: {_r}", "in view", 4, "aircraft", lambda d, r=_r: d["regions"].get(r, {}).get("tanker"))
for _t in TOPICS:
    SIGNALS[f"news:{_t}"] = (f"News volume: {_t}", "% of coverage", .5, "news",
                             lambda d, t=_t: d["last_6h"] if d["topic"] == t else None)
SIGNALS["drones"] = ("Military drones broadcasting", "in watched areas", 3, "aircraft",
                     lambda d: sum(d["regions"][r]["drone"] for r in list(REGIONS)[:5] if r in d["regions"]) if "drone" in d["regions"]["Middle East"] else None)
SIGNALS["ships"] = ("Tanker ships: Baltic", "moving", 8, "ships", lambda d: d["tankers_moving"])
SIGNALS["advisories"] = ("Do-not-travel countries", "countries", 1, "advisories", lambda d: len(d["level4"]))


def average(xs):
    xs = list(xs)
    return sum(xs) / len(xs)


def load(now=None, days=60):
    recs = []
    for p in sorted(STORE.glob("*.jsonl"))[-3:]:
        recs += [json.loads(x) for x in p.read_text("utf8").splitlines() if x.strip()]
    now = now or datetime.fromisoformat(recs[-1]["at"])
    return [r for r in recs if now - timedelta(days=days) <= datetime.fromisoformat(r["at"]) <= now]


def series(recs, key):
    _, _, _, src, read = SIGNALS[key]
    out = []
    for r in recs:
        s = r["signals"].get(src, {})
        if s.get("status") == "ok":
            v = read(s["data"])
            if v is not None:
                out.append((datetime.fromisoformat(r["at"]), float(v)))
    return out


def judge(recs, now):
    res = []
    for key, (label, unit, step, _, _) in SIGNALS.items():
        s = series(recs, key)
        row = {"key": key, "label": label, "unit": unit, "value": None, "normal": None, "z": None}
        if not s or now - s[-1][0] > timedelta(hours=MAX_AGE_H):
            res.append(row | {"state": "no reading", "days": len({t.date() for t, _ in s})})
            continue
        at, v = s[-1]
        near = [(t, x) for t, x in s[:-1] if t.date() < at.date() and min((t.hour - at.hour) % 24, (at.hour - t.hour) % 24) <= 2]
        days = len({t.date() for t, _ in near})
        row |= {"value": v, "at": at.isoformat(), "days": days}
        if days < MIN_DAYS:
            res.append(row | {"state": "learning"})
            continue
        m = median(x for _, x in near)
        spread = max(1.4826 * median(abs(x - m) for _, x in near), step / MIN_Z)
        z = (v - m) / spread
        state = "normal" if abs(z) < MIN_Z or abs(v - m) < step else "up" if z > 0 else "down"
        res.append(row | {"normal": m, "z": round(z, 1), "state": state})
    return res


def ready(res):
    """A daily post needs at least four signals with a real baseline."""
    return sum(r["state"] in ("up", "down", "normal") for r in res) >= 4
