"""python -m intel.osint [--dry-run] [--only NAME ...] [--save] [--list]"""
import argparse

from . import store
from .config import PriorityGeo, Registry
from .runner import run

a = argparse.ArgumentParser(prog="python -m intel.osint")
a.add_argument("--dry-run", action="store_true", help="test files only: no network, no keys")
a.add_argument("--only", nargs="+", metavar="NAME", help="these collectors, whether due or not")
a.add_argument("--save", action="store_true", help="add the signals to data/osint/")
a.add_argument("--list", action="store_true", help="every source and whether it is on")
o = a.parse_args()
if o.list:
    reg = Registry()
    for s in reg.sources:
        print(f"{s['collector']:20} {s['id']:24} {reg.state(s):40} {s['terms']}")
    raise SystemExit
r, geo = run(o.only, o.dry_run), PriorityGeo()
for s in sorted(r.signals, key=lambda s: -geo.weight(s.geo) * abs(s.z_score or 0)):
    z = "no baseline" if s.z_score is None else f"z {s.z_score:+.1f} (normal {s.baseline_value:g})"
    print(f"{s.family:10} {s.signal_type:24} {s.geo.region:28} {s.observed_value:>10.4g} {s.unit:16} {z:28} conf {s.confidence:.2f}  {s.provenance_hash[:10]}  {' '.join(s.flags)}")
for name, st in r.status.items():
    for src, what in st.items():
        print(f"[{name}] {src}: {what}")
if o.save:
    store.save(r)
