"""The explanatory card of a brief: what carried it, what stayed silent, what would change if a family were gone.

`which_factors_mattered`    families that fired, with the weight each carried (a root counts once, by its strongest item)
`which_factors_were_silent` families of the design that did not fire. Law 5 of FRAMEWORK.md made visible: a silent
                            family is unknown, not zero. None when `family_not_known` lists a reading: it may belong to any.
`family_not_known`          readings that do not say their family. The evidence of intel/mind.py does not say it yet.
`counterfactual_sensitivity`  the same confidence recomputed with one family taken away. Code, not a model.
"""
from .signal import FAMILIES as EVERY

FAMILIES = tuple(f for f in EVERY if f != "claim")
KIND_FAMILY = {"sensor": "other", "record": "notice", "intelligence": "report", "lead": "report",
               "research": "report", "case": "other", "claim": "claim", "memory": "memory"}  # intelligence: what a service found, as the press reports it. Evidence, unlike a claim
NEVER = ("claim", "memory", "other")


def family_of(x):
    return x.get("family") or KIND_FAMILY.get(x.get("kind"), "other")


def counts(x):
    return float(x.get("weight") or 0) > 0 and family_of(x) not in NEVER


def simple_confidence(ev):
    """(level, why), from families and roots. Looser than the rule the gate goes by: where the two must agree, pass `gate_confidence`."""
    kinds = {family_of(x) for x in ev if counts(x)}
    roots = {x.get("root") or x.get("by") for x in ev if counts(x)}
    if len(kinds) >= 3 and len(roots) >= 2:
        return "high", f"{len(kinds)} kinds of evidence from {len(roots)} roots"
    if len(kinds) >= 2:
        return "moderate", f"{len(kinds)} kinds of evidence from {len(roots)} roots"
    return "low", f"{len(kinds)} kind of evidence"


def gate_confidence(ev):
    """(level, why) by brain.confidence, the rule of pieces and of gate.py. It counts kinds of evidence, not families."""
    from .. import brain
    level, roots, kinds = brain.confidence({"ids": [x["id"] for x in ev], "why": []}, ev)
    return level, f"{kinds} kinds of evidence from {roots} roots"


def card(ev, confidence=None, families=FAMILIES):
    """The explanatory fields, computed from the evidence and the confidence rule. Deterministic."""
    confidence = confidence or simple_confidence
    solid, matter = [x for x in ev if counts(x)], {}
    for x in solid:
        f, root = family_of(x), x.get("root") or x.get("by") or family_of(x)
        row = matter.setdefault(f, {"roots": {}, "ids": []})
        row["roots"][root] = max(float(x["weight"]), row["roots"].get(root, 0.0))
        row["ids"].append(x.get("id") or "")
    mattered = [{"family": f, "weight": round(sum(r["roots"].values()), 3), "roots": len(r["roots"]), "ids": r["ids"]}
                for f, r in sorted(matter.items(), key=lambda kv: (-sum(kv[1]["roots"].values()), kv[0]))]
    unsorted = [x.get("id") or "" for x in ev if x.get("kind") == "sensor" and family_of(x) == "other" and float(x.get("weight") or 0) > 0]
    silent = None if unsorted else [f for f in families if f not in matter and f != "claim"]
    with_, why = confidence(solid)
    bits = []
    for m in mattered[:3]:
        rest = [x for x in solid if family_of(x) != m["family"]]
        level, _ = confidence(rest)
        bits.append({"family": m["family"], "without": level, "with": with_})
    return {"which_factors_mattered": mattered, "which_factors_were_silent": silent, "family_not_known": unsorted,
            "counterfactual_sensitivity": bits, "confidence": with_, "basis": why}
