"""Known explanations for readings that become unusual together: patterns.toml. They tell the mind what it might overlook and where to look. They are no evidence and weigh nothing."""
import tomllib
from pathlib import Path

from .config import PriorityGeo, Registry
from .correlate import DOUBTFUL
from .gate import wording
from .signal import FAMILIES

TOOLS = ("news", "records", "memory")  # the mind's tools that take a state; the readings of the region are always looked at


def faults(rows, geo=None, rules=None):
    geo, rules, out = geo or PriorityGeo(), rules or Registry().baselines, []
    for p in rows:
        bad = lambda what: out.append(f"{p.get('id', 'a pattern without an id')}: {what}")
        if lacking := {"id", "families", "rivals", "look", "expects", "failure_modes"} - set(p):
            bad(f"lacks {', '.join(sorted(lacking))}")
            continue
        if len(set(p["families"])) < 2 or set(p["families"]) - (set(FAMILIES) - {"claim", "market"}):
            bad("needs two kinds of evidence that can be counted")
        if not 2 <= len(p["rivals"]) <= 4 or any(wording(t) or len(t.split()) > 25 for t in p["rivals"]):
            bad("needs 2 to 4 rival explanations of at most 25 plain words")
        if set(p["look"]) - set(TOOLS) or set(p.get("regions", [])) - set(geo.regions):
            bad("unknown tool or region")
        if not p["expects"] or any(x["see"] not in rules or x["way"] not in ("up", "down") or not 1 <= x["rival"] <= len(p["rivals"]) for x in p["expects"]):
            bad("an expectation nobody can settle")
        if not p["failure_modes"] or set(p["failure_modes"]) - DOUBTFUL:
            bad("a doubt that is not in DOUBTFUL")
    return out + ([] if len({p.get("id") for p in rows}) == len(rows) else ["two patterns share an id"])


def load(path=Path(__file__).with_name("patterns.toml")):
    rows = tomllib.loads(path.read_text("utf8"))["patterns"]
    if bad := faults(rows):
        raise ValueError("patterns.toml: " + "; ".join(bad))
    return rows


def fitting(rows, region, families, most=2):
    """The patterns whose kinds of evidence are all there, those made for this region first, then the most specific."""
    fit = [p for p in rows if set(p["families"]) <= families and region in p.get("regions", [region])]
    return sorted(fit, key=lambda p: ("regions" not in p, -len(p["families"])))[:most]
