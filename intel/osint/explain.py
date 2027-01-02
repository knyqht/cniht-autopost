"""The explanatory card of a brief: what carried it, what stayed silent, what would change if a family were gone.

`which_factors_mattered`    families that fired, with the weight each carried (a root counts once)
`which_factors_were_silent` families of the design that did not fire. Rule 5 made visible: a silent family
                            is unknown, not zero.
`counterfactual_sensitivity`  the same confidence recomputed with one family taken away. Code, not a model.
"""
FAMILIES = ("air", "sea", "proximity", "market", "imagery", "notice", "thermal", "cyber", "ground",
            "report", "official")
KIND_FAMILY = {"sensor": "other", "record": "notice", "intelligence": "claim", "lead": "report",
               "research": "report", "case": "other", "claim": "claim", "memory": "memory"}


def family_of(x):
    return x.get("family") or KIND_FAMILY.get(x.get("kind"), "other")


def simple_confidence(ev):
    """Fallback only, the same shape as brain.confidence: (level, why). The live system passes brain.confidence."""
    solid = [x for x in ev if float(x.get("weight") or 0) > 0 and family_of(x) not in ("claim", "memory", "other")]
    kinds = {x.get("kind") for x in solid}
    roots = {x.get("root") or x.get("by") for x in solid}
    if len(kinds) >= 3 and len(roots) >= 2:
        return "high", f"{len(kinds)} kinds of evidence from {len(roots)} roots"
    if len(kinds) >= 2:
        return "moderate", f"{len(kinds)} kinds of evidence from {len(roots)} roots"
    return "low", f"{len(kinds)} kind of evidence"


def card(ev, confidence=None, families=FAMILIES):
    """The three explanatory fields, computed from the evidence and the confidence rule. Deterministic."""
    confidence = confidence or simple_confidence
    matter = {}
    for x in ev:
        f, w = family_of(x), float(x.get("weight") or 0)
        if f in ("claim", "memory", "other") or w <= 0:
            continue
        row = matter.setdefault(f, {"family": f, "weight": 0.0, "roots": set(), "ids": []})
        row["weight"] += w
        row["roots"].add(x.get("root") or x.get("by") or f)
        row["ids"].append(x.get("id") or "")
    mattered = [{"family": f, "weight": round(r["weight"], 3), "roots": len(r["roots"]), "ids": r["ids"]}
                for f, r in sorted(matter.items(), key=lambda kv: (-kv[1]["weight"], kv[0]))]
    silent = [f for f in families if f not in matter and f != "claim"]
    with_, why = confidence(ev)
    bits = []
    for m in mattered[:3]:
        rest = [x for x in ev if family_of(x) != m["family"]]
        level, _ = confidence(rest)
        bits.append({"family": m["family"], "without": level, "with": with_})
    return {"which_factors_mattered": mattered, "which_factors_were_silent": silent,
            "counterfactual_sensitivity": bits, "confidence": with_, "basis": why}
