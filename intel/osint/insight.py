"""Time-to-insight: how fast the robot knew, and how fast it said so.

For every event:
    lag       = first_signal − event        how soon a reading saw something
    to_brief  = brief_written − first_signal how soon a brief followed the first signal
Reported as median and p90 per source, per region and per family; one line on the desk.
(The signal-before-event lead times are intel/osint/lead_time.py; this is the other direction.)
"""
from math import ceil
from datetime import datetime


def when(t):
    return t if isinstance(t, datetime) else datetime.fromisoformat(str(t).replace("Z", "+00:00"))


def p90(values):
    v = sorted(values)
    return v[max(0, ceil(0.9 * len(v)) - 1)] if v else None


def median(values):
    v = sorted(values)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def measure(event_at, signal_times, brief_at=None):
    """One event, in hours. None when no reading is given at all: unknown stays unknown."""
    event_at, times = when(event_at), sorted(when(t) for t in signal_times)
    if not times:
        return None
    out = {"event_at": event_at.isoformat(timespec="minutes"),
           "first_signal": times[0].isoformat(timespec="minutes"),
           "lag_hours": round((times[0] - event_at).total_seconds() / 3600, 2), "signals": len(times)}
    if brief_at is not None:
        out["to_brief_hours"] = round((when(brief_at) - times[0]).total_seconds() / 3600, 2)
    return out


def aggregate(rows, by="source"):
    """rows: [{"source", "region", "family", "lag_hours", "to_brief_hours" or None}] → {key: {n, median, p90}}."""
    out = {}
    for r in rows:
        k = r.get(by) or ""
        row = out.setdefault(k, {"n": 0, "lag": [], "brief": []})
        row["n"] += 1
        if r.get("lag_hours") is not None:
            row["lag"].append(r["lag_hours"])
        if r.get("to_brief_hours") is not None:
            row["brief"].append(r["to_brief_hours"])
    return {k: {"n": v["n"], "median_lag_hours": median(v["lag"]), "p90_lag_hours": p90(v["lag"]),
                "median_to_brief_hours": median(v["brief"]), "p90_to_brief_hours": p90(v["brief"])}
            for k, v in sorted(out.items())}


def line(summary=None):
    """The one line the desk shows: median time-to-insight across all sources, or that there is none."""
    s = summary or {}
    vals = [v["median_lag_hours"] for v in s.values() if v.get("median_lag_hours") is not None]
    return f"median time-to-insight: {median(vals):.1f} hours" if vals else "median time-to-insight: not known yet"
