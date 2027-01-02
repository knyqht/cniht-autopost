"""One story, many reports: how many reports, and how many independent roots they come down to.

Law 4 of FRAMEWORK.md ("ten copies are one source") is enforced elsewhere as an invariant. Here it becomes a number that can be
shown: a report cluster has `n` reports and `m` roots, where a root is an independent *text* and not a website.
Two sites that print the same words are one root.

Nothing here is evidence and nothing here is a finding. A cascade is a pattern in how a claim spread (law 3);
it is an operations notice for the desk and never a public piece. `factor` is meant for the weighing of evidence, so that a
family that clusters to fewer roots contributes less and is never counted twice.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

SAME = 0.60                      # token-set similarity at which two reports are the same story
WINDOW = timedelta(hours=12)     # reports further apart than this are never linked directly, only through one between them
CASCADE, CASCADE_MIN = 0.2, 5    # roots / reports below which it is a cascade, with at least CASCADE_MIN reports
COORD_N, COORD_WINDOW, COORD_SAME = 8, timedelta(minutes=30), 0.80

STOP = set("""a an and are as at be been by for from had has have in into is it its of on or over that the their
    them there these this to under was were will with would about after against before being between could does
    during more most new news not now one our out said says since some still than they through today told two
    update what when where which while who why year""".split())


def when(t):
    return t if isinstance(t, datetime) else datetime.fromisoformat(str(t).replace("Z", "+00:00"))


def tokens(text):
    return frozenset(w for w in re.findall(r"[a-z0-9]{3,}", str(text).lower()) if w not in STOP)


def sim(a, b):
    """Overlap of two word sets, 0..1. Symmetric, so the order of the reports does not matter."""
    a, b = tokens(a), tokens(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def clusters(reports, same=SAME, window=WINDOW):
    """Connected components of near-duplicate reports inside one region and one time window.

    reports: [{"t": title, "s": site, "at": time, "r": region or ""}]. Order does not matter.
    Every cluster is one root, whatever the number of sites that printed it.
    """
    rows = sorted(reports, key=lambda x: when(x["at"]))
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i], rows[j]
            if when(b["at"]) - when(a["at"]) > window:
                break
            if a.get("r", "") != b.get("r", ""):
                continue
            if sim(a["t"], b["t"]) >= same:
                parent[find(j)] = find(i)
    out = {}
    for i, row in enumerate(rows):
        out.setdefault(find(i), []).append(row)
    groups = []
    for g in out.values():
        groups.append({"n": len(g), "roots": 1, "sites": sorted({x.get("s") or "" for x in g}),
                       "from": when(g[0]["at"]).isoformat(timespec="minutes"),
                       "to": when(g[-1]["at"]).isoformat(timespec="minutes"), "items": g})
    return sorted(groups, key=lambda g: (-g["n"], g["from"]))


def summarise(reports, same=SAME, window=WINDOW):
    """{"reports", "roots", "ratio", "cascade", "coordinated", "clusters"}. A root is a cluster."""
    groups = clusters(reports, same, window)
    n, m = sum(g["n"] for g in groups), len(groups)
    coord = any(
        g["n"] >= COORD_N and (when(g["to"]) - when(g["from"])) <= COORD_WINDOW
        and all(sim(g["items"][0]["t"], x["t"]) >= COORD_SAME for x in g["items"])
        for g in groups)
    return {"reports": n, "roots": m, "ratio": round(m / n, 3) if n else None,
            "cascade": bool(n >= CASCADE_MIN and m and m / n < CASCADE),
            "coordinated": bool(coord),
            "clusters": [{k: g[k] for k in ("n", "roots", "sites", "from", "to")} for g in groups]}


def factor(summary):
    """How much a family that clusters this way may still count in Weigh, 0..1. One report per root."""
    if not summary or not summary.get("reports"):
        return 0.0
    return round(min(1.0, summary["roots"] / summary["reports"]), 3)


def discount(ev, summary):
    """The evidence items of one clustered family, each scaled down so that together they weigh about as much as one report per root."""
    if not summary or not summary.get("reports") or summary["roots"] == summary["reports"]:
        return list(ev)
    k = factor(summary)
    return [x | {"weight": round(float(x.get("weight", 0)) * k, 3)} for x in ev]


def notice(summary, region):
    """Ops notices for a cascade or a coordinated spread, or None. Never a finding: how a claim spread is not what happened."""
    out = []
    if summary.get("cascade"):
        out.append({"kind": "single_origin_cascade", "region": region,
                    "said": f"{summary['reports']} reports, {summary['roots']} roots: one account repeated",
                    "note": "a spread pattern, not a finding"})
    if summary.get("coordinated"):
        out.append({"kind": "possible_coordinated_amplification", "region": region,
                    "said": f"{summary['reports']} near-identical reports within {COORD_WINDOW}",
                    "note": "a spread pattern, not a finding"})
    return out or None
