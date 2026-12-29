"""Did a signal move before dated events, and how often would that happen by chance?  python -m intel.events

Only events with an exact date and a named source go in data/events.json. Comparing by date (Washington time), a spike
counts if it began on the event's day or in the two days before.
"""
import json
from datetime import date, datetime, timedelta

from .collect import ROOT

BEFORE = 2


def compare(spikes, events, first, last):
    spikes = set(spikes)
    window = lambda d: [s for s in sorted(spikes) if 0 <= (d - s).days <= BEFORE]
    days = [first + timedelta(n) for n in range(BEFORE, (last - first).days + 1)]
    chance = sum(bool(window(d)) for d in days) / len(days)
    rows = [{"event": e["name"], "date": e["date"], "spikes": [str(s) for s in window(date.fromisoformat(e["date"]))]}
            for e in events if first <= date.fromisoformat(e["date"]) <= last]
    return {"rows": rows, "hits": sum(bool(r["spikes"]) for r in rows), "of": len(rows), "chance": round(chance, 2)}


def pizza():
    d = json.loads((ROOT / "data/studies/pizza_index.json").read_text("utf8"))
    sp = [datetime.strptime(e["date"], "%B %d, %Y").date() for e in d["episodes"]]
    ev = json.loads((ROOT / "data/events.json").read_text("utf8"))
    return compare(sp, ev, date(2026, 1, 5), date(2026, 7, 29)) | {"spike_days": len(set(sp)),
                                                                  "all": [str(s) for s in sorted(set(sp))]}


if __name__ == "__main__":
    print(json.dumps(pizza(), indent=1))
