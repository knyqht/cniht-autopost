"""Which unusual signals belong together: same region, same 12 hours. One kind of evidence alone is never enough to go further.

Windows begin every six hours and last twelve, so two signals on either side of a boundary still meet; of overlapping windows the strongest is kept."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .escalation import grade

THRESHOLD, FAMILIES, LENGTH, STEP, MOST = 3.0, 2, 12, 6, 10.0
LEAST_TRUST = .2  # confidence x how well the source works now: below this a reading is shown and not counted
BACK, FARTHEST = timedelta(hours=18), timedelta(days=10)  # how far back earlier readings are looked at, and the most when one came late
# a reading with one of these may be wrong in just the way that looks unusual
DOUBTFUL = {"zero_may_be_no_coverage", "coverage_drop", "single_actor", "round_trips", "actor_unknown", "gap_is_not_proof_of_switching_off",
            "season_shadow_or_haze_possible", "machine_translated", "fire_or_flare_possible", "speckle_or_wind_possible", "single_provider_outage_possible", "small_boats_need_not_send",
            "unverified", "few_separate_reports"}
# "at_least" is not among them: such a count can only be too low, so when it is unusually high the truth is at least as unusual


STATEMENTS = {"official_claim", "exercise_announcement"}  # claims in words, shown beside an event. Counts of sanctions or contracts are claims too, but a 0 among them says nothing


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
    doubted: tuple = ()  # unusual readings with a known doubt: shown beside it like claims, never counted
    grade: str = "watch"  # how far it has come, see escalation.py


class CorrelationWindow:
    def __init__(self, geo, rules, dry=False, trust=None):
        """trust: {source: 0 to 1}, how well a source works of late (reliability.trust). One that is not named works as it should."""
        self.geo, self.rules, self.dry, self.trust = geo, rules, dry, trust or {}

    def unusual(self, s):
        """Evidence, clearly unusual, in a direction that matters for its type."""
        rule = self.rules.get(s.signal_type)
        return bool(rule and s.is_evidence and s.z_score is not None and abs(s.z_score) >= THRESHOLD and (s.z_score > 0 or rule.get("both")))

    def counts(self, s):
        """Unusual, without a known doubt, and from a source that can be trusted enough."""
        return self.unusual(s) and not DOUBTFUL & set(s.flags) and self.weight(s) >= LEAST_TRUST

    def weight(self, s):
        return s.confidence * self.trust.get(s.source, 1)

    def strength(self, s):
        return min(abs(s.z_score), MOST) * self.weight(s) * self.geo.weight(s.geo)  # capped, so one wild number cannot carry an event

    def back(self, new, now):
        """How far back the earlier readings have to go. A reading belongs to the time it is about, so one that comes late must meet what was read at that time, not only what is read now."""
        return min(FARTHEST, max([BACK, *(now - s.timestamp + BACK for s in new if self.counts(s))]))

    def events(self, signals):
        boxes, said, doubts = defaultdict(list), defaultdict(dict), defaultdict(dict)  # the last two by what they are, because one thing is read again at every run
        for s in signals:
            if s.is_fixture and not self.dry:
                raise ValueError("test data cannot make an event")
            if self.unusual(s) or s.signal_type in STATEMENTS:
                t = s.timestamp.astimezone(timezone.utc)
                first = t.replace(hour=t.hour // STEP * STEP, minute=0, second=0, microsecond=0)
                for back in range(LENGTH // STEP):
                    box = self.geo.home(s.geo), first - timedelta(hours=STEP * back)
                    if s.signal_type in STATEMENTS:
                        said[box][s.attributes.get("link") or id(s)] = s
                    elif self.counts(s):
                        boxes[box].append(s)
                    else:
                        doubts[box][s.source, s.signal_type, s.geo.region, s.timestamp] = s
        found = []
        for (region, start), here in boxes.items():
            best = {}
            for s in here:
                if s.family not in best or self.strength(s) > self.strength(best[s.family]):
                    best[s.family] = s
            enough = len(best) >= FAMILIES
            found.append(Event(region, start, start + timedelta(hours=LENGTH), round(sum(map(self.strength, best.values())), 2), best, tuple(said[region, start].values()), enough,
                               f"{len(best)} independent kinds of evidence" if enough else f"only one kind of evidence: {next(iter(best))}", tuple(doubts[region, start].values()), grade(best, here, said[region, start])))
        kept = []
        for e in sorted(found, key=lambda e: (not e.escalate, -e.score, e.start)):
            if not any(k.region == e.region and abs(k.start - e.start) < timedelta(hours=LENGTH) for k in kept):
                kept.append(e)
        return kept
