"""The ledger of incidents: data/incidents.jsonl, one line for each incident that somebody other than this robot has verified. Forecasts are settled against it (intel/forecast.py) and base rates are counted from it
(patterns.py). Lines are only ever added, and a line that is there is never written again. What a government says is no proof here, and what nobody has verified may stand in it only as `unconfirmed`.

id               region, day, kind, place and sides in one name
date             the day it happened          region  as in priority_geo.toml          type  one of incidents.KINDS
actors           states and armed organisations of the lists below, never anybody else. Empty: the record names nobody who is on them
by               optional: the side that struck, when the record shows that only the other side lost people
location_geo     the name of a state, or [lat, lon] of something at least a week old
sources          [{source, url, verified, sha256, ids, quote}]. url without a key; sha256 of the reply; ids: numbers of the records there
verification     confirmed, likely or unconfirmed
first_signal_ts  the first reading of ours that became unusual there in the two weeks before, null when nothing was read then or nothing did
settled_at       when this ledger took it up. Whoever looks back to an earlier moment does not see it
notes            what is uncertain about it

data/incidents_covered.jsonl says which months of a source were read to their end. Only there does "no incident" mean that there was none; anywhere else it is unknown.
The only writer is osint.yml. So far only the Uppsala programme feeds it, once its key is there."""
import json
import re
import tomllib
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..leads import STATES
from . import incidents, store
from .config import PriorityGeo, Registry
from .signal import IDENTITIES, Geo, _keys

ALIAS = {"united-states": "us", "united-states-of-america": "us", "bosnia-herzegovina": "bosnia-and-herzegovina", "burma": "myanmar", "vietnam": "viet-nam", "congo": "republic-of-the-congo", "ivory-coast": "cote-d-ivoire"}
GROUPS = {"hamas": "hamas", "hezbollah": "hezbollah", "ansarallah": "houthis", "houthis": "houthis", "is": "islamic-state", "islamic-state": "islamic-state", "taleban": "taliban", "taliban": "taliban", "irgc": "irgc",
          "al-shabaab": "al-shabaab", "al-qaida": "al-qaida", "aqap": "aqap", "rsf": "rsf", "m23": "m23", "jnim": "jnim", "pij": "pij", "boko-haram": "boko-haram"}  # as the Uppsala programme writes them: what they are called here
FIELDS = {"id", "date", "region", "actors", "by", "type", "location_geo", "sources", "verification", "first_signal_ts", "settled_at", "notes"}
PROOF = {"source", "url", "verified", "sha256", "ids", "quote"}
SURE = ("confirmed", "likely")
OLD, BEFORE, LEAST = timedelta(days=7), timedelta(days=14), 12  # age of an incident before a point on the map is kept; how far back its first signal is looked for; half months needed for a base rate


def plain(name):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("-")


NATIONS = {ALIAS.get(n, n) for n in (plain(x) for x in tomllib.loads(Path(__file__).with_name("national_blocks.toml").read_text("utf8"))["national_blocks"])} | {*STATES, "kosovo"}
ACTORS = NATIONS | set(GROUPS.values())


def state(name):
    """The short name of a state as the ledger writes it, or None. "Yemen (North Yemen)" is yemen."""
    n = plain(re.sub(r"\(.*?\)", "", name or ""))
    return n if (n := ALIAS.get(n, n)) in NATIONS else None


def side(name):
    """A side of a conflict as the Uppsala programme names it: a state, an organisation of the list, or None. Many of its names are "Forces of" somebody, and a person has no place here."""
    m = re.fullmatch(r"Government of (.+)", name or "")
    return state(m[1]) if m else GROUPS.get(plain(name or ""))


# ---------------------------------------------------------------- what may stand in it

def _time(t):
    try:
        return t if (t := datetime.fromisoformat(t)).tzinfo else None
    except (TypeError, ValueError):
        return None


def _day(d):
    try:
        return date.fromisoformat(d)
    except (TypeError, ValueError):
        return None


def claimants():
    """Sources that only pass on what officials say: whatever they print, it is a claim."""
    from .collectors import ALL
    return {s["id"] for s in Registry(env={}).sources if ALL[s["collector"]].family == "claim"}


def faults(r, geo=None, claims=None):
    """Everything that speaks against one row, in words that never repeat what stood in it: the log is public."""
    from .gate import SHAPES  # here, because gate.py reads the modules that read this one
    geo, claims = geo or PriorityGeo(), claimants() if claims is None else claims
    if not isinstance(r, dict):
        return ["it is no row"]
    out = [f"{k} is missing" for k in ("id", "date", "region", "type", "sources", "verification", "settled_at") if not r.get(k)] + ["actors is missing"] * ("actors" not in r)
    if set(r) - FIELDS or _keys(r) & IDENTITIES:
        out.append("a field that has no place here")
    day, at = _day(r.get("date")), _time(r.get("settled_at"))
    if not day or not at or day > at.astimezone(timezone.utc).date():
        out.append("its day is no day, or lies in the future")
    if any(not isinstance(r.get(k), str) or r[k] not in known for k, known in (("region", geo.regions), ("type", incidents.KINDS), ("verification", (*SURE, "unconfirmed")))):
        out.append("an unknown region, type or verification")
    who = r.get("actors")
    if not isinstance(who, list) or any(not isinstance(a, str) or a not in ACTORS for a in who) or r.get("by") is not None and r["by"] not in who:
        out.append("an actor that is no state and no organisation on the public list")
    src = r.get("sources")
    if not isinstance(src, list) or not all(isinstance(s, dict) and set(s) <= PROOF and s.get("source") and str(s.get("url", "")).startswith("https://") and isinstance(s.get("verified"), bool) for s in src):
        out.append("a source without a name, a safe address or a word on whether it was verified")
    elif any(s["verified"] and s["source"] in claims for s in src):
        out.append("a claim is passed off as verified")
    elif r.get("verification") in SURE and not any(s["verified"] for s in src):
        out.append("no verified source")
    where = r.get("location_geo")
    if isinstance(where, (list, tuple)):
        if len(where) != 2 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in where) or not (abs(where[0]) <= 90 and abs(where[1]) <= 180) or day and at and at.date() - day < OLD:
            out.append("a position that is none, or too new to be kept")
    elif where is not None and (not isinstance(where, str) or where not in NATIONS):
        out.append("a place that is no state")
    if r.get("first_signal_ts") is not None and not _time(r["first_signal_ts"]):
        out.append("its first signal has no time")
    words = [r.get("notes") or "", *(s.get("quote") or "" for s in src if isinstance(s, dict))] if isinstance(src, list) else []
    if any(not isinstance(t, str) or len(t) > 200 or SHAPES.search(t) for t in [*words, str(r.get("id"))]):
        out.append("words that are too long or name a ship or a flight")
    return out


def verify_incident(r, geo=None, claims=None):
    """The row, or ValueError with every reason why it cannot stand."""
    if bad := faults(r, geo, claims):
        raise ValueError("; ".join(bad))
    return r


# ---------------------------------------------------------------- reading and writing

def file(data=store.DATA):
    return (store.ROOT / "data" if data == store.DATA else data) / "incidents.jsonl"


def _lines(path):
    return [json.loads(x) for x in path.read_text("utf8").splitlines() if x.strip()] if path.exists() else []


def _add(path, rows):
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)


def load(path=None, before=None):
    """(the incidents, the months that are complete) as they were known at `before`."""
    path = path or file()
    known = lambda t: before is None or datetime.fromisoformat(t) <= before
    return [r for r in _lines(path) if known(r["settled_at"])], [c for c in _lines(path.with_name("incidents_covered.jsonl")) if known(c["read_at"])]


def add(rows, now, path=None, covered=(), lines=()):
    """Takes up what is new and sound: (the rows added, {why: how many were refused}). `covered`: (source, month) that these rows make complete. `lines`: the digest, for the first signal."""
    path, geo, claims, why, new = path or file(), PriorityGeo(), claimants(), Counter(), []
    at, (old, months) = now.isoformat(timespec="seconds"), load(path)
    have, done = {r["id"] for r in old}, {(c["source"], c["month"]) for c in months}
    for r in rows:
        r = {"settled_at": at} | r
        if bad := faults(r, geo, claims):
            why.update(bad)
        elif r["id"] not in have:
            have.add(r["id"])
            new.append(r if "first_signal_ts" in r else r | {"first_signal_ts": first_signal(r["region"], r["date"], lines)})
    _add(path, new)
    _add(path.with_name("incidents_covered.jsonl"), [{"source": s, "month": m, "read_at": at} for s, m in covered if (s, m) not in done])  # last: a month counts as complete only when its rows are safe
    return new, dict(why)


def first_signal(region, day, lines):
    """When the first reading without a doubt became unusual there, from two weeks before that day to its end. None: nothing did, or nothing was read then."""
    day = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    return min((t for x in lines for u in x.get("unusual", []) if u["r"] == region and not u.get("d") and day - BEFORE <= datetime.fromisoformat(t := u["at"]) < day + timedelta(days=1)), default=None)


# ---------------------------------------------------------------- the Uppsala programme

def recorded(events, proof, geo):
    """Rows from its events of one month: one for each day, state, kind and pair of sides, with the number of events. An event without a known day or place is left out; names that are not on the lists are never taken over."""
    groups = defaultdict(list)
    for e in events:
        if not (e.get("date_start") and int(e.get("date_prec") or 9) <= 2 and int(e.get("where_prec") or 9) <= 5):  # the day is known to within a week, the place to within a province
            continue
        land = state(e.get("country"))
        region = STATES[land][1] if land in STATES else geo.home(Geo("elsewhere", float(e["latitude"]), float(e["longitude"])))  # a state counts where the forecasts about it look
        if region not in geo.regions:
            continue
        a, b, dead = side(e.get("side_a")), side(e.get("side_b")), {k: int(e.get(k) or 0) for k in ("deaths_a", "deaths_b")}
        by = (b if dead["deaths_a"] else a) if a and b and bool(dead["deaths_a"]) != bool(dead["deaths_b"]) else None  # only one side lost people, so the other struck
        kind = incidents.recorded(int(e.get("type_of_violence") or 0), e.get("source_headline") or e.get("source_article") or "", int(e.get("best") or 0))
        groups[region, e["date_start"][:10], kind, land or "", tuple(sorted({a, b} - {None})), by].append(e)
    out = []
    for (region, day, kind, land, actors, by), es in sorted(groups.items(), key=lambda x: str(x[0])):
        clear = any(e.get("code_status") == "Clear" and str(e.get("event_clarity")) == "1" and str(e.get("date_prec")) == "1" for e in es)
        out.append({"id": "-".join(filter(None, (plain(region), day, plain(kind), land, *actors, by and f"by-{by}"))), "date": day, "region": region, "actors": list(actors)} | ({"by": by} if by else {}) |
                   {"type": kind, "location_geo": land or None, "verification": "confirmed" if clear else "likely", "notes": f"{len(es)} events. The kind is read from the titles of the reports it was coded from.",
                    "sources": [{"source": "ucdp", "url": proof.url, "verified": True, "sha256": proof.payload_sha256, "ids": [e["id"] for e in es if isinstance(e.get("id"), int)][:5]}]})
    return out


# ---------------------------------------------------------------- how often

def base_rate(known, kinds, region, at=None):
    """How often there was at least one incident of these kinds in a region in half a month, about as long as the longest forecast and expectation run: {"rate", "yes", "of"}, over the months that were read to their end.
    "unknown" with fewer than LEAST half months. A month nobody has read is no month without incidents. `known`: what `load` gives; `at`: leaves out what was taken up later."""
    rows, covered = known
    seen = lambda t: at is None or datetime.fromisoformat(t) <= at
    months = {c["month"] for c in covered if seen(c["read_at"])}
    if 2 * len(months) < LEAST:
        return "unknown"
    half = lambda d: (d[:7], d[8:] > "15")
    hit = {half(r["date"]) for r in rows if r["region"] == region and r["type"] in kinds and r["verification"] in SURE and r["date"][:7] in months and seen(r["settled_at"])}
    return {"rate": round(len(hit) / (2 * len(months)), 2), "yes": len(hit), "of": 2 * len(months)}
