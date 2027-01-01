"""What is normal for each (source, signal type, place), from the robot's own stored readings. Median and MAD, never mean and standard deviation.

One value per earlier day: the median of that day's readings at a similar hour, so a busy hour of collecting does not count more. Fewer than 14 such days: nothing is said.
Which types are compared, and the smallest spread that makes sense for each, stand under [baselines] in source_registry.toml."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from statistics import median

from . import stats

LEAST, LONGEST, HOURS = 14, 60, 2  # days of history needed, days looked back, hours before and after


def key(s):
    return s.source, s.signal_type, s.geo.region


class BaselineEngine:
    def __init__(self, history, rules):
        self.rules, self.past = rules, defaultdict(dict)
        for s in history:
            if s.is_fixture:
                raise ValueError("test data cannot be history")
            self.past[key(s)][s.timestamp] = s.observed_value  # one reading seen in several runs, such as one satellite pass, counts once

    def normal(self, s):
        """Earlier days' values that can be compared with this reading."""
        days = defaultdict(list)
        for t, v in self.past[key(s)].items():
            apart = abs((t - s.timestamp).total_seconds()) / 3600 % 24
            if t.date() < s.timestamp.date() and s.timestamp - t <= timedelta(days=LONGEST) and (self.rules[s.signal_type].get("any_hour") or min(apart, 24 - apart) <= HOURS):
                days[t.date()].append(v)
        return [median(v) for _, v in sorted(days.items())]

    def judge(self, s):
        """The signal with its baseline filled in. One that brought its own z-score, or has no rule or too little history, comes back as it was."""
        if s.z_score is not None or s.signal_type not in self.rules:
            return s
        found = stats.z(s.observed_value, self.normal(s), self.rules[s.signal_type]["floor"], LEAST)
        return replace(s, **found) if found else s
