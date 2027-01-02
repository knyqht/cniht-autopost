"""Once a week: is the page with the terms of a source back? Only for a source that waits for the owner's word (enabled = "when terms_confirmed") and names its `terms_url`.
What is found is one line in data/notices.jsonl. It switches nothing on: a page that is there is not a page the owner has read."""
import html
import json
import re
from datetime import datetime, timedelta

from . import store
from .net import FetchError

EVERY = timedelta(days=7)
FREE = re.compile(r"without (?:any )?(?:fee|charge)|free of charge|free (?:for|to use)[^.]{0,80}\b(?:use|purpose)|unlimited and unrestricted use|(?:academic|governmental|commercial)[^.]{0,60}\buse of any kind", re.I)


def file(data=store.DATA):
    return (store.ROOT / "data" if data == store.DATA else data) / "notices.jsonl"


def look(registry, state, fetch, now, path):
    """Returns the notices written now. One request a week and source, never repeated: when it fails, the next is a week later."""
    out, told = [], {json.loads(x)["notice"] for x in path.read_text("utf8").splitlines()} if path.exists() else set()
    for s in registry.sources:
        if s.get("gate") != "when terms_confirmed" or s["enabled"] or not s.get("terms_url"):
            continue
        name, last = f"terms-{s['id']}", state.recall(f"terms-{s['id']}").get("at")
        if last and now - datetime.fromisoformat(last) < EVERY:
            continue
        state.note(name, {"at": now.isoformat(timespec="seconds")})
        try:
            text = fetch.ask("GET", s["terms_url"], tries=1).text
        except FetchError:
            continue
        words = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)))
        if (hit := FREE.search(re.sub(r"\s+", " ", words))) and f"{s['id']}_terms_page_back" not in told:
            out.append({"at": now.isoformat(timespec="seconds"), "notice": f"{s['id']}_terms_page_back", "url": s["terms_url"], "words": hit[0][:80], "means": "The page speaks of free use again. Read it before terms_confirmed is set."})
    if out:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf8", newline="\n") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in out)
    return out
