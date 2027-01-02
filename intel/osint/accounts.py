"""The owner's list of X accounts, data/accounts.json. No paid interface and no scraping: this file checks the list, rotates through it and verifies that the accounts exist.
Nothing in the collecting reads it yet. What such an account says would be a claim like any other, never evidence.

python -m intel.osint.accounts             check the list and show whose turn it is today
python -m intel.osint.accounts --resolve   also ask X's official embed service whether each account still exists

One entry: {"handle": "CENTCOM", "entity": "US Central Command", "kind": "official", "why": "first word on US strikes in the Middle East", "regions": ["Middle East"],
"added": "2027-01-02", "review_by": "2027-02-02"}. Only institutions and journalists or analysts who publish under their name as their work: never a private person."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone

from .config import PriorityGeo
from .net import FetchError, Fetcher
from .store import ROOT

PATH = ROOT / "data" / "accounts.json"
KINDS = {"official", "media", "analyst", "institute"}
HANDLE = re.compile(r"[A-Za-z0-9_]{1,15}")
FIELDS = ("handle", "entity", "kind", "why", "regions", "added", "review_by")
LONGEST, MOST = 62, 200  # days an entry stands without a new look (the owner goes through the list monthly), entries


def faults(accounts, geo=None):
    """Everything wrong at once, in words."""
    geo = geo or PriorityGeo()
    if not isinstance(accounts, list):
        return ["accounts is no list"]
    out = [f"{h}: listed {n} times" for h, n in Counter(str(a.get("handle", "")).lower() for a in accounts).items() if n > 1]
    if len(accounts) > MOST:
        out.append(f"{len(accounts)} accounts, at most {MOST}")
    for a in accounts:
        name = a.get("handle") or "an entry without a handle"
        if lacking := [f for f in FIELDS if not a.get(f)]:
            out.append(f"{name}: lacks {', '.join(lacking)}")
            continue
        if not HANDLE.fullmatch(a["handle"]):
            out.append(f"{name}: no valid handle (without @, at most 15 letters, digits or _)")
        if a["kind"] not in KINDS:
            out.append(f"{name}: kind must be one of {', '.join(sorted(KINDS))}")
        if unknown := [r for r in a["regions"] if r != "Worldwide" and r not in geo.regions]:
            out.append(f"{name}: unknown region {', '.join(unknown)}")
        try:
            first, last = date.fromisoformat(a["added"]), date.fromisoformat(a["review_by"])
            if not 0 < (last - first).days <= LONGEST:
                out.append(f"{name}: review_by must be 1 to {LONGEST} days after added")
        except ValueError:
            out.append(f"{name}: a date is not written YYYY-MM-DD")
    return out


def load(path=PATH):
    accounts = json.loads(path.read_text("utf8"))["accounts"]
    if wrong := faults(accounts):
        raise ValueError("accounts.json: " + "; ".join(wrong))
    return accounts


def current(accounts, today):
    """Those whose review date has not passed. One nobody looked at again drops out by itself."""
    return [a for a in accounts if date.fromisoformat(a["review_by"]) >= today]


def rotate(accounts, today, most=20):
    """The ones whose turn it is today: every account comes up before any comes up twice."""
    ring = sorted(current(accounts, today), key=lambda a: a["handle"].lower())
    if len(ring) <= most:
        return ring
    start = today.toordinal() * most % len(ring)
    return (ring + ring)[start:start + most]


def resolve(accounts, fetch):
    """{handle: "exists", "gone" or "not known: why"}, from X's own embed service, which needs no key."""
    out = {}
    for a in accounts:
        try:
            r = fetch.get("https://publish.twitter.com/oembed", {"url": f"https://twitter.com/{a['handle']}", "omit_script": 1})
            out[a["handle"]] = "exists" if f"/{a['handle']}".lower() in r.text.lower() else "not known: the answer does not name it"
        except FetchError as e:
            out[a["handle"]] = "gone" if "HTTP 404" in str(e) else f"not known: {e}"
    return out


def main(argv=None):
    argv, now = sys.argv[1:] if argv is None else argv, datetime.now(timezone.utc)
    try:
        accounts = load()
    except ValueError as e:
        print(e)
        return 1
    today = rotate(accounts, now.date())
    print(f"{len(accounts)} accounts, {len(accounts) - len(current(accounts, now.date()))} past their review date. Today: {', '.join(a['handle'] for a in today) or 'none'}")
    if "--resolve" in argv:
        for h, what in resolve(accounts, Fetcher("accounts", "1.0", now=now)).items():
            print(f"{h:16} {what}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
