"""How far an event has come. An honest ladder in place of a yes or no. The words are for the owner's digest only; nothing that makes a piece reads them (an event the owner orders a piece about comes without its grade, see brain.measured), and `intel/check.py` bans "confirmed" there.

watch      one kind of evidence is clearly unusual
alert      two independent kinds
probable   three kinds, and an official statement about the region in the same hours. The statement only holds the step back when it is missing; it never stands in for evidence
confirmed  four kinds from four different sites, and at least one of them read by two sources of its own
`Event.escalate` stays what it was: two kinds of evidence, statements not counted."""
from urllib.parse import urlsplit

GRADES = ("watch", "alert", "probable", "confirmed")


def sites(signals):
    return {urlsplit(p.url).hostname for s in signals for p in s.provenance}


def grade(strongest, signals, claims):
    """strongest: family -> its strongest signal. signals: every signal that counts. claims: what officials said, never evidence."""
    n = len(strongest)
    if any(not s.is_evidence for s in (*strongest.values(), *signals)):
        raise ValueError("a claim is no evidence")
    own = [s for s in signals if "source_anomaly" not in s.flags]  # one that only echoes another source is no second source
    twice = any(len({s.source for s in own if s.family == f}) > 1 and len(sites(s for s in own if s.family == f)) > 1 for f in strongest)
    if n >= 4 and twice and len(sites(strongest.values())) >= 4:
        return "confirmed"
    if n >= 3 and claims:
        return "probable"
    return "alert" if n >= 2 else "watch"


def rank(g):
    return GRADES.index(g) if g in GRADES else -1
