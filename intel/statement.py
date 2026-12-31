"""What the robot can add to an official statement on the owner's desk: its words, a screenshot of its headline, and how much the news reports about that country.

The robot's own pieces never rest on a statement (owner, 31 December 2026): there it is only a claim to be tested (`brain.py`).
"""
import json
import re
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from . import collect, pieces as P
from .leads import STATES

ET = ZoneInfo("America/New_York")
FORCE_PAST = json.loads((collect.ROOT / "data" / "studies" / "force_history.json").read_text("utf8"))
COUNTRIES = sorted(FORCE_PAST["countries"], key=len, reverse=True)  # longest first, so South Sudan is not read as Sudan


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48].strip("-")


def data(rec, src):
    s = rec["signals"].get(src, {})
    return s["data"] if s.get("status") == "ok" else None


def topic(*texts):
    for t in texts:  # the headline decides before the text does
        for k, (words, _) in STATES.items():
            if re.search(rf"\b({words})\b", t.replace("South Sudan", ""), re.I):
                return k
        for c in COUNTRIES:
            if c != "United States" and re.search(rf"\b{re.escape(c)}\b", t):
                return slug(c)


def named(by):
    return by if by.startswith("The ") else f"the {by}"


def day(t):
    return f"{t.day} {t:%B %Y}"


def force_series(recs, country):
    """(time, number of news sites reporting force there), hour by hour. A country missing from a good reading had fewer than two sites."""
    old = FORCE_PAST["countries"].get(country, {})
    s = {datetime.fromisoformat(t): old.get(str(i), 0) for i, t in enumerate(FORCE_PAST["hours"])}
    for r in recs:
        if d := data(r, "force"):
            s[datetime.fromisoformat(d["until"])] = d["countries"].get(country, {}).get("n", 0)
    return sorted(s.items())


def gather(e, recs, now, S, handle):
    """Every page that has real material about the event itself. A source that fails only costs its own page. Returns (pages, credits, time)."""
    src, at = re.split(r", (?=https?:|\w+\.gov)", e["src"])[0], e.get("at", now)
    et = at.astimezone(ET)
    stamp = f"{day(et)}, {et:%I:%M %p} ET".replace(", 0", ", ")
    pages, credits = [P.cover(S, src, handle, e["chip"], e["head"], stamp)], []

    def add(what, make):
        try:
            if page := make():
                pages.append(page)
        except Exception as x:
            print("page left out:", what, type(x).__name__, x)

    def shots(a):
        """Screenshots of the page: its headline, then its first paragraphs. True if they carry the words, so no text page is needed.
        A reel shows only the headline: a page of small print cannot be read in a few seconds, so its words are typed out instead."""
        got = P.screenshot(a["url"], " ".join(re.split(r"[^\w :]", a["title"])[0].split()[:5])) or []
        for im, label in zip(got[:1] if S.reel else got, ("THE STATEMENT ITSELF", "IN ITS OWN WORDS")):
            pages.append(P.paper(S, "whitehouse.gov", handle, label, im, f"Screenshot of whitehouse.gov, {day(now)}"))
        return bool(got) and not S.reel

    def coverage():
        """How much world news reported force in that country, hour by hour."""
        c = {**{slug(c): c for c in COUNTRIES}, "gaza": "Gaza Strip"}.get(e.get("topic"))
        s = [(t, v) for t, v in force_series(recs, c) if timedelta(0) <= now - t <= timedelta(days=14)] if c else []
        if len(s) >= 150 and max(v for _, v in s) >= 4:
            credits.append("News count: GDELT Project, https://www.gdeltproject.org")
            return P.chart(S, "Data: GDELT Project", handle, "HOW MUCH THE NEWS REPORTS", f"News sites reporting armed force in {c}, per hour", s, median(v for _, v in s), "now",
                           "Counted by computer from world news. It counts reports, not events. Zero means none or only one site.", ET)

    seen = False
    for a in e.get("statements", ())[:2 if S.reel else 3]:  # a third one makes a reel too long to watch
        if a["url"] not in e["src"]:
            credits.append(f"Also: {a['by']}, {a['url']}")
        try:
            if a["url"].startswith("https://www.whitehouse.gov/") and not seen:
                seen = True
                if shots(a):
                    continue
        except Exception as x:
            print("page left out: screenshot", type(x).__name__, x)
        add("text", lambda: P.text(S, a["by"], handle, "WHAT WAS PUBLISHED", a["text"], f"Published by {named(a['by'])}, {day(datetime.fromisoformat(a['at']).astimezone(ET))}"))
    if not e.get("statements"):
        add("text", lambda: P.text(S, src, handle, e["label"], e["text"], e["note"]))
    if e.get("topic"):
        add("coverage", coverage)
    return pages, credits, stamp


def licences(e):
    by = " ".join([e["src"], *(a["by"] for a in e.get("statements", ()))])
    return (["Contains public sector information licensed under the Open Government Licence v3.0."] if "UK " in by else []) \
        + (["European Commission text: CC BY 4.0, shortened."] if "European Commission" in by else [])
