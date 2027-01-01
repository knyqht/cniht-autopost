"""python -m intel.osint [--dry-run] [--only NAME ...] [--save] [--quiet] [--list]"""
import argparse

from datetime import timedelta

from . import store
from .baseline import BaselineEngine
from .config import PriorityGeo, Registry
from .correlate import CorrelationWindow
from .runner import Memory, run

a = argparse.ArgumentParser(prog="python -m intel.osint")
a.add_argument("--dry-run", action="store_true", help="test files only: no network, no keys")
a.add_argument("--only", nargs="+", metavar="NAME", help="these collectors, whether due or not")
a.add_argument("--save", action="store_true", help="add the signals to data/osint/")
a.add_argument("--quiet", action="store_true", help="only what failed and what is linked")
a.add_argument("--list", action="store_true", help="every source and whether it is on")
o = a.parse_args()
if o.list:
    reg = Registry()
    for s in reg.sources:
        print(f"{s['collector']:20} {s['id']:24} {reg.state(s):40} {s['terms']}")
    raise SystemExit
state, geo, rules = Memory() if o.dry_run else store.State(), PriorityGeo(), Registry().baselines
r = run(o.only, o.dry_run, state=state)
past = [] if o.dry_run else store.load()
engine = BaselineEngine(past, rules)
judged = [engine.judge(s) for s in r.signals]
for s in [] if o.quiet else sorted(judged, key=lambda s: -geo.weight(s.geo) * abs(s.z_score or 0)):
    z = "no baseline" if s.z_score is None else f"z {s.z_score:+.1f} (normal {s.baseline_value:g})"
    print(f"{s.family:10} {s.signal_type:24} {s.geo.region:28} {s.observed_value:>10.4g} {s.unit:16} {z:28} conf {s.confidence:.2f}  {s.provenance_hash[:10]}  {' '.join(s.flags)}")
for name, st in r.status.items():
    for src, what in st.items():
        if not o.quiet or not what.startswith("ok") and what != "off":
            print(f"[{name}] {src}: {what}")
print(f"{len(r.signals)} signals, {sum(s.z_score is not None for s in judged)} with a known normal")
# what was read in the last 18 hours is judged too, because a window reaches back into earlier runs
recent = [engine.judge(s) for s in past if r.at - s.timestamp <= timedelta(hours=18)]
for e in CorrelationWindow(geo, rules, o.dry_run).events(judged + recent):
    print(f"{'EVENT' if e.escalate else 'alone'}  {e.region}, {e.start:%d %b %H:%M} to {e.end:%d %b %H:%M} UTC, score {e.score}: {e.reason} ({', '.join(s.signal_type for s in e.strongest.values())}); {len(e.claims)} official claims")
if o.save:
    store.save(r)  # as read: what is normal is worked out anew each time, never stored
    state.commit()
