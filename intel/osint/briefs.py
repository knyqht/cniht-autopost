"""The internal brief of one thought (intel/mind.py), one line in data/mind/briefs.jsonl. Nothing makes a piece of it and nothing sends it.

"cannot tell them apart" and "not enough evidence" are briefs like any other: they say what was looked at and what would be needed. A brief that fails the gate is held: only its name and the broken rules are kept."""
import json

from .. import forecast
from . import gate

NONE = {"cannot tell them apart": "The evidence does not tell the explanations apart.", "not enough evidence": "There is not enough evidence to prefer one explanation."}  # the code's own words


class Refused(Exception):
    """The rules a brief breaks."""


def build(t, unread):
    """From a thought that still has the texts of its evidence. Words of newspapers and institutes stay out: of them only kind, origin and day are kept."""
    leads = t["state"] == "leads"
    side = {e: fit for h, e, fit in t["fits"] if h == t["leader"]} if leads else {}
    row = lambda x: {"id": x["id"], "kind": x["kind"], "source": x["root"], "day": x["day"]} | ({"text": x["text"]} if x["kind"] in gate.OWN else {})
    return {"id": t["id"], "at": t["at"], "event": t.get("event"), "region": t.get("region"), "question": t["question"], "state": t["state"], "judgement": t["answer"] if leads else NONE[t["state"]],
            "confidence": t["level"] if leads else None, "basis": gate.basis(t["level"], [x for x in t["evidence"] if side.get(x["id"]) == "for" and gate.solid(x)]) if leads else None,
            "evidence": [row(x) | ({"side": side[x["id"]]} if x["id"] in side else {}) for x in t["evidence"] if gate.solid(x)],
            "claims": [row(x) for x in t["evidence"] if x["kind"] == "claim"], "rivals": [h["text"] for h in t["hypotheses"] if not leads or h["id"] != t["leader"]], "unread": unread,
            "expects": [{k: x[k] for k in ("see", "way", "by", "p")} | {"word": forecast.scale(x["p"])[0]} for x in t["expects"] if not leads or x["h"] == t["leader"]]} | ({"missing": t["missing"]} if "missing" in t else {})


def write(b, ev, unread, file):
    """Adds the brief, or the note that it was held. Raises Refused when the gate finds anything."""
    bad = gate.problems(b, ev, unread)
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "a", encoding="utf8", newline="\n") as f:
        f.write(json.dumps({"id": b["id"], "at": b["at"], "event": b["event"], "held": [x.split(":")[0] for x in bad]} if bad else b, ensure_ascii=False) + "\n")
    if bad:
        raise Refused("; ".join(x.split(":")[0] for x in bad))  # which rule only: the words stay out of the public log
