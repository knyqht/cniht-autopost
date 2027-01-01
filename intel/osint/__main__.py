"""python -m intel.osint [--dry-run] [--only NAME ...] [--save] [--quiet] [--unmatched] | --list | --replay [DAYS] | --health"""
import argparse
import sys
from datetime import datetime, timedelta, timezone

from . import store
from .baseline import LONGEST, BaselineEngine
from .config import PriorityGeo, Registry
from .correlate import CorrelationWindow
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
    for s in reg.sources:
        print(f"{s['collector']:20} {s['id']:24} {reg.state(s):40} {s['terms']}")
    return 0


def watch(now, folder):
    """One alert for each new fault, not one at every run. What was told stands in warned.json until the fault is gone."""
    from autopost.__main__ import notify
    found, told = store.health(now, {s["id"] for s in Registry().sources if s["enabled"]}, folder), store._json(folder / "warned.json").get("told", [])
    print("\n".join(found.values()) or "all is well")
    if new := [v for k, v in found.items() if k not in told]:
        notify("Intel: the collecting has a fault", "\n".join(new), "warning")
    if sorted(found) != told:
        store.State._put(folder / "warned.json", {"told": sorted(found)})
    return 0


def line(s):
    z = "no baseline" if s.z_score is None else f"z {s.z_score:+.1f} (normal {s.baseline_value:g})"
    return f"{s.family:10} {s.signal_type:24} {s.geo.region:28} {s.observed_value:>10.4g} {s.unit:16} {z:28} conf {s.confidence:.2f}  {s.provenance_hash[:10]}  {' '.join(s.flags)}"


def linked(signals, geo, rules, dry=False):
    for e in CorrelationWindow(geo, rules, dry).events(signals):
        doubt = f"; doubtful: {', '.join(s.signal_type for s in e.doubted)}" if e.doubted else ""
        print(f"{'EVENT' if e.escalate else 'alone'}  {e.region}, {e.start:%d %b %H:%M} to {e.end:%d %b %H:%M} UTC, score {e.score}: {e.reason} "
              f"({', '.join(s.signal_type for s in e.strongest.values())}); {len(e.claims)} official claims{doubt}")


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
    linked(judged, geo, rules)
    return 0


def main(argv=None, folder=store.DATA):
    o, now = options(argv), datetime.now(timezone.utc)
    if o.list:
        return show_sources()
    if o.health:
        return watch(now, folder)
    if o.replay is not None:
        return replay(o.replay, o.quiet, folder)
    state, geo, rules = Memory() if o.dry_run else store.State(public=folder / "state.json"), PriorityGeo(), Registry().baselines
    r = run(o.only, o.dry_run, state=state)
    past = [] if o.dry_run else store.load(folder, r.at - timedelta(days=LONGEST + 1))
    engine = BaselineEngine(past, rules)
    judged = [engine.judge(s) for s in r.signals]
    for s in [] if o.quiet else sorted(judged, key=lambda s: -geo.weight(s.geo) * abs(s.z_score or 0)):
        print(line(s))
    for name, st in r.status.items():
        for src, what in st.items():
            if not o.quiet or not what.startswith("ok") and what != "off":
                print(f"[{name}] {src}: {what}")
    if o.unmatched:
        for name, titles in r.unmatched.items():
            print(f"[{name}] {len(titles)} titles fit no word list:", *titles, sep="\n    ")
    print(f"{len(r.signals)} signals in {r.seconds:g} s, {sum(s.z_score is not None for s in judged)} with a known normal")
    linked(judged + [engine.judge(s) for s in past if r.at - s.timestamp <= timedelta(hours=18)], geo, rules, o.dry_run)
    if o.save and r.status:  # with nothing due there is nothing to keep
        store.save(r, folder)  # as read: what is normal is worked out anew each time, never stored
        state.commit()
        if new := store.beat(r, folder):
            print("first time:", "; ".join(new))
    return 0


if __name__ == "__main__":
    sys.exit(main())
