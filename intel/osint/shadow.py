"""The dog that did not bark. When an event climbs to two or more kinds of evidence: which sources normally speak about that region and say nothing now?
A record, not a signal: a signal needs the bytes it rests on, and silence has none. data/osint/missing_signals.jsonl. It tells a source that failed from one that was read and gave nothing."""
import json
from collections import defaultdict
from datetime import timedelta

from .escalation import rank

DAYS, USUAL = 14, 10  # a source is expected when it spoke on at least 10 of the last 14 days


def missing(region, past, now, status, every, geo):
    """every: source -> minutes between two readings. Slow sources get twice their own pace before they count as silent."""
    days, last = defaultdict(set), {}
    for s in past:
        if s.is_evidence and timedelta(0) <= now - s.timestamp <= timedelta(days=DAYS) and geo.home(s.geo) == region:
            days[s.source].add(s.timestamp.date())
            last[s.source] = max(s.timestamp, last.get(s.source, s.timestamp))
    out = []
    for src, d in sorted(days.items()):
        if len(d) >= USUAL and src in every and now - last[src] > max(timedelta(hours=12), timedelta(minutes=2 * every[src])):
            why = status.get(src, "")
            out.append({"source": src, "last": last[src].isoformat(timespec="minutes"), "why": "could not be read" if why.startswith("no ") else "was read and gave nothing" if why.startswith("ok") else "was not read in this run"})
    return out


def update(data, line, past, now, status, every, geo):
    flat, rows = {k: v for st in status.values() for k, v in st.items()}, []
    for e in line["events"]:
        if e.get("up") and rank(e["grade"]) >= rank("alert"):
            rows += [{"at": now.isoformat(timespec="minutes"), "region": e["r"], "grade": e["grade"]} | m for m in missing(e["r"], past, now, flat, every, geo)]
    if rows:
        with open(data / "missing_signals.jsonl", "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return rows
