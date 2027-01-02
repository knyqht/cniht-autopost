"""A tradecraft score for a brief, counted from its own text and fields, and never a gate.

gate.py refuses or passes, and it is the only refusal. This number is a metric kept beside the brief so the
standard can be watched over time. It scores the writing, not the chance, and a low score
holds nothing back. score() cannot raise and cannot block a brief that the gate already passed.

It reads the shape of an assessment (brain.tidy) with the fields of explain.card. The internal briefs (briefs.build) have another shape: this does not score them.
"""
import re

STANDARDS = ("sourced", "named_by", "uncertainty_worded", "claim_not_finding", "falsifier",
             "silence_shown", "alternatives", "no_cause")
EACH = round(100 / len(STANDARDS), 2)
VERSION = 1


def marks(brief):
    text = " ".join(str(brief.get(k) or "") for k in ("judgement", "caption", "other")).lower()
    ids = set(brief.get("ids") or ())
    ids |= {i for b in brief.get("why") or () if isinstance(b, dict) for i in (b.get("ids") or ())}
    claims = set(brief.get("claim_ids") or ())
    return {
        "sourced": bool(ids),
        "named_by": bool(re.search(r"\b(according to|reported by|says|said)\b", text)) or bool(brief.get("by")),
        "uncertainty_worded": bool(re.search(r"\b((?<!\d )may(?! \d)|might|could|suggests?|consistent with|not clear|unclear)\b", text)),
        "claim_not_finding": not (ids & claims),
        "falsifier": bool(brief.get("what_would_falsify")),
        "silence_shown": bool(brief.get("which_factors_were_silent")),
        "alternatives": bool(brief.get("other")),
        "no_cause": not bool(re.search(r"\b(because|caused|so that|in order to)\b", text)),
    }


def score(brief):
    """{"score": 0..100, "marks": {...}, "version": 1} or None when there is no brief. Never raises, never refuses."""
    if not brief:
        return None
    try:
        m = marks(brief)
    except Exception:
        return None
    return {"score": round(EACH * sum(m.values()), 1), "marks": m, "version": VERSION}
