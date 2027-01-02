"""Between reading and linking: can this signal stand as it is? Code only. A signal that fails is kept, marked `unverified` (one of DOUBTFUL in correlate.py, so it is shown beside an event and never counted),
and the run says why. It is never dropped: what could not be checked is not the same as nothing.

Already made sure elsewhere, and so not done twice: a signal without a complete proof cannot be built at all (signal.py); copies of one story are put together where they are read (collectors/reports.py);
and whether a second, independent kind of evidence agrees is what linking asks (correlate.py)."""
import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import timedelta

FLAG = "unverified"
LATE = 3  # hours after the fact within which a source is read, unless its `latency_hours` in the registry says otherwise

EMPTY = 64  # bytes: an answer as short as this, such as [], is the same everywhere and shows nothing about where it came from


def faults(s, src, geo, now):
    """Everything that speaks against one signal, in words."""
    out = []
    if src is None:
        return ["its source is not in the registry"]
    if src["enabled"] and re.search("NOT READ|NOT ALLOWED", src["terms"]):  # one that is off is only ever read from the fixtures
        out.append("the terms of its source do not allow it")
    if any(not p.size or not p.url.startswith("https://") for p in s.provenance):
        out.append("a proof is empty or has no safe address")
    if s.timestamp - now > timedelta(hours=1):
        out.append("it lies in the future")
    if now - s.timestamp > timedelta(hours=src.get("latency_hours", LATE)):
        out.append("it is older than this source ever should be")
    box = geo.regions.get(s.geo.region)
    if s.geo.lat is not None and ((s.geo.lat, s.geo.lon) == (0, 0) or box and not (box[0] <= s.geo.lat <= box[2] and box[1] <= s.geo.lon <= box[3])):
        out.append("its place cannot be right")
    return out


def check(signals, registry, geo, now):
    """(the signals, those that failed marked; {source: {why: how many}})."""
    src, families, seen, why = {s["id"]: s for s in registry.sources}, defaultdict(set), defaultdict(set), defaultdict(Counter)
    for s in signals:
        seen[s.source, s.signal_type, s.geo.region, s.timestamp].add(s.observed_value)
        for p in s.provenance:
            if p.size > EMPTY:
                families[p.payload_sha256].add(s.family)
    out = []
    for s in signals:
        bad = faults(s, src.get(s.source), geo, now)
        if s.is_evidence and any(len(families.get(p.payload_sha256, set()) - {"claim"}) > 1 for p in s.provenance):
            bad.append("the same bytes were counted as two kinds of evidence")
        if s.is_evidence and len(seen[s.source, s.signal_type, s.geo.region, s.timestamp]) > 1 and s.source != "eurepoc":  # that list has one row for each pair of states
            bad.append("the source gave two values for one thing")
        if bad:
            for x in bad:
                why[s.source][x] += 1
            s = replace(s, flags=(*s.flags, FLAG))
        out.append(s)
    return out, {k: dict(v) for k, v in why.items()}
