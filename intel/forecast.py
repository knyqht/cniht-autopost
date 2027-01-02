"""Forecasts with a stated basis, kept in data/forecasts.json and scored by the robot itself.

A forecast is a question the robot can settle from its own readings, a chance counted from past cases, and a last day. Once made it is never changed.
back  a state the US has struck hits back at US forces, bases, ships or a partner's territory (past cases: data/studies/strikes.json)
ban   a US flight ban that ends soon is renewed (past cases: the earlier notices for that state in data/watch.json)

The ledger of incidents (osint/ledger.py) is asked first. An incident there that fits without a doubt settles a forecast. One that may fit never does: then the forecast waits for the owner (`waits`), who answers
through .github/workflows/room.yml, and after WAIT without an answer it is void.
"""
import json
import re
from datetime import datetime, timedelta, timezone

from . import blocked
from .collect import ROOT
from .leads import QUARTER, STATES

FILE = ROOT / "data" / "forecasts.json"
STRIKES = ROOT / "data" / "studies" / "strikes.json"
WORDS = ((5, "almost no chance"), (20, "very unlikely"), (45, "unlikely"), (55, "roughly even"), (80, "likely"), (95, "very likely"), (99, "almost certain"))
ANSWERS = ROOT / "data" / "forecast_answers.jsonl"
WAIT = timedelta(days=14)
FORCE = ("air_strike", "bombing", "naval_incident", "ground_fighting", "force_not_specified", "mass_killing", "weapon_of_mass_destruction")  # kinds of incident in which somebody is hit
MIN_SITES, NEW_SITES = 3, 8  # sites that say it in a title: enough to settle a question; enough to call a strike new
when = datetime.fromisoformat


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def scale(p):
    """The words US intelligence uses for a chance (Intelligence Community Directive 203), with their range in percent."""
    lo = 1
    for hi, word in WORDS:
        if p * 100 <= hi or hi == 99:
            return word, lo, hi
        lo = hi


def ranges():
    """Every word for a chance with its range in percent."""
    return [(word, lo, hi) for (hi, word), lo in zip(WORDS, (1, *(hi for hi, _ in WORDS)))]


def rate(yes, n):
    """A chance from a few cases. It is never 0 or 1, because a few cases cannot show that something is impossible or certain."""
    return (yes + 1) / (n + 2)


def strikes():
    return json.loads(STRIKES.read_text("utf8"))


def alike(country, s=None):
    """Earlier strikes to count from: only its own for a state that is known to answer every time, all the others together for the rest."""
    s = s or strikes()
    alone = [slug(c) for c in s["alone"]]
    return [c for c in s["cases"] if not c.get("open") and (slug(c["country"]) == country if country in alone else slug(c["country"]) not in alone)]


def back(country, held, within, s=None):
    """The chance that a struck state hits back by day `within`, given that nothing came up to day `held`: (chance, how many did, of how many)."""
    left = [c for c in alike(country, s) if not c["back"] or c["back"]["days"] > held]
    yes = sum(1 for c in left if c["back"] and c["back"]["days"] <= within)
    return rate(yes, len(left)), yes, len(left)


def keep(s):
    STRIKES.write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n", "utf8", newline="\n")


def deeds(recs, what, since, until):
    """The readings in which enough sites said in a title that this happened."""
    out = []
    for r in recs:
        d = r["signals"].get("leads", {})
        if d.get("status") == "ok" and since <= when(r["at"]) <= until and d["data"]["deeds"].get(what, 0) >= MIN_SITES:
            out.append((when(r["at"]), d["data"]["deeds"][what]))
    return out


def happened(recs, what, since, until):
    """The first of two readings within 12 hours that say so, or None."""
    at = [t for t, _ in deeds(recs, what, since, until)]
    return next((a for a, b in zip(at, at[1:]) if b - a <= timedelta(hours=12)), None)


def covered(recs, since, until):
    """The share of this time whose news titles were read, by the quarter hour."""
    ok = [d["data"] for r in recs if (d := r["signals"].get("leads", {})).get("status") == "ok"]
    seen = {when(d["until"]) - QUARTER * i for d in ok for i in range(d["files"])}
    return min(1, sum(since < t <= until for t in seen) / max(1, (until - since) / QUARTER))


def struck(recs, now):
    """A new US strike on a state: many sites say so in the newest reading, and hardly any did in the week before. (state, first seen, sites) or None."""
    d = recs[-1]["signals"].get("leads", {}) if recs else {}
    if d.get("status") != "ok":
        return None
    for what, n in d["data"]["deeds"].items():
        c = what.removeprefix("us>")
        if what.startswith("us>") and n >= NEW_SITES and not blocked.state(c):
            near = deeds(recs, what, now - timedelta(hours=24), now)
            if covered(recs, now - timedelta(days=4), near[0][0]) > .3 and not deeds(recs, what, now - timedelta(days=8), near[0][0] - timedelta(seconds=1)):
                return c, near[0][0], n
    return None


def load():
    return json.loads(FILE.read_text("utf8")) if FILE.exists() else {}


def save(book):
    FILE.write_text(json.dumps(book, indent=1, ensure_ascii=False), "utf8", newline="\n")


def plan(book, w, now, s=None):
    """Open the questions that have a basis today. Returns the new ones."""
    new, s = {}, s or strikes()
    for c in s["cases"]:
        if not c.get("open") or blocked.state(slug(c["country"])):
            continue
        day, k = datetime.fromisoformat(c["day"]).replace(tzinfo=timezone.utc), slug(c["country"])
        held = (now - day).days
        hit = any(f["outcome"] for f in book.values() if f["kind"] == "back" and f["case"] == c["id"])
        for within in (7, 14):
            if not hit and (within - 7 if within > 7 else 0) <= held <= within - 2:
                p, yes, n = back(k, held, within, s)
                if n >= 4:
                    new[f"back-{c['id']}-{within}"] = {"kind": "back", "case": c["id"], "country": k, "p": round(p, 2), "yes": yes, "of": n, "held": held, "within": within,
                                                       "by": (day + timedelta(days=within + 1) - timedelta(minutes=1)).isoformat(),
                                                       "text": f"{c['country']} hits back at US forces, a US base or a US partner by {day + timedelta(days=within):%d %B %Y}".replace(" 0", " ")}
    for k, x in w["flights"].items():
        if blocked.state(k):
            continue
        for i, r in x["notices"].items():
            if r["kind"] == "ban" and "military" in r.get("why", "") and r.get("until") and not r.get("gone") and timedelta(hours=2) < when(r["until"]) - now < timedelta(days=4):
                past = [y for j, y in x["notices"].items() if j != i and y["kind"] == "ban" and y.get("until") and when(y["until"]) < when(r["until"]) and y.get("renewed") is not None]
                new[f"ban-{k}-{slug(i)}"] = {"kind": "ban", "country": k, "notice": i, "p": round(rate(sum(y["renewed"] for y in past), len(past)), 2), "yes": sum(y["renewed"] for y in past), "of": len(past),
                                             "by": r["until"], "text": f"The US flight ban over {'part of ' if r['area'] == 'part' else ''}{x['name']} is renewed when notice {i} ends"}
    new = {i: f | {"asked": now.isoformat(timespec="minutes"), "outcome": None} for i, f in new.items() if i not in book}
    book.update(new)
    return new


def recorded(f, known):
    """What the ledger holds about a question on force between the US and a state: (the incident that settles it or None, those that may fit). It must be confirmed, on a day wholly inside the time of the question, and the
    record must say who struck; for a US strike it must also lie in that state. What is unconfirmed fits nothing. Everything else between the two in that region and time may fit."""
    us = f["kind"] == "strike"
    striker, region, first, last = "us" if us else f["country"], STATES.get(f["country"], (None, None))[1], when(f["asked"]), when(f["by"])
    near = [r for r in known if {"us", f["country"]} <= set(r["actors"]) and r["region"] == region and r["type"] in FORCE and r["verification"] in ("confirmed", "likely")
            and f"{first:%Y-%m-%d}" <= r["date"] <= f"{last:%Y-%m-%d}" and r.get("by", striker) == striker]
    whole = lambda d: f"{first:%Y-%m-%d}" < d and (d < f"{last:%Y-%m-%d}" or f"{last:%H:%M}" == "23:59")
    sure = [r for r in near if r["verification"] == "confirmed" and r.get("by") == striker and whole(r["date"]) and (not us or r["location_geo"] == f["country"])]
    return min(sure, key=lambda r: r["date"], default=None), near


def answers():
    """{forecast: the owner's last answer}."""
    return {r["forecast"]: r["answer"] for r in map(json.loads, ANSWERS.read_text("utf8").splitlines())} if ANSWERS.exists() else {}


def waiting(book):
    """The questions that wait for the owner."""
    return [i for i, f in book.items() if f.get("waits") and f["outcome"] is None and not f.get("void")]


def settle(book, recs, w, now, known=(), said=None):
    """Compare every open question with what the ledger and the readings say. Without enough readings it is void, never a "no". Returns the ids settled now. `known`: the incidents of the ledger; `said`: the owner's answers."""
    done, said = [], said or {}
    for i, f in book.items():
        if f["outcome"] is not None or f.get("void"):
            continue
        by, asked = when(f["by"]), when(f["asked"])
        fits, near = recorded(f, known) if f["kind"] in ("back", "strike") else (None, [])
        what = f"us>{f['country']}" if f["kind"] == "strike" else f"{f['country']}>us"
        if fits:
            f |= {"outcome": True, "settled": f"{fits['date']}T12:00+00:00", "how": f"In the ledger of incidents: {fits['id']}"}
        elif (near or f.get("waits")) and now > by + timedelta(hours=6) and not happened(recs, what, asked, by):  # the news did not say so, and the record leaves it open: no "no" is made of that
            f.setdefault("waits", {"since": now.isoformat(timespec="minutes"), "for": [r["id"] for r in near][:5]})
            if (word := said.get(i)) in ("yes", "no"):
                f |= {"outcome": word == "yes", "settled": by.isoformat(), "how": "Settled by the owner from the record"}
            elif word or now - when(f["waits"]["since"]) > WAIT:
                f |= {"void": "nobody could say whether it was this"}
        elif f["kind"] == "back":
            if at := happened(recs, f"{f['country']}>us", asked, min(now, by)):
                f |= {"outcome": True, "settled": at.isoformat(timespec="minutes"), "how": "Reported by several news sites in two readings"}
            elif now > by + timedelta(hours=6):
                if deeds(recs, f"{f['country']}>us", asked, by):
                    f |= {"void": "only single readings said so"}
                else:
                    f |= {"outcome": False, "settled": by.isoformat(), "how": "Not reported"} if covered(recs, asked, by) >= .6 else {"void": "too few readings"}
        elif f["kind"] == "strike":
            if at := happened(recs, f"us>{f['country']}", asked, min(now, by)):
                f |= {"outcome": True, "settled": at.isoformat(timespec="minutes"), "how": "Reported by several news sites in two readings"}
            elif now > by + timedelta(hours=6):
                f |= {"outcome": False, "settled": by.isoformat(), "how": "Not reported"} if covered(recs, asked, by) >= .6 else {"void": "too few readings"}
        else:
            rows = w["flights"].get(f["country"], {}).get("notices", {})
            later = [j for j, r in rows.items() if j != f["notice"] and r["kind"] == "ban" and r.get("until") and when(r["until"]) > by and r["seen"] and when(r["seen"]) >= asked]
            if later:
                f |= {"outcome": True, "settled": rows[later[0]]["seen"], "how": f"New notice {later[0]}"}
            elif now > by + timedelta(hours=12) and rows.get(f["notice"], {}).get("gone"):
                f |= {"outcome": False, "settled": rows[f["notice"]]["gone"], "how": "The notice ended and no new one is listed"}
            elif now > by + timedelta(days=4):
                f |= {"void": "the list could not be read"}
        if f["outcome"] is not None or f.get("void"):
            done.append(i)
            if f["kind"] == "ban" and f["outcome"] is not None:
                w["flights"][f["country"]]["notices"][f["notice"]]["renewed"] = f["outcome"]
    return done


def learn(s, book, recs, now):
    """Keep the table of strikes growing: add a new strike, and close a case after 30 days with what the readings showed. True if it changed."""
    new = False
    if (x := struck(recs, now)) and not any(slug(c["country"]) == x[0] and now - datetime.fromisoformat(c["day"]).replace(tzinfo=timezone.utc) < timedelta(days=60) for c in s["cases"]):
        s["cases"].append({"id": f"{x[0]}-{x[1]:%Y-%m-%d}", "country": x[0].replace("-", " ").title(), "day": f"{x[1]:%Y-%m-%d}", "what": "", "back": None, "open": True, "found": "by the robot, from news titles", "src": []})
        new = True
    for c in s["cases"]:
        day = datetime.fromisoformat(c["day"]).replace(tzinfo=timezone.utc)
        if c.get("open"):
            hit = next((f for f in book.values() if f["kind"] == "back" and f["case"] == c["id"] and f["outcome"]), None)
            if hit:
                c["back"] = {"days": max(0, (when(hit["settled"]) - day).days), "what": hit["how"]}
            if hit or now - day > timedelta(days=30):
                del c["open"]
                new = True
    return new


def scores():
    """Beside the forecasts: one line per settled one, only ever added to."""
    return FILE.with_name("forecast_calibration.jsonl")


def record(book, file=None):
    """Writes down the score of every settled forecast that has none yet. Void ones get no score: nobody knows how they ended. `lead_days`: from the day it was made until it came true."""
    file = file or scores()
    have = {json.loads(x)["id"] for x in file.read_text("utf8").splitlines()} if file.exists() else set()
    new = [{"id": i, "kind": f["kind"], "asked": f["asked"], "settled": f["settled"], "p": f["p"], "outcome": f["outcome"], "brier": round((f["p"] - f["outcome"]) ** 2, 4),
            "lead_days": round((when(f["settled"]) - when(f["asked"])).total_seconds() / 86400, 2) if f["outcome"] else None} for i, f in book.items() if f["outcome"] is not None and i not in have]
    if new:
        with open(file, "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(x) + "\n" for x in new)
    return new


def calibration(file=None):
    """Does "unlikely" come true as seldom as the word says? For each word: how many, the mean chance given, and the share that came true."""
    by = {}
    file = file or scores()
    for x in file.read_text("utf8").splitlines() if file.exists() else []:
        r = json.loads(x)
        by.setdefault(scale(r["p"])[0], []).append(r)
    return [{"word": w, "n": len(by[w]), "said": round(sum(r["p"] for r in by[w]) / len(by[w]), 2), "came": round(sum(r["outcome"] for r in by[w]) / len(by[w]), 2)} for _, w in WORDS if w in by]


def score(book):
    """How good the settled forecasts were: how many, how many on the right side, and the Brier score (0 is perfect, 0.25 is a coin toss)."""
    done = [f for f in book.values() if f["outcome"] is not None]
    if not done:
        return None
    return {"n": len(done), "right": sum((f["p"] >= .5) == f["outcome"] for f in done), "brier": sum((f["p"] - f["outcome"]) ** 2 for f in done) / len(done)}
