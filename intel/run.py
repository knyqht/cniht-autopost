"""Hourly job: collect readings, then publish at most one piece a day.  python -m intel.run

queue/NAME/ holds an approved piece: caption.txt plus reel.mp4, or slide-1.jpg, slide-2.jpg... It is published as is.
"""
import json
import os
import sys
import tempfile
import tomllib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import analyse, collect, post_daily

CFG = tomllib.loads((collect.ROOT / "intel.toml").read_text("utf8"))
STATE = collect.ROOT / "data" / "intel_state.json"
QUEUE = collect.ROOT / "queue"
TRIES = 3


def due(now, state, cfg):
    """Once a day from post_at; the very first piece goes out straight away."""
    if not state["posted"]:
        return True
    h, m = map(int, cfg["post_at"].split(":"))
    return state["last_day"] != f"{now:%Y-%m-%d}" and (now.hour, now.minute) >= (h, m)


def next_piece(state):
    for d in sorted(p for p in QUEUE.glob("*") if (p / "caption.txt").exists()):
        if d.name not in state["posted"] and state["tries"].get(d.name, 0) < TRIES:
            return d
    return None


def publish(folder, name, cfg, in_repo):
    from autopost.instagram import Instagram, host_on_github
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], cfg["api_version"])
    cap, reel = (folder / "caption.txt").read_text("utf8"), folder / "reel.mp4"
    if reel.exists():
        return ig.post_reel(reel, cap, 2000, fallback_url=lambda: host_on_github(reel, f"{name}.mp4"))
    slides = sorted(folder.glob("slide-*.jpg"), key=lambda p: int(p.stem.split("-")[1]))
    if in_repo:  # already public in this repo, at the exact commit being run
        base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/queue/{name}/"
        return ig.post_carousel([base + p.name for p in slides], cap)
    return ig.post_carousel([host_on_github(p, f"{name}-{p.name}") for p in slides], cap)


def tell(title, msg, tag, media_id=None):
    from autopost.__main__ import notify, permalink
    notify(title, msg, tag, permalink(media_id) if media_id else "")


def main(cfg=CFG, now=None):
    collect.save(collect.run())
    now = now or datetime.now(ZoneInfo(cfg["timezone"]))
    state = {"posted": {}, "tries": {}, "last_day": ""} | (json.loads(STATE.read_text("utf8")) if STATE.exists() else {})
    if not cfg["live"]:
        return print("collected; posting is switched off")
    if not due(now, state, cfg):
        return print("collected; nothing due")
    with tempfile.TemporaryDirectory() as tmp:
        piece = next_piece(state)
        name, folder = (piece.name, piece) if piece else (f"daily-{now:%Y-%m-%d}", Path(tmp))
        if not piece:
            recs = analyse.load()
            at = datetime.fromisoformat(recs[-1]["at"])
            res = analyse.judge(recs, at)
            if not analyse.ready(res) or state["tries"].get(name, 0) >= TRIES:
                return print("collected; queue is empty and the daily check cannot post")
            post_daily.build(res, at, folder, cfg["handle"])
        try:
            mid = publish(folder, name, cfg, in_repo=bool(piece))
        except Exception as e:
            from autopost.__main__ import safe_error
            err = safe_error(e)[:300]
            state["tries"][name] = state["tries"].get(name, 0) + 1
            STATE.write_text(json.dumps(state, indent=1), "utf8")
            tell(f"Intel post failed ({state['tries'][name]} of {TRIES})", f"{name}: {err}", "warning")
            sys.exit(f"publish failed: {err}")
    state["posted"][name], state["last_day"] = mid, f"{now:%Y-%m-%d}"
    STATE.write_text(json.dumps(state, indent=1), "utf8")
    print("published", name, mid)
    left = sum(1 for d in QUEUE.glob("*") if (d / "caption.txt").exists() and d.name not in state["posted"])
    tell("Intel post is up", f"{name}. {left} left in the queue.", "white_check_mark", mid)


if __name__ == "__main__":
    main()
