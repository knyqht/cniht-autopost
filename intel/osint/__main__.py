"""python -m intel.osint [--dry-run] [--only NAME ...] [--save] [--quiet] [--unmatched] | --list | --replay [DAYS] | --health | --digest [DAYS] | --lead-times"""
import argparse
import json
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from . import automations, digest, ledger, lead_time, store, terms, verify
from .baseline import LONGEST, BaselineEngine
from .config import PriorityGeo, Registry
from .correlate import CorrelationWindow
from .net import Fetcher
from .runner import Memory, run


def options(argv):
    a = argparse.ArgumentParser(prog="python -m intel.osint")
    a.add_argument("--dry-run", action="store_true", help="test files only: no network, no keys")
    a.add_argument("--only", nargs="+", metavar="NAME", help="these collectors, whether due or not")
    a.add_argument("--save", action="store_true", help="add the signals to data/osint/")
    a.add_argument("--quiet", action="store_true", help="only what failed, what is new and what is linked")
    a.add_argument("--unmatched", action="store_true", help="also the market titles that fit no word list")
    a.add_argument("--list", action="store_true", help="every source and whether it is on")
    a.add_argument("--replay", nargs="?", type=int, const=1, metavar="DAYS", help="judge and link the stored signals of the last days again: no network, nothing saved")
    a.add_argument("--health", action="store_true", help="a phone alert if the collecting has stopped or a source fell silent")
    a.add_argument("--digest", nargs="?", type=int, const=1, metavar="DAYS", help="what changed in the last days, from data/osint/digest/")
    a.add_argument("--lead-times", action="store_true", help="how long before events each kind of evidence became unusual")
    o = a.parse_args(argv)
    if o.replay is not None and (o.dry_run or o.save or o.only):
        a.error("--replay only reads what is stored")
    return o


def show_sources():
    try:
        reg = Registry()
    except (ValueError, KeyError) as e:  # a broken file is just what this is used to find
        print(f"The settings are broken. {e}" if isinstance(e, ValueError) else f"The settings are broken. source_registry.toml lacks {e}")
        return 1
    advice = store._json(store.DATA / "source_reliability.json").get("sources", {})
    for s in reg.sources:
        new = advice.get(s["id"], {}).get("recommended")
        print(f"{s['collector']:20} {s['id']:24} {reg.state(s):40} {s['terms']}{f'  (trust {s['reliability']}, recommended {new})' if new not in (None, s['reliability']) else ''}")
    for name, why in reg.gone.items():
        print(f"{'-':20} {name:24} {'gone':40} {why}")
    for name, why in reg.refused.items():
        print(f"{'-':20} {name:24} {'not built':40} {why}")
    return 0


def gates(registry):
    """The sources that switch themselves on, and what each would do at the next real run."""
    for s in registry.sources:
        if s.get("probe"):
            on = registry.state(s)
            print(f"gate {s['id']}: {'would be read, after one test call' if on == 'on' else 'stays off, ' + ('terms_confirmed is false' if on == 'off' else on)}")


def remember(r, folder, state, had):
    """The incidents of this run into the ledger. If that fails their months are read again at the next run, because a month that was read and not kept would pass for one without incidents."""
    try:
        new, refused = ledger.add(r.incidents, r.at, ledger.file(folder), r.covered, digest.read(folder, r.at, 120))
        print(f"ledger: {len(new)} new" + "".join(f"; {n} refused, {x}" for x, n in refused.items()))
    except Exception as e:
        state.note("ucdp", had)
        print("the ledger broke:", type(e).__name__)


def watch(now, folder):
    """One alert for each new fault, not one at every run. What was told stands in warned.json until the fault is gone."""
    from autopost.__main__ import notify
    on = [s for s in Registry().sources if s["enabled"]]
    found, told = store.health(now, {s["id"] for s in on}, folder, {s["id"] for s in on if s.get("probe")}), store._json(folder / "warned.json").get("told", [])
    print("\n".join(found.values()) or "all is well")
    if new := [v for k, v in found.items() if k not in told]:
        notify("Intel: the collecting has a fault", "\n".join(new), "warning")
    if sorted(found) != told:
        store.State._put(folder / "warned.json", {"told": sorted(found)})
    return 0


def line(s):
    z = "no baseline" if s.z_score is None else f"z {s.z_score:+.1f} (normal {s.baseline_value:g})"
    return f"{s.family:10} {s.signal_type:24} {s.geo.region:28} {s.observed_value:>10.4g} {s.unit:16} {z:28} conf {s.confidence:.2f}  {s.provenance_hash[:10]}  {' '.join(s.flags)}"


def linked(signals, window):
    events = window.events(signals)
    for e in events:
        doubt = f"; doubtful: {', '.join(s.signal_type for s in e.doubted)}" if e.doubted else ""
        print(f"{'EVENT' if e.escalate else 'alone'}  {e.region}, {e.start:%d %b %H:%M} to {e.end:%d %b %H:%M} UTC, score {e.score}, grade {e.grade}: {e.reason} "
              f"({', '.join(s.signal_type for s in e.strongest.values())}); {len(e.claims)} official claims{doubt}")
    return events


def replay(days, quiet, folder):
    """The stored signals of the last days, counted from the newest one, judged against what came before each of them."""
    past, geo, rules = store.load(folder), PriorityGeo(), Registry().baselines
    if not past:
        print("nothing is stored yet")
        return 0
    last, engine = max(s.timestamp for s in past), BaselineEngine(past, rules)
    judged = [engine.judge(s) for s in past if last - s.timestamp <= timedelta(days=days)]
    for s in [] if quiet else sorted((s for s in judged if s.z_score is not None), key=lambda s: -geo.weight(s.geo) * abs(s.z_score)):
        print(f"{s.timestamp:%d %b %H:%M} {line(s)}")
    print(f"replayed {len(judged)} signals up to {last:%d %b %Y %H:%M} UTC, {sum(s.z_score is not None for s in judged)} with a known normal")
    linked(judged, CorrelationWindow(geo, rules))
    return 0


def main(argv=None, folder=store.DATA):
    o, now = options(argv), datetime.now(timezone.utc)
    if o.list:
        return show_sources()
    if o.health:
        return watch(now, folder)
    if o.replay is not None:
        return replay(o.replay, o.quiet, folder)
    if o.digest is not None:
        for x in digest.read(folder, now, o.digest):
            print(x.pop("at"), *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in x.items() if k != "ok"), sep="\n    ")
        return 0
    if o.lead_times:
        print(json.dumps(lead_time.spread(lead_time.records(folder)), indent=1))
        return 0
    state, geo, registry = Memory() if o.dry_run else store.State(public=folder / "state.json"), PriorityGeo(), Registry()
    rules, left_over = registry.baselines, {} if o.dry_run else digest.remembered(folder)
    window = CorrelationWindow(geo, rules, o.dry_run, left_over.get("trust"))
    had = state.recall("ucdp")
    r = run(o.only, o.dry_run, state=state)
    if o.dry_run:
        gates(registry)
    r.signals, r.unverified = verify.check(r.signals, registry, geo, r.at)
    past = [] if o.dry_run else store.load(folder, r.at - timedelta(days=LONGEST + 1))
    engine = BaselineEngine(past, rules)
    suspect = left_over.get("suspects", {})
    mark = lambda s: replace(s, flags=(*s.flags, "source_anomaly")) if s.source in suspect else s
    judged = [mark(engine.judge(s)) for s in r.signals]
    for s in [] if o.quiet else sorted(judged, key=lambda s: -geo.weight(s.geo) * abs(s.z_score or 0)):
        print(line(s))
    for name, st in r.status.items():
        for src, what in st.items():
            if not o.quiet or not what.startswith("ok") and what != "off":
                print(f"[{name}] {src}: {what}")
    for name, why in r.unverified.items():
        print(f"unverified, kept and not counted: {name}: {'; '.join(f'{n}x {x}' for x, n in why.items())}")
    if o.unmatched:
        for name, titles in r.unmatched.items():
            print(f"[{name}] {len(titles)} titles fit no word list:", *titles, sep="\n    ")
    print(f"{len(r.signals)} signals in {r.seconds:g} s, {sum(s.z_score is not None for s in judged)} with a known normal")
    events = linked(judged + [mark(engine.judge(s)) for s in past if r.at - s.timestamp <= window.back(judged, r.at)], window)
    if o.save and r.status:  # with nothing due there is nothing to keep
        try:  # what the system learns from its readings must never cost the readings
            extra, left = automations.before(folder, past, rules, r.at)
        except Exception as e:
            extra, left = [], None
            print("learning broke before saving:", type(e).__name__, e)
        r.signals += extra
        try:
            for x in terms.look(registry, state, Fetcher("terms", "1.0", log=r.log), r.at, terms.file(folder)):
                print("notice:", x["notice"])
        except Exception as e:
            print("looking for terms broke:", type(e).__name__)
        store.save(r, folder)  # as read: what is normal is worked out anew each time, never stored
        if r.covered:
            remember(r, folder, state, had)
        state.commit()
        if new := store.beat(r, folder):
            print("first time:", "; ".join(new))
        if left is not None:
            try:
                print(*automations.after(folder, r, judged, past, events, window, registry, left), sep="\n")
            except Exception as e:
                print("learning broke:", type(e).__name__, e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
