"""How much there is to train a small model on, and the pairs themselves:  python -m intel.osint.labels

Nothing is trained here. A small model that ranks titles or sorts claims could learn from three things: what the mind's model made of each item (a teacher, who can be wrong), what the owner said
about the thought (data/mind/marks.jsonl), and the sentences labelled by hand in tests/golden/. Until there is enough, training would only learn noise, and `enough` says so.

What a stored thought can teach: it keeps the hash of each item's text, never the text. The texts are found again by letting the same tools look at the same moment, and only what has the same hash counts.
What it cannot teach: what is a claim. The model is told the kind of every item, so its answers would only repeat the rule. And nothing about titles that were never shown to it.
"""
import json
from datetime import datetime, timedelta

from .. import collect, forecast, llm, mind

NEED = {"thoughts": 50, "of each sort": 100, "marks": 20, "settled forecasts": 20}  # set by judgement, before there were any


def pairs(file=None, world=mind.World):
    """{"thought", "question", "text", "kind", "used"} for every item that is found again. `used`: the model said it speaks for or against some explanation."""
    out = []
    for t in mind.thoughts(file):
        if not t["fits"]:  # the model gave no answer, or saw nothing in anything: no teacher
            continue
        want, used = {x["hash"]: x for x in t["evidence"] if "hash" in x}, {e for _, e, _ in t["fits"]}
        w = world(datetime.fromisoformat(t["at"]) + timedelta(minutes=1))  # a thought keeps its minute only
        for look in t["looked"]:
            tool, _, word = look.partition(":")
            if tool in ("articles", "studies"):  # not kept anywhere, and never read a second time
                continue
            for x in w.use(tool, word):
                if got := want.pop(llm.digest(x["text"])[:16], None):
                    out.append({"thought": t["id"], "question": t["question"], "text": x["text"], "kind": got["kind"], "used": got["id"] in used})
    return out


def marks(file=None):
    """{thought: the owner's last word on it}"""
    file = file or mind.FOLDER / "marks.jsonl"
    return {r["thought"]: r["mark"] for r in map(json.loads, file.read_text("utf8").splitlines())} if file.exists() else {}


def enough(got, said, book):
    """(what there is, what is still missing in words)"""
    titles = [x["used"] for x in got if x["kind"] == "lead"]
    have = {"thoughts": len({x["thought"] for x in got}), "of each sort": min(titles.count(True), titles.count(False)), "marks": len(said), "settled forecasts": sum(f["outcome"] is not None for f in book.values())}
    return have, [f"{k}: {have[k]} of {n}" for k, n in NEED.items() if have[k] < n]


if __name__ == "__main__":
    have, missing = enough(pairs(), marks(), forecast.load())
    golden = json.loads((collect.ROOT / "tests" / "golden" / "said.json").read_text("utf8"))
    print("sentences labelled by hand:", len(golden["claims"]) + len(golden["evidence"]))
    print("too little to train on: " + "; ".join(missing) if missing else f"enough to train on: {have}")
