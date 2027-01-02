"""What an internal brief must pass before it is written (briefs.py). Code only: no language model is asked, and nothing is ever mended here. `problems` names every rule that is broken; an empty list lets it through.

It checks the brief against the evidence again, as if the thought before it had made every mistake there is: what counts is worked out anew, never believed."""
import json
import re
from datetime import datetime

from .. import brain, check, forecast
from .signal import IDENTITIES, _keys

STATES = ("leads", "cannot tell them apart", "not enough evidence")
WEAK = ("lead", "claim", "memory")  # titles, what officials say, and its own earlier thoughts: never evidence
OWN = ("record", "sensor", "case")  # lines the robot wrote itself; the words of others are never stored
LOADED = (r"huge|massive|dramatic|shocking|alarming|unprecedented|ominous|terrifying|stunning|aggressive|provocative|suspicious|mysterious|worrying|dangerous|deadly|extraordinary|chilling|explosive|brutal|"
          r"reckless|desperate|secretive|sinister|disturbing|major|serious|significant|critical|urgent|sudden|incredible")
# identities by their shape, as in desk/situation.js. Not the names of ship classes or bases
SHAPES = re.compile(r"\b(?:USS|USNS|USCGC|HMS|HMCS|HMAS|RFA|INS|ROKS|MV|M/V)\s+[A-Z]|\b(?:RCH|REACH|CNV|SPAR|FORTE|LAGR|JAKE|HOMER)\s?\d{2,4}\b|\b(?i:MMSI|IMO|ICAO|hex)\b\W{0,3}\w*\d|\b0x[0-9a-fA-F]{40}\b|\b[2-7]\d{8}\b")

# the words of Intelligence Community Directive 203: a confidence says how good the sources are, a chance how likely something is, and one sentence never holds both
MEANS = {"high": "Several kinds of sources agree. It can still be wrong.", "moderate": "The sources are sound, but too few agree for more.", "low": "The sources are few, so it may well be wrong."}


def basis(level, support):
    """Why the confidence is what it is, in one fixed form: what it rests on, and what the word means."""
    kinds, places = sorted({x["kind"] for x in support}), brain.sources(support)
    return f"{level.capitalize()} confidence: {len(places)} separate sources of {len(kinds)} kind{'s' * (len(kinds) != 1)} ({', '.join(kinds)}). {MEANS[level]}"


def marks(folder, before=None):
    """The owner's word on thoughts (data/mind/marks.jsonl, written by intel/room.py): {thought: {"at", "mark", "why"}}. The last one about a thought counts. `before`: as it was known then."""
    path = folder / "marks.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines() if x.strip()] if path.exists() else []
    return {r["thought"]: r for r in rows if before is None or datetime.fromisoformat(r["at"]) <= before}


def history(folder, before=None):
    """Every failure of this gate's subject, oldest first: [{"id", "at", "by", "rules"}]. by "gate": a brief it held, with the rules that were broken. by "owner": one it let through and the owner marked as wrong, which is
    a failure found too late, with the reason the owner gave. Worked out from the two files, so a mark that is taken back takes its line back."""
    path = folder / "briefs.jsonl"
    rows = [json.loads(x) for x in path.read_text("utf8").splitlines() if x.strip()] if path.exists() else []
    out = [{"id": b["id"], "at": b["at"], "by": "gate", "rules": b["held"]} for b in rows if "held" in b and (before is None or datetime.fromisoformat(b["at"]) <= before)]
    out += [{"id": i, "at": m["at"], "by": "owner", "rules": [m.get("why") or "no reason given"]} for i, m in marks(folder, before).items() if m["mark"] == "wrong"]
    return sorted(out, key=lambda x: datetime.fromisoformat(x["at"]))


def solid(x):
    """Evidence that can carry an answer. Titles never do, nor does a count whose normal is unknown or whose reading has a known doubt."""
    return x["kind"] not in WEAK and x["weight"] >= .25


def wording(t):
    """What is wrong with the words of one text."""
    out = ["a question"] if "?" in t else []
    for what, rule in (("banned wording", check.BANNED), ("a judging adjective", LOADED)):
        if hit := re.search(rf"\b({rule})\b", t, re.I):
            out.append(f"{what}: {hit[0].lower()}")
    if re.search("cniht", t, re.I):
        out.append("the account's name")
    return out + (["an identity"] if SHAPES.search(t) else [])


def texts(x):
    if isinstance(x, str):
        return [x]
    return [t for v in (x.values() if isinstance(x, dict) else x if isinstance(x, (list, tuple)) else ()) for t in texts(v)]


def problems(b, ev, unread):
    """b: the brief. ev: the evidence of the thought, with its texts. unread: {source: why} of the newest run, None when it is not known."""
    by, out = {x["id"]: x for x in ev}, []
    if b["state"] not in STATES:
        return ["no such result"]
    if any(x["id"] not in by or not solid(by[x["id"]]) for x in b["evidence"]):
        out.append("something that is no evidence stands among the evidence")
    if {x["id"] for x in b["claims"]} != {x["id"] for x in ev if x["kind"] == "claim"}:
        out.append("the claims are not all shown as claims")
    if _keys(b) & IDENTITIES or any(SHAPES.search(t) for t in texts(b)):
        out.append("an identity")
    if any("text" in x and x["kind"] not in OWN for x in b["evidence"] + b["claims"]):
        out.append("the words of others would be stored")
    if unread is None or b["unread"] != unread:
        out.append("it does not say which sources could not be read")
    for t in [b["judgement"], *b["rivals"]]:
        out += wording(t)
    if any(re.search(r"\bconfiden(?:ce|t)\b", x, re.I) and brain.CHANCE.search(x) for t in texts([b["judgement"], b["rivals"], b.get("basis")]) for x in re.split(r"(?<=[.!?])\s", t)):
        out.append("a chance and a confidence stand in one sentence")
    if any(x["word"] != forecast.scale(x["p"])[0] for x in b["expects"]):
        out.append("a word for a chance does not fit its number")
    support = [by[x["id"]] for x in b["evidence"] if x.get("side") == "for" and x["id"] in by]
    if b["state"] == "leads":
        level = brain.confidence({"ids": [x["id"] for x in support], "why": []}, ev)[0]
        if len(brain.sources(support)) < 2:
            out.append("the judgement needs two independent sources")
        if len(brain.sources(by[x["id"]] for x in b["evidence"] if x["id"] in by)) < 3:
            out.append("the whole needs three independent sources")
        if level == "low" or b["confidence"] != level:
            out.append("the confidence is not the one the rule gives, or it is low")
        elif b["basis"] != basis(level, support):
            out.append("the reason for the confidence is not the one the rule gives")
        out += [f"{rule}: {more}" for rule, more in brain.slips([x for x in ev if x["kind"] != "memory"], b["question"])(b["judgement"])]
    elif b["confidence"] is not None or b["basis"] is not None or support:
        out.append("a result without an answer has no confidence and no side")
    return list(dict.fromkeys(out))
