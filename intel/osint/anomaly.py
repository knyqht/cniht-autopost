"""Sources that agree too well. One whose every unusual reading comes together with the same single other source of its own family, and never alone, may be a copy of it, or fed by the same hand.
A suspicion, often wrong (two readers of one satellite must agree). The source is marked `source_anomaly` and the digest names it. It still counts for its own kind of evidence, because a copy
inside one family never adds a second family, but it no longer serves as the second source that the grade "confirmed" asks for."""
from collections import defaultdict

LEAST = 10  # separate 12-hour stretches with something unusual


def suspects(lines):
    """{source: the one it always agrees with}"""
    slots, family = defaultdict(set), defaultdict(set)
    for x in lines:
        for u in x.get("unusual", []):
            slots[u["r"], u["at"][:10], int(u["at"][11:13]) // 12].add((u["s"], u["f"]))
            family[u["s"]].add(u["f"])
    out = {}
    for s, fams in family.items():
        mine = [{o for o in v if o[0] != s} for v in slots.values() if any(o[0] == s for o in v)]
        if len(fams) == 1 and len(mine) >= LEAST and len(mine[0]) == 1 and all(m == mine[0] for m in mine):
            (other, f), = mine[0]
            if f in fams:
                out[s] = other
    return out
