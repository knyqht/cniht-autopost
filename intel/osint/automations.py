"""What the system learns from its own readings, after every saved run. Code only: no site is read and no language model asked. A fault here is told and never costs the readings."""
import json
from datetime import timedelta

from . import anomaly, contamination, digest, episodes, lead_time, precursors, reliability, shadow, store

SIGNALS, STRIKES = store.ROOT / "data" / "signals", store.ROOT / "data" / "studies" / "strikes.json"


def before(data, past, rules, now):
    """Run ahead of storing. Returns the baseline_shift signals to keep with this run, and what they leave to remember. Once a day."""
    mem = digest.remembered(data)
    if mem.get("day") == f"{now:%Y-%m-%d}":
        return [], {}
    new, standing = contamination.update(data, past, rules, now, mem.get("shifts", []))
    return new, {"day": f"{now:%Y-%m-%d}", "shifts": standing}


def after(data, report, judged, past, events, window, registry, left):
    """Run once the readings are safe: the digest at every run, the rest once a day, the monthly ones in the first run of a month. Returns words for the log."""
    now, mem, said = report.at, digest.remembered(data), []
    line, mem2 = digest.compare(mem, now, judged, report.status, events, window, registry.baselines)
    every = {s["id"]: registry.collectors[s["collector"]]["every_minutes"] for s in registry.sources if s["enabled"]}
    line["missing"] = shadow.update(data, line, [*past, *judged], now, report.status, every, window.geo)
    if report.unverified:
        line["unverified"] = report.unverified
    line["shifts"] = [x for x in left.get("shifts", []) if x not in mem.get("shifts", [])]
    if left:
        lines = [*digest.read(data, now, 60), line]
        mem2["suspects"] = anomaly.suspects(lines)
        mem2["trust"] = reliability.trust(lines, registry, now)
        if new := episodes.update(data, [*past, *judged], titles(now), lines, now):
            said.append(f"episodes: {len(new)} new")
        line["suspect"] = sorted(set(mem2["suspects"]) - set(mem.get("suspects", {})))
        events_ = [*lead_time.strikes(STRIKES), *lead_time.gaps(lines), *explosion(window.geo, now)]
        if new := lead_time.update(data, events_, lines, now):
            said.append(f"lead times: {len(new)} new")
            precursors.update(data, lead_time.records(data))
        if mem.get("month") != f"{now:%Y-%m}":
            store.State._put(data / "lead_times_summary.json", {"month": f"{now:%Y-%m}", "classes": lead_time.spread(lead_time.records(data))}, 1)
            advice = reliability.update(data, [x for x in lines if x["at"] >= (now - timedelta(days=30)).isoformat()], registry, now)
            said.append(f"month: {len(advice)} sources should be trusted differently")
            mem2["month"] = f"{now:%Y-%m}"
    digest.write(data, now, line, mem2 | left)
    said += [f"{e['r']}: {e['grade']}" for e in line["events"] if e.get("up") and e["grade"] != "watch"]
    return said


def titles(now):
    """The live robot's readings of this month and the last: they hold who the news titles say struck whom."""
    return [json.loads(x) for p in sorted(SIGNALS.glob("2*.jsonl"))[-2:] for x in p.read_text("utf8").splitlines() if x.strip()] if SIGNALS.exists() else []


def explosion(geo, now):
    """Test sites lie outside the wide regions as a rule, so their event is placed by its coordinates."""
    from .signal import Geo
    return [e | {"region": geo.home(Geo("test site", *e["point"]))} for e in lead_time.explosions(SIGNALS, now)] if SIGNALS.exists() else []
