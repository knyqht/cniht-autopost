"""In which order the kinds of evidence came before each class of event, and how far apart. data/osint/precursors.jsonl, one line per class and basis, written anew from lead_times.jsonl.
Raw material for hypotheses, never a forecast: with a handful of events an order can be chance, so `events` stands beside everything."""
import json
from collections import Counter, defaultdict
from statistics import median


def signature(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["class"], r["basis"]].append({f: h for f, h in r["lead_hours"].items() if h > 0})  # only what came before the event
    out = []
    for (c, basis), leads in sorted(groups.items()):
        orders = [tuple(sorted(x, key=lambda f: (-x[f], f))) for x in leads if x]
        steps = defaultdict(list)
        for x, o in zip([x for x in leads if x], orders):
            for a, b in zip(o, o[1:]):
                steps[f"{a} > {b}"].append(x[a] - x[b])
        fam = defaultdict(list)
        for x in leads:
            for f, h in x.items():
                fam[f].append(h)
        out.append({"class": c, "basis": basis, "events": len(leads), "with_signs": len(orders), "sequence": sorted(fam, key=lambda f: (-median(fam[f]), f)), "median_lead_hours": {f: median(v) for f, v in sorted(fam.items())},
                    "seen_before": {f: len(v) for f, v in sorted(fam.items())}, "median_gap_hours": {k: median(v) for k, v in sorted(steps.items())},
                    "orders": [[list(o), n] for o, n in Counter(orders).most_common(5)]})
    return out


def update(data, rows):
    (data / "precursors.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in signature(rows)), "utf8", newline="\n")
