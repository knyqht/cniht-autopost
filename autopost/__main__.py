"""CLI.

  python -m autopost preview [--n 6]       render the next N pieces into previews/ (no posting)
  python -m autopost run [--dry-run]       post whatever slot is due now (used by GitHub Actions)
  python -m autopost run --force post|reel post one piece right now
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import requests

from . import render
from .instagram import Instagram, host_on_github

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "config.toml").read_text("utf8"))
QUOTES = json.loads((ROOT / "data" / "quotes.json").read_text("utf8"))
STATE_PATH = ROOT / "state.json"


def load_state():
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text("utf8"))
    return {"used": [], "days": {}, "attempts": {}, "log": []}


def save_state(st):
    keep = sorted(st["days"])[-7:]
    st["days"] = {d: st["days"][d] for d in keep}
    st["log"] = st["log"][-200:]
    STATE_PATH.write_text(json.dumps(st, indent=1), "utf8")


def next_quote(st, skip=()):
    order = [q["id"] for q in QUOTES]
    np.random.default_rng(int(CONFIG.get("shuffle_seed", 7))).shuffle(order)
    used = set(st["used"]) | set(skip)
    free = [i for i in order if i not in used]
    if not free:  # every quote used: start a new cycle
        st["used"] = []
        free = [i for i in order if i not in skip] or order
    return next(q for q in QUOTES if q["id"] == free[0])


# Instagram ranks reels mostly on watch time, sends (DM shares) and likes, so every caption invites a send
# and a comment. Lines rotate so captions don't repeat word for word.
SEND_LINES = [
    "Send this to someone who needs it today.",
    "Share this with a friend who would understand.",
    "Send this to the person you thought of while reading it.",
    "Pass it on to someone having a hard week.",
    "Save it for later, and send it to one friend.",
]
ASK_LINES = [
    "Do you agree with {a}? Tell me in the comments.",
    "What does this mean to you? One word in the comments.",
    "Which line stayed with you?",
    "Would {a} be right about this today?",
    "Have you lived this? Share it below.",
]


def caption(q):
    src = f"— {q['author']}, {q['work']}"
    if q.get("translator"):
        src += f" (tr. {q['translator']})"
    k = sum(map(ord, q["id"]))
    send = SEND_LINES[k % len(SEND_LINES)]
    ask = ASK_LINES[(k // len(SEND_LINES)) % len(ASK_LINES)].format(a=q["author"].split()[-1])
    tags = CONFIG.get("hashtags", "").split()
    author_tag = "#" + "".join(ch for ch in q["author"].lower().replace("the ", "") if ch.isalnum())
    if author_tag not in tags:
        tags.append(author_tag)
    tags = " ".join(tags[:5])  # Instagram allows at most 5
    return f"{q['text']}\n\n{src}\n\n{send}\n{ask}\n\n{tags}"


def make(kind, q, seed, out_dir: Path) -> Path:
    handle = CONFIG.get("handle", "")
    if kind == "post":
        return render.render_post(q, seed, out_dir / f"{q['id']}-{seed}.jpg", handle)
    return render.render_reel(q, seed, out_dir / f"{q['id']}-{seed}.mp4", handle,
                              CONFIG.get("music_library_chance", 0.6))


def cmd_preview(n):
    st = load_state()
    out = ROOT / "previews"
    out.mkdir(exist_ok=True)
    pattern = CONFIG["pattern"]
    taken = []
    for i in range(n):
        q = next_quote(st, taken)
        taken.append(q["id"])
        kind = pattern[i % len(pattern)]
        p = make(kind, q, int(datetime.now().timestamp()) + i, out)
        (p.with_suffix(".txt")).write_text(caption(q), "utf8")
        print(f"{kind:5} {q['id']:7} -> {p.relative_to(ROOT)}")


def notify(title, msg, tags="", click=""):
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    h = {"Title": title, "Tags": tags}
    if click:
        h["Click"] = click
    try:
        requests.post(f"{server}/{topic}", data=msg.encode("utf8"), headers=h, timeout=20)
    except requests.RequestException as e:
        print(f"ntfy failed: {safe_error(e)}", file=sys.stderr)


def safe_error(e) -> str:
    """Error text without secrets: network errors quote the full URL, and state.json is public."""
    msg = str(e)
    for name in ("IG_ACCESS_TOKEN", "GITHUB_TOKEN", "NTFY_TOPIC"):
        if os.environ.get(name):
            msg = msg.replace(os.environ[name], "***")
    return msg


def permalink(media_id):
    try:
        ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], CONFIG.get("api_version", "v23.0"))
        return ig._call("GET", media_id, fields="permalink").get("permalink", "")
    except Exception:
        return ""


def publish(kind, q, path: Path) -> str:
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], CONFIG.get("api_version", "v23.0"))
    cap = caption(q)
    if kind == "post":
        url = host_on_github(path, path.name)
        return ig.post_image(url, cap)
    return ig.post_reel(path, cap, render.cover_offset_ms(q["text"], bool(q.get("hook"))),
                        fallback_url=lambda: host_on_github(path, path.name))


def cmd_run(dry=False, force=None):
    tz = ZoneInfo(CONFIG.get("timezone", "UTC"))
    now = datetime.now(tz)
    today = now.strftime("%Y-%m-%d")
    st = load_state()
    done = st["days"].setdefault(today, {})
    if force:
        slot, kind = "manual-" + now.strftime("%H%M"), force
    else:
        slot = None
        for i, (hhmm, kind) in enumerate(zip(CONFIG["slots"], CONFIG["pattern"])):
            h, m = map(int, hhmm.split(":"))
            at = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if hhmm in done or at > now:  # slots are keyed by their time, so the list can change safely
                continue
            if now - at > timedelta(hours=CONFIG.get("max_late_hours", 2)):
                done[hhmm] = "skipped:late"
                continue
            slot = hhmm
            break
        if slot is None:
            save_state(st)
            print(f"{now:%H:%M} {CONFIG['timezone']}: nothing due")
            return
        kind = dict(zip(CONFIG["slots"], CONFIG["pattern"]))[slot]
    q = next_quote(st)
    seed = int(now.timestamp())
    print(f"slot {slot}: {kind} with {q['id']}")
    with tempfile.TemporaryDirectory() as tmp:
        path = make(kind, q, seed, Path(tmp))
        if dry:
            print("dry run, not publishing")
            print(caption(q))
            return
        key = f"{today}:{slot}"
        try:
            media_id = publish(kind, q, path)
        except Exception as err:  # keep the slot open for the next hourly run
            e = safe_error(err)
            st["attempts"][key] = st["attempts"].get(key, 0) + 1
            if st["attempts"][key] >= 3:
                done[slot] = f"failed:{e}"[:300]
            st["log"].append(f"{now:%Y-%m-%d %H:%M} FAIL {kind} {q['id']}: {e}"[:400])
            save_state(st)
            final = st["attempts"][key] >= 3
            notify(f"Autopost {kind} failed" + (" - slot skipped" if final else " - will retry"),
                   f"{q['id']}: {e}"[:500], "warning")
            print(f"publish failed: {e}", file=sys.stderr)
            sys.exit(1)
    done[slot] = f"{kind}:{q['id']}:{media_id}"
    st["used"].append(q["id"])
    st["log"].append(f"{now:%Y-%m-%d %H:%M} OK {kind} {q['id']} {media_id}")
    save_state(st)
    print(f"published {media_id}")
    notify(f"Posted {kind}", f"{q['text']}\n- {q['author']}", "white_check_mark", permalink(media_id))
    left = sum(x["id"] not in st["used"] for x in QUOTES)
    if left in (40, 20, 8):  # the weekly top-up should have come long before this
        notify("Quotes are running low", f"{left} left, about {left // len(CONFIG['slots'])} days. Then they start to repeat.", "warning")


def main():
    ap = argparse.ArgumentParser(prog="autopost")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preview")
    p.add_argument("--n", type=int, default=6)
    r = sub.add_parser("run")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--force", choices=["post", "reel"])
    a = ap.parse_args()
    if a.cmd == "preview":
        cmd_preview(a.n)
    else:
        cmd_run(a.dry_run, a.force)


if __name__ == "__main__":
    main()
