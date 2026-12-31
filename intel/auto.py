"""Posts the robot makes by itself. Each maker fills a folder and returns a key for the state file, or raises Skip."""
import json
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import imageio_ffmpeg
import requests
from PIL import Image, ImageDraw

from . import analyse, collect
from . import design as D

PLACES = json.loads((collect.ROOT / "data" / "places.json").read_text("utf8"))
# The counted topics, and more that are only looked up when a piece is made, so the counted ones keep their full history
TOPICS = collect.TOPICS | {t: f"{t.lower()} (strike OR military)" for t in ("Israel", "Russia", "Venezuela", "Yemen")}


class Skip(Exception):
    pass


def day(d):
    return f"{d.day} {d:%B %Y}"


def satellite(folder, now, state, handle):
    """Reel: the newest clear pass of the next place in line, and how it differs from a clear one at least 20 days earlier. The place is the subject here."""
    from . import pieces as P, satellite as S
    seen = state["posted"]
    order = sorted(PLACES, key=lambda p: max((v["at"] for k, v in seen.items() if k.startswith(f"satellite-{p['id']}-")), default=""))
    R = P.Size(True)
    W, H = R.W, R.H
    stop = time.monotonic() + 300  # a slow server must not hold up the hourly run
    for p in order:  # all of them: some places stay under cloud for weeks
        if time.monotonic() > stop:
            raise Skip("satellite server too slow")
        b = S.box(p["lat"], p["lon"], p["km"], H / W)
        span = lambda x, y: (f"{now - timedelta(x):%Y-%m-%d}", f"{now - timedelta(y):%Y-%m-%d}")
        try:
            a = S.newest_clear(b, *span(14, 0))
            if not a or f"satellite-{p['id']}-{a['at'][:10]}" in seen:
                continue
            t2 = datetime.fromisoformat(a["at"])
            o = S.newest_clear(b, f"{t2 - timedelta(90):%Y-%m-%d}", f"{t2 - timedelta(20):%Y-%m-%d}")
        except requests.RequestException:
            continue
        if o:
            break
    else:
        raise Skip("no clear satellite pair")
    t1 = datetime.fromisoformat(o["at"])
    apart = (t2.date() - t1.date()).days  # calendar days, to match the dates shown
    big, before = S.picture(a, b, round(W * 1.15), round(H * 1.15)), S.picture(o, b, W, H)
    if any(S.hole(im) > .01 for im in (big, before)):
        raise Skip(f"part of the {p['id']} picture is missing")
    src, now_at, then_at = f"Copernicus Sentinel data {t2.year}", day(t2).upper(), day(t1).upper()
    P.reel(folder, [P.space(R, src, handle, big, now_at, p["name"], f"Seen from space on {day(t2)}"),
                    P.text(R, src, handle, "WHY THIS PLACE", p["why"]),
                    P.compare(R, src, handle, (before, then_at), (big.resize((W, H), Image.LANCZOS), now_at), "What changed?", f"{apart} days apart, the same place")], R)
    (folder / "caption.txt").write_text(
        f"{p['name']}, seen from space on {day(t2)}, and {apart} days earlier.\n\n{p['why']}\n\n"
        "The reel turns the earlier picture into the newer one. What changed? Tell us in the comments.\n\nEach dot is 10 metres wide, so only large things show. "
        f"A difference between two pictures does not tell you why it happened.\n\nContains modified Copernicus Sentinel data {t2.year}.\n\n"
        "Send this to someone who loves maps.\n\n#osint #satellite #geopolitics #maps #shipping", "utf8")
    return f"satellite-{p['id']}-{a['at'][:10]}"


def timeline(topic):
    r = requests.get("https://api.gdeltproject.org/api/v2/doc/doc", headers=collect.UA, timeout=25,
                     params={"query": TOPICS[topic], "mode": "timelinevol", "format": "json", "timespan": "7d"})
    r.raise_for_status()
    if not r.text.lstrip().startswith("{"):
        raise ValueError(r.text[:80])
    d = r.json()["timeline"][0]["data"]
    return [datetime.strptime(x["date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) for x in d], [x["value"] for x in d]


def pick_topic(recs, state):
    """The topic furthest from its week average, after leaving out the half that were the subject of a news piece most recently.
    A topic without a count is taken as average; between equals, the one used longest ago goes first."""
    used = {t: max((v["at"] for k, v in state["posted"].items() if k.startswith(f"news-{t}-")), default="") for t in TOPICS}
    last = sorted(filter(used.get, used), key=used.get)[-(len(TOPICS) // 2):]
    best = {}
    for r in recs[-48:]:  # about a day
        s = r["signals"].get("news", {})
        if s.get("status") == "ok" and s["data"]["week_mean"]:
            best[s["data"]["topic"]] = abs(s["data"]["last_6h"] / s["data"]["week_mean"] - 1)
    usual = sum(best.values()) / len(best) if best else 0
    return sorted((t for t in TOPICS if t not in last), key=lambda t: (-best.get(t, usual), used[t]))


def news(folder, now, state, handle):
    """Reel: how much of the world's news is about a topic, over seven days."""
    for topic in pick_topic(analyse.load(), state)[:2]:
        try:
            when, v = timeline(topic)
            break
        except (requests.RequestException, ValueError, KeyError, IndexError):
            continue
    else:
        raise Skip("news source silent")
    if len(v) < collect.WEEK_POINTS or datetime.now(timezone.utc) - when[-1] > timedelta(hours=12):
        raise Skip("news data old or incomplete")
    make_news(folder, topic, when, v, handle)
    return f"news-{topic}-{when[-1]:%Y-%m-%d}"


def make_news(folder, topic, when, v, handle):
    mean, recent = sum(v) / len(v), analyse.average(x for t, x in zip(when, v) if when[-1] - t < timedelta(hours=24))
    pct = round((recent / mean - 1) * 100) if mean else 0
    flat = abs(pct) < 10
    head = (f"{topic}: news coverage is steady." if flat else f"{topic} is {'up' if pct > 0 else 'down'} {abs(pct)}% in the news.")
    sm = [sum(v[max(0, i - 5):i + 1]) / len(v[max(0, i - 5):i + 1]) for i in range(len(v))]
    W, H, M, FPS, DUR = 1080, 1920, 90, 30, 10
    w, box = W - 2 * M - 40, (M, 900, W - M, 1360)
    top = max(max(sm), mean) * 1.12 or 1
    span = (when[-1] - when[0]).total_seconds()
    xs = [box[0] + (box[2] - box[0]) * (t - when[0]).total_seconds() / span for t in when]  # by real time, so gaps show
    pts = [(x, box[3] - (box[3] - box[1]) * s / top) for x, s in zip(xs, sm)]
    ym = box[3] - (box[3] - box[1]) * mean / top
    base = D.canvas(W, H)
    D.chip(base, (M, 290), "NEWS RADAR", 34)
    y = D.write(base, (M, 390), head, 104, w, gap=1.06, hot=(topic,))
    line, y1 = "The last 24 hours, against the average of the last 7 days.", y + 24
    D.footer(base, "Data: GDELT Project", handle, y=1500, x=M)
    d, f = ImageDraw.Draw(base), D.font("mono", 28)
    x24 = box[2] - (box[2] - box[0]) * 86400 / span
    d.rectangle((x24, box[1], box[2], box[3]), fill="#1d2027")
    d.text((x24 + 8, box[1] + 8), "24 h", font=f, fill=D.MUTE)
    d.line((box[0], box[3], box[2], box[3]), fill=D.MUTE, width=2)
    for x in range(round(box[0]), round(box[2]), 22):
        d.line((x, ym, x + 11, ym), fill=D.MUTE, width=3)
    lab = "7-day average"  # a key above the chart, where the line can never cross it
    lx = box[2] - d.textlength(lab, font=f)
    d.text((lx, box[1] - 46), lab, font=f, fill=D.MUTE)
    for x in (lx - 62, lx - 40):
        d.line((x, box[1] - 28, x + 12, box[1] - 28), fill=D.MUTE, width=3)
    for i, t in enumerate(when):
        if t.hour == 0 and pts[i][0] < box[2] - 60:
            d.text((pts[i][0], box[3] + 14), f"{t:%a}", font=f, fill=D.MUTE)
    colour = D.MUTE if flat else D.UP if pct > 0 else D.DOWN

    def frame(t):
        im, q = base.copy(), min(1, max(0, (t - .6) / 4))
        D.write(im, (M, y1), line, 38, w, "mono", D.MUTE, 1.3, shown=round(len(line) * (t - .3) / 1.8) if t < 2.1 else None)
        n = max(2, round(len(pts) * q))
        d = ImageDraw.Draw(im)
        if q > 0:
            d.line(pts[:n], fill=D.INK, width=6, joint="curve")
            x, y = pts[n - 1]
            d.ellipse((x - 13, y - 13, x + 13, y + 13), fill=D.HOT, outline=D.BG, width=4)
        if q == 1 and not flat:
            D.arrow(im, M, 800, 52, pct > 0)
            d.text((M + 72, 782), f"{pct:+d}%", font=D.font("bold", 76), fill=colour)
        return im
    from . import sounds
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        wav = Path(tmp) / "a.wav"
        sounds.track(wav, DUR, [4.6], [(.3, 1.8)])
        p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                              f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                              str(folder / "reel.mp4")], stdin=subprocess.PIPE)
        try:
            for i in range(DUR * FPS):
                t = i / FPS
                if i == 0 or t < 4.8:
                    raw = frame(t).tobytes()
                p.stdin.write(raw)
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg failed")
    frame(9).save(folder / "cover.png")
    move = "about the same as" if flat else f"{abs(pct)}% {'above' if pct > 0 else 'below'}"
    (folder / "caption.txt").write_text(
        f"{head}\n\nIn the 24 hours to {when[-1]:%H:%M} UTC on {day(when[-1])}, the share of world news about {topic} and military action was {move} "
        "its 7-day average.\n\nThis measures attention, not events. It does not say what will happen next.\n\n"
        f"Source: GDELT Project, which monitors news sites worldwide.\n\nSend this to someone who follows {topic} closely.\n"
        f"Is the coverage too much, or too little?\n\n#osint #geopolitics #{topic.lower()} #worldnews #dataanalysis", "utf8")


def board(folder, now, state, handle):
    from . import post_daily
    recs = analyse.load()
    at = datetime.fromisoformat(recs[-1]["at"])
    res = analyse.judge(recs, at)
    if not analyse.ready(res):
        raise Skip("still learning what is normal")
    post_daily.build(recs, res, at, folder, handle)
    return f"board-{now:%Y-%m-%d}"


MAKERS = {"news": news, "satellite": satellite, "board": board}
