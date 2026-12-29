"""Hourly job: collect, track results, then publish at most one piece a day. Rules: intel/ROBOT.md.  python -m intel.run

queue/NAME/ holds an approved piece: caption.txt plus reel.mp4, or slide-1.jpg, slide-2.jpg... It is published as is.
"""
import json
import os
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import auto, check, collect, track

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


def client(cfg):
    from autopost.instagram import Instagram
    return Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], cfg["api_version"])


def load_state():
    st = {"posted": {}, "tries": {}, "last_day": "", "last_report": ""}
    if STATE.exists():
        st |= json.loads(STATE.read_text("utf8"))
    for k, v in st["posted"].items():
        if isinstance(v, str):  # written by the first version
            st["posted"][k] = {"id": v, "at": st["last_day"] + "T14:00:00+00:00"}
    return st


def make(tmp, now, state, cfg):
    """The next approved piece, or the first format that has good data and passes the checks."""
    piece = next_piece(state)
    if piece and not (bad := check.problems(piece)):
        return piece.name, piece, True
    notes = [f"{piece.name}: {', '.join(bad)}"] if piece else []
    for f in track.order(list(auto.MAKERS), state, track.load(), now):
        folder = Path(tmp) / f
        folder.mkdir()
        try:
            name = auto.MAKERS[f](folder, now.astimezone(timezone.utc), state, cfg["handle"])
        except auto.Skip as e:
            notes.append(f"{f}: {e}")
            continue
        except Exception as e:  # one broken format must not stop the others
            notes.append(f"{f} broke: {type(e).__name__}: {e}"[:200])
            continue
        bad = check.problems(folder)
        if name in state["posted"] or state["tries"].get(name, 0) >= TRIES:
            bad.append("already posted or given up on")
        if not bad:
            return name, folder, False
        notes.append(f"{f}: {', '.join(bad)}")
    print("nothing to post:", "; ".join(notes))
    return None


def main(cfg=CFG, now=None):
    collect.save(collect.run())
    now = now or datetime.now(ZoneInfo(cfg["timezone"]))
    state, today = load_state(), f"{now:%Y-%m-%d}"
    save = lambda: STATE.write_text(json.dumps(state, indent=1), "utf8")
    if state["posted"]:
        try:
            if bad := track.update(client(cfg), state):
                print("results not readable for", bad, "posts")
        except Exception as e:
            print("tracking failed:", type(e).__name__)
    if now.weekday() == 6 and now.hour >= 10 and state["posted"] and state["last_report"] != today:
        tell("Intel: this week's results", track.report(track.load(), now.astimezone(timezone.utc)), "bar_chart")
        state["last_report"] = today
        save()
    if not cfg["live"]:
        return print("collected; posting is switched off")
    if not due(now, state, cfg):
        return print("collected; nothing due")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = make(tmp, now, state, cfg)
        if not made:
            if now.hour >= 23:
                tell("Intel: no post today", "No format had good enough data. It will try again tomorrow.", "zzz")
            return
        name, folder, queued = made
        try:
            mid = publish(folder, name, cfg, in_repo=queued)
        except Exception as e:
            from autopost.__main__ import safe_error
            err = safe_error(e)[:300]
            state["tries"][name] = state["tries"].get(name, 0) + 1
            save()
            tell(f"Intel post failed ({state['tries'][name]} of {TRIES})", f"{name}: {err}", "warning")
            sys.exit(f"publish failed: {err}")
    state["posted"][name] = {"id": mid, "at": now.astimezone(timezone.utc).isoformat(timespec="seconds")}
    state["last_day"] = today
    save()
    print("published", name, mid)
    tell("Intel post is up", name, "white_check_mark", mid)


if __name__ == "__main__":
    main()
