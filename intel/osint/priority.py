"""The desk's top ten: what to watch now, in one order, and one way from an item to a forecast.

priority_score = confidence × corroboration × freshness × family_weight × region_weight
Each factor is in [0, 1] and computed by code from stored data; the product is a ranking for a person, never
a probability of anything (a confidence is not a chance, see gate.py). It can be recomputed from a fixture.
"""
from datetime import datetime, timedelta

from .. import blocked, forecast
from ..leads import STATES

CONFIDENCE = {"high": 1.0, "moderate": 0.6, "low": 0.25, "": 0.25}
FAMILY = {"air": 0.9, "sea": 0.9, "notice": 1.0, "imagery": 0.8, "thermal": 0.7, "cyber": 0.7,
          "ground": 0.6, "proximity": 0.6, "report": 0.35, "claim": 0.0, "market": 0.0}
REGION = {"Middle East": 1.0, "Eastern Europe": 1.0, "Taiwan and East Asia": 1.0,
          "Caribbean and Florida": 0.9, "Washington DC": 0.9, "Northern Europe": 0.8,
          "East Africa and Red Sea": 0.8, "Northern South America": 0.8, "South Asia": 0.0}
HALF = timedelta(hours=6)   # freshness halves every six hours
LEAST = 4                   # cases a chance is counted from, at least, as in forecast.plan


def when(t):
    return t if isinstance(t, datetime) else datetime.fromisoformat(str(t).replace("Z", "+00:00"))


def freshness(age, half=HALF):
    return round(0.5 ** (max(0.0, age.total_seconds()) / half.total_seconds()), 3) if half else 1.0


def corroboration(roots, families):
    return round(0.5 * min(1.0, roots / 2.0) + 0.5 * min(1.0, families / 3.0), 3)


def family_weight(families):
    """One strong family gives half the weight, two independent strong families give all of it."""
    ws = [FAMILY.get(f, 0.5) for f in families]
    return round(min(1.0, sum(ws) / 2.0), 3) if ws else 0.0


def held(item):
    """What the robot makes nothing about (blocked.py), by region, by state or by name."""
    return blocked.event(item) or bool(blocked.named(item.get("question")))


def score(item, now):
    if held(item):
        return 0.0
    age = now - when(item["first_signal"])
    families = [f for f in item.get("families") or () if FAMILY.get(f, 0.5) > 0]  # a claim or a price weighs nothing, so it corroborates nothing either
    return round(CONFIDENCE.get(item.get("confidence", ""), 0.25)
                 * corroboration(item.get("roots", 0), len(families))
                 * freshness(age) * family_weight(families)
                 * REGION.get(item.get("region"), 0.5), 4)


def _row(item, now):
    return item | {"score": score(item, now),
                   "since_first_hours": round((now - when(item["first_signal"])).total_seconds() / 3600, 2)}


def rank(items, now):
    """Every item with its score, highest first. Ties: the older first signal, then region, so runs agree."""
    return sorted((_row(i, now) for i in items),
                  key=lambda r: (-r["score"], r["first_signal"], r["region"]))


def panel(items, now, n=10):
    """The payload the desk reads: /desk/api/priority is this dict written as a JSON file by the run."""
    rows = [r for r in rank(items, now) if r["score"] > 0][:n]
    return {"generated_at": now.isoformat(timespec="seconds"), "n": len(rows), "items": [
        {k: r.get(k) for k in ("id", "score", "region", "type", "families", "confidence", "roots",
                               "since_first_hours", "first_signal", "forecast", "question")} for r in rows]}


def spawn(item, now, yes, of, basis, by, book=None, key=None):
    """A forecast for data/forecasts.json from a priority item: will the US strike the state the item names (`country`, as
    in leads.STATES) by the time `by`. That is the one question forecast.settle can answer from the readings, so every
    other item is refused, a whole region too, and the words of the question are always written here.

    The chance follows from the count, `yes` of `of` earlier cases, and `basis` says what was counted. It must be how often
    the US struck. data/studies/strikes.json does not say that: it counts how often a struck state hit back."""
    country = item.get("country") or ""
    if held(item):
        raise ValueError("no forecast is made about this place")
    if country not in STATES:
        raise ValueError("only a strike on a state the robot watches can be settled: no state, no forecast")
    if not basis or type(yes) is not int or type(of) is not int or not 0 <= yes <= of or of < LEAST:
        raise ValueError(f"a forecast needs a count of at least {LEAST} cases and what was counted: no basis, no forecast")
    last = when(by)
    if now.tzinfo is None or last.tzinfo is None or last <= now:
        raise ValueError("a forecast needs a last day that is still to come, with its time zone")
    entry = {"kind": "strike", "region": STATES[country][1], "country": country,
             "p": round(forecast.rate(yes, of), 2), "yes": yes, "of": of, "basis": basis,
             "by": last.isoformat(timespec="minutes"), "asked": now.isoformat(timespec="minutes"), "outcome": None,
             "from_priority": item.get("id", ""),
             "text": f"A US strike on {country.replace('-', ' ').title()} by {last.day} {last:%B %Y}"}
    key = key or f"strike-{country}-{now:%Y-%m-%d}"
    if book is not None:
        if key in book:  # law 7: a forecast is never changed once made
            raise ValueError("a forecast of this name was made already")
        book[key] = entry
    return key, entry
