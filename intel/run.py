"""At every run (GitHub is asked for two an hour and gives about one): collect, keep the watch list and the forecasts up to date, track results, hand over an alert piece at once if something
stands out, and one normal piece from each time in post_at (or post them, if autopost is on). Rules: intel/ROBOT.md.  python -m intel.run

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

from . import alert, analyse, arms, auto, check, collect, deliver, forecast, track, unit, watch

CFG = tomllib.loads((collect.ROOT / "intel.toml").read_text("utf8"))
STATE = collect.ROOT / "data" / "intel_state.json"
QUEUE = collect.ROOT / "queue"
TRIES = 3


def done(entry, cfg):
    """Handed over as a zip, or already on Instagram when autopost is on."""
    return bool(entry) and (cfg.get("autopost", False) or "zip" in entry)


def due(now, state, cfg):
    """The time in post_at whose piece is still to be made, as "2026-12-31 19:30", or None. A time that found nothing is dropped when the next one comes.
    The very first piece goes out straight away."""
    today, last = f"{now:%Y-%m-%d}", state["last_day"]
    slot = max((f"{today} {t}" for t in cfg["post_at"] if t <= f"{now:%H:%M}"), default=None)
    if not any(done(p, cfg) for n, p in state["posted"].items() if not n.startswith("alert-")):
        return slot or today + " 00:00"
    return slot if slot and last != today and last < slot else None  # only a date: from when there was one piece a day


def next_piece(state, cfg):
    for d in sorted(p for p in QUEUE.glob("*") if (p / "caption.txt").exists()):
        if not done(state["posted"].get(d.name), cfg) and state["tries"].get(d.name, 0) < TRIES:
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
    piece = next_piece(state, cfg)
    if piece and not (bad := check.problems(piece)):
        return piece.name, piece, True
    notes = [f"{piece.name}: {', '.join(bad)}"] if piece else []
    for f in auto.order(state, now.astimezone(timezone.utc)):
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
        bad = check.problems(folder, own=True)
        if name in state["posted"] or state["tries"].get(name, 0) >= TRIES:
            bad.append("already posted or given up on")
        if not bad:
            return name, folder, False
        notes.append(f"{f}: {', '.join(bad)}")
    print("nothing to post:", "; ".join(notes))
    return None


def hand_over(name, folder, queued, state, cfg, now, save, urgent=False):
    """Zip and phone alert, or Instagram when autopost is on. False if it failed; it is tried again next time, up to TRIES."""
    try:
        if cfg.get("autopost", False):
            got = {"id": publish(folder, name, cfg, in_repo=queued)}
        else:
            got = deliver.deliver(folder, name, urgent)
    except Exception as e:
        from autopost.__main__ import safe_error
        state["tries"][name] = state["tries"].get(name, 0) + 1
        save()
        tell(f"Intel piece failed ({state['tries'][name]} of {TRIES})", f"{name}: {safe_error(e)[:300]}", "warning")
        return False
    state["posted"][name] = {"at": now.astimezone(timezone.utc).isoformat(timespec="seconds")} | state["posted"].get(name, {}) | got
    save()
    print("handed over" if "zip" in got else "published", name, got.get("zip") or got["id"])
    if "id" in got:
        tell("Intel post is up", name, "white_check_mark", got["id"])
    return True


def instant(state, cfg, now, save):
    """Something stands out in the newest readings: make and hand over its piece straight away. An event that turns out too thin makes room for the next."""
    recs, at = analyse.load(), now.astimezone(timezone.utc)
    for _ in range(3):
        found = alert.find(recs, state, at, cfg["alerts_a_day"])
        if not found:
            return
        name, event = found
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            try:
                alert.build(event, state, at, Path(tmp), cfg["handle"])
            except auto.Skip as e:
                print("alert not made:", name, e)
                state["tries"][name] = TRIES  # not again today
                save()
                continue
            except Exception as e:  # tried again at the next runs, and the owner hears of it once
                state["tries"][name] = state["tries"].get(name, 0) + 1
                save()
                print("alert broke:", name, type(e).__name__, str(e)[:120])
                if state["tries"][name] == TRIES:
                    tell("Intel alert given up", f"{name}: {type(e).__name__}. The normal pieces are not affected.", "warning")
                continue
            if bad := check.problems(Path(tmp), own=True):
                state["tries"][name] = TRIES  # the same words would fail again
                save()
                return tell("Intel alert held back", f"{name}: {', '.join(bad)}", "warning")
            return hand_over(name, Path(tmp), False, state, cfg, now, save, urgent=True)


def on_request(state, cfg, now, save):
    """Pieces the owner asked for in intel.toml, each made once, at the next run."""
    for ask in cfg.get("asked", []):
        c, key = ask.split()[0], "asked " + ask
        if ask.split()[1] > f"{now.astimezone(timezone.utc):%Y-%m-%d}":  # not before its day, so no try is wasted
            continue
        if key in state.get("asked", []) or state["tries"].get(key, 0) >= TRIES:
            continue
        state["tries"][key] = state["tries"].get(key, 0) + 1
        save()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            name, guess = unit.asked(Path(tmp), now.astimezone(timezone.utc), state, cfg["handle"], c)
            if bad := check.problems(Path(tmp), own=True):
                print("asked piece held back:", ", ".join(bad))
                if state["tries"][key] == TRIES:
                    tell("Intel: the piece you asked for was held back", f"{ask}: {', '.join(bad)}", "warning")
                continue
            if hand_over(name, Path(tmp), False, state, cfg, now, save):
                state.setdefault("asked", []).append(key)
                save()
                book = forecast.load()
                forecast.save(book | {name: guess})


def upkeep(now):
    """The unit's own files: official lists every three hours, arms notices once a day, forecasts every time. One that fails waits for the next run."""
    def step(what, fn):
        try:
            return fn()
        except Exception as e:
            print("upkeep failed:", what, type(e).__name__, str(e)[:120])

    def lists():
        w = watch.load()
        if watch.old(w, now):
            watch.save(watch.update(now, w)[0])

    def sales():
        s = arms.load()
        if s.get("looked", "") != f"{now:%Y-%m-%d}":
            new = arms.update(s)
            s["looked"] = f"{now:%Y-%m-%d}"
            arms.save(s)
            print("new arms notices:", len(new))

    def forecasts():
        recs, w, s, book = analyse.load(), watch.load(), forecast.strikes(), forecast.load()
        done = forecast.settle(book, recs, w, now)
        grew = forecast.learn(s, book, recs, now)
        new = forecast.plan(book, w, now, s)
        if grew:
            forecast.keep(s)
        if done or new:
            forecast.save(book)
            watch.save(w)  # a settled flight ban is noted there too
            print("forecasts: new", len(new), "settled", len(done))
    for what, fn in (("official lists", lists), ("arms notices", sales), ("forecasts", forecasts)):
        step(what, fn)


def main(cfg=CFG, now=None):
    collect.save(collect.run())
    now = now or datetime.now(ZoneInfo(cfg["timezone"]))
    upkeep(now.astimezone(timezone.utc))
    state, today = load_state(), f"{now:%Y-%m-%d}"
    save = lambda: STATE.write_text(json.dumps(state, indent=1), "utf8")
    if state["posted"]:
        try:
            ig = client(cfg)
            if track.find(ig, state):
                save()
            if bad := track.update(ig, state):
                print("results not readable for", bad, "posts")
        except Exception as e:
            print("tracking failed:", type(e).__name__)
    if now.weekday() == 6 and now.hour >= 10 and state["posted"] and state["last_report"] != today:
        tell("Intel: this week's results", track.report(track.load(), now.astimezone(timezone.utc)), "bar_chart")
        state["last_report"] = today
        save()
    if not cfg["live"]:
        return print("collected; posting is switched off")
    try:
        instant(state, cfg, now, save)
    except Exception as e:  # must never stop the normal piece
        print("alert failed:", type(e).__name__, e)
        tell("Intel alert broke", f"{type(e).__name__}. The normal pieces are not affected.", "warning")
    try:
        on_request(state, cfg, now, save)
    except Exception as e:
        print("asked piece failed:", type(e).__name__, e)
        if all(state["tries"].get("asked " + a, 0) >= TRIES for a in cfg.get("asked", [])):
            tell("Intel: the piece you asked for could not be made", f"{type(e).__name__}: {e}"[:200], "warning")
    slot = due(now, state, cfg)
    if not slot:
        return print("collected; nothing due")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        made = make(tmp, now, state, cfg)
        if not made:
            if now.hour >= 23 and state.get("quiet") != today:
                state["quiet"] = today
                tell("Intel: no evening piece", "No format had good enough data. It will try again tomorrow.", "zzz")
            return save()  # also which leads were weighed
        name, folder, queued = made
        if not hand_over(name, folder, queued, state, cfg, now, save):
            sys.exit("failed: " + name)
    state["last_day"] = slot
    save()


if __name__ == "__main__":
    main()
