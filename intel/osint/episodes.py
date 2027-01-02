"""What happened where, day by day: data/osint/episodes.jsonl, one line for each (day, region, kind of incident, who, against whom). The mind asks it for earlier episodes like the one it thinks about.

A small table in place of a graph database: what links two rows is that they share a region, a kind or a state, and that link fades with time (HALF). Who and against whom are states, and only where the robot's own
count of news titles names them (`deeds` in intel/leads.py). GDELT's guess at them is never read. No person, unit, ship or aircraft has a place here.
Every row can be made again from data/osint/ and data/signals/, and none is ever changed. It is memory: it may guide a question and weighs nothing as evidence."""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from ..leads import STATES

HALF, LOOK_BACK, LEAST_SITES = 14, 3, 3  # days after which a link counts half; days looked at again in case readings came late; sites that must say it, as in forecast.MIN_SITES
KEY = ("day", "region", "kind", "actor", "target")


def rows(day, signals, recs, lines):
    """Everything one day (a date, in UTC) leaves behind."""
    out, most, said, linked = [], defaultdict(int), defaultdict(int), {}
    for s in signals:
        if s.signal_type == "conflict_reports" and s.timestamp.astimezone(timezone.utc).date() == day and "machine_translated" not in s.flags:
            for k, n in s.attributes.get("kinds", {}).items():
                most[s.geo.region, k] = max(most[s.geo.region, k], n)  # the looks overlap, so they are never added up
    for r in recs:
        d = r["signals"].get("leads", {})
        if d.get("status") == "ok" and datetime.fromisoformat(r["at"]).astimezone(timezone.utc).date() == day:
            for k, n in d["data"]["deeds"].items():
                said[k] = max(said[k], n)
    for x in lines:
        for e in x.get("events", []):
            if e["from"][:10] == day.isoformat() and len(set(e["f"]) - {"claim"}) > 1:
                linked[e["r"]] = sorted(set(e["f"]) | set(linked.get(e["r"], [])))
    row = lambda region, kind, source, actor="", target="", **k: out.append({"day": day.isoformat(), "region": region, "kind": kind, "actor": actor, "target": target, "source": source} | k)
    for (region, k), n in sorted(most.items()):
        row(region, k, "gdelt", stories=n)
    for k, n in sorted(said.items()):
        a, b = k.split(">")
        if n >= LEAST_SITES and (a if b == "us" else b) in STATES:
            row(STATES[a if b == "us" else b][1], "strike_in_titles", "news titles", a, b, sites=n)
    for region, families in sorted(linked.items()):
        row(region, "linked_readings", "correlate", families=families)
    return out


def load(data):
    p = data / "episodes.jsonl"
    return [json.loads(x) for x in p.read_text("utf8").splitlines() if x.strip()] if p.exists() else []


def update(data, signals, recs, lines, now):
    """Adds the rows of the last days that are over. A row that is there stays as it is."""
    have, today = {tuple(r[k] for k in KEY) for r in load(data)}, now.astimezone(timezone.utc).date()
    new = [r for i in range(LOOK_BACK, 0, -1) for r in rows(today - timedelta(days=i), signals, recs, lines) if tuple(r[k] for k in KEY) not in have]
    if new:
        with open(data / "episodes.jsonl", "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in new)
    return new


def prior(table, region, now, most=6):
    """Earlier episodes in a region, those with the strongest link first: [{"kind", "actor", "target", "days", "last", "link"}]. Only days before `now`, so the past can be thought through again."""
    today, groups = now.astimezone(timezone.utc).date(), defaultdict(list)
    for r in table:
        if r["region"] == region and (d := date.fromisoformat(r["day"])) < today:
            groups[r["kind"], r["actor"], r["target"]].append(d)
    out = [{"kind": k, "actor": a, "target": b, "days": len(set(d)), "last": max(d).isoformat(), "link": round(sum(.5 ** ((today - x).days / HALF) for x in set(d)), 2)} for (k, a, b), d in groups.items()]
    return sorted(out, key=lambda x: (-x["link"], x["kind"], x["actor"]))[:most]
