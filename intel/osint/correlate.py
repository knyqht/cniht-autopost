"""Which unusual signals belong together: same region, same 12 hours. One kind of evidence alone is never enough to go further.

Windows begin every six hours and last twelve, so two signals on either side of a boundary still meet; of overlapping windows the strongest is kept."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

THRESHOLD, FAMILIES, LENGTH, STEP, MOST = 3.0, 2, 12, 6, 10.0
# a reading with one of these may be wrong in just the way that looks unusual
DOUBTFUL = {"zero_may_be_no_coverage", "coverage_drop", "single_actor", "round_trips"}


@dataclass(frozen=True)
class Event:
    region: str
    start: datetime
    end: datetime
    score: float
    strongest: dict  # family -> its strongest signal
    claims: tuple  # what officials said about the region in that time: shown beside it, never counted
    escalate: bool
    reason: str


class CorrelationWindow:
    def __init__(self, geo, rules, dry=False):
        self.geo, self.rules, self.dry = geo, rules, dry

    def counts(self, s):
        """Evidence, clearly unusual, in a direction that matters for its type, and without a known doubt."""
        rule = self.rules.get(s.signal_type)
        return bool(rule and s.is_evidence and s.z_score is not None and abs(s.z_score) >= THRESHOLD and (s.z_score > 0 or rule.get("both")) and not DOUBTFUL & set(s.flags))

    def strength(self, s):
        return min(abs(s.z_score), MOST) * s.confidence * self.geo.weight(s.geo)  # capped, so one wild number cannot carry an event

    def events(self, signals):
        boxes, said = defaultdict(list), defaultdict(list)
        for s in signals:
            if s.is_fixture and not self.dry:
                raise ValueError("test data cannot make an event")
            if (unusual := self.counts(s)) or not s.is_evidence:
                t = s.timestamp.astimezone(timezone.utc)
                first = t.replace(hour=t.hour // STEP * STEP, minute=0, second=0, microsecond=0)
                for back in range(LENGTH // STEP):
                    (boxes if unusual else said)[self.geo.home(s.geo), first - timedelta(hours=STEP * back)].append(s)
        found = []
        for (region, start), here in boxes.items():
            best = {}
            for s in here:
                if s.family not in best or self.strength(s) > self.strength(best[s.family]):
                    best[s.family] = s
            enough = len(best) >= FAMILIES
            found.append(Event(region, start, start + timedelta(hours=LENGTH), round(sum(map(self.strength, best.values())), 2), best, tuple(said[region, start]), enough,
                               f"{len(best)} independent kinds of evidence" if enough else f"only one kind of evidence: {next(iter(best))}"))
        kept = []
        for e in sorted(found, key=lambda e: (not e.escalate, -e.score, e.start)):
            if not any(k.region == e.region and abs(k.start - e.start) < timedelta(hours=LENGTH) for k in kept):
                kept.append(e)
        return kept
