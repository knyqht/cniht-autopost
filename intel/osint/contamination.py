"""Has "normal" itself moved? A crisis that lasts pulls the baseline up after it until it no longer looks unusual. Once a day the middle of the last 14 days is held against that of 60.
A new shift becomes a `baseline_shift` signal (never evidence of an event: it has no rule under [baselines]) and a line in data/osint/baseline_alerts.jsonl."""
import json
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from statistics import median

from . import stats

SHORT, LONG, LEAST, LIMIT = 14, 60, 30, 2  # days, days, days of history needed, spreads apart


def shifts(past, rules, now):
    """{(source, type, region): (signal to copy the origin from, 14-day median, 60-day median, spreads apart)}"""
    days, newest = defaultdict(lambda: defaultdict(list)), {}
    for s in past:
        if s.signal_type in rules and s.is_evidence and now - s.timestamp <= timedelta(days=LONG):
            k = s.source, s.signal_type, s.geo.region
            days[k][s.timestamp.date()].append(s.observed_value)
            if k not in newest or s.timestamp > newest[k].timestamp:
                newest[k] = s
    out = {}
    for k, by in days.items():
        each = [(d, median(v)) for d, v in sorted(by.items())]
        late = [v for d, v in each if d > (now - timedelta(days=SHORT)).date()]
        if len(each) < LEAST or len(late) < SHORT // 2:
            continue
        m, spread = stats.robust([v for _, v in each], rules[k[1]]["floor"])
        if abs(gap := (median(late) - m) / spread) > LIMIT:
            out[k] = newest[k], median(late), m, round(gap, 2)
    return out


def update(data, past, rules, now, known):
    """(new signals, the names of all shifts that stand now). Each is told once, and again only after it was gone."""
    found = shifts(past, rules, now)
    new = {k: v for k, v in found.items() if "|".join(k) not in known}
    if new:
        with open(data / "baseline_alerts.jsonl", "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps({"at": now.isoformat(timespec="minutes"), "source": k[0], "signal_type": k[1], "region": k[2], "last_14_days": late, "last_60_days": m, "spreads_apart": gap}, ensure_ascii=False) + "\n"
                         for k, (_, late, m, gap) in new.items())
    out = [replace(s, signal_type="baseline_shift", timestamp=now, observed_value=gap, baseline_value=None, z_score=None, direction="unknown", unit="spreads apart", flags=(),
                   attributes={"of": s.signal_type, "last_14_days": late, "last_60_days": m}) for s, late, m, gap in new.values()]
    return out, sorted("|".join(k) for k in found)
