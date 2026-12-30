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


class Skip(Exception):
    pass


def day(d):
    return f"{d.day} {d:%B %Y}"


def satellite(folder, now, state, handle):
    """Newest clear pass of the next place in line, beside a clear one from at least 20 days earlier."""
    from . import satellite as S
    seen = state["posted"]
    order = sorted(PLACES, key=lambda p: max((v["at"] for k, v in seen.items() if k.startswith(f"satellite-{p['id']}-")), default=""))
    W, H, M = 1080, 1350, 80
    stop = time.monotonic() + 300  # a slow server must not hold up the hourly run
    for p in order[:4]:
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
    fade = Image.linear_gradient("L").resize((W, H)).point(lambda v: min(255, max(0, round((v - 120) * 2.6))))
    apart = (t2.date() - t1.date()).days  # calendar days, to match the dates shown
    shots = {x["at"]: S.picture(x, b, W, H) for x in (a, o)}
    if any(S.hole(im) > .01 for im in shots.values()):
        raise Skip(f"part of the {p['id']} picture is missing")
    slides = []
    for i, (x, head, sub) in enumerate(((a, p["name"], f"Seen from space on {day(t2)}"),
                                        (o, f"The same place, {apart} days earlier", f"{day(t1)}. Swipe back and compare.")), 1):
        im = Image.composite(D.canvas(W, H), shots[x["at"]], fade)
        D.chip(im, (M, 80), day(datetime.fromisoformat(x["at"])).upper(), 34)
        y = D.write(im, (M, 975), head, 78, W - 2 * M, gap=1.08)
        D.write(im, (M, y + 14), sub, 34, W - 2 * M, "mono")
        D.footer(im, f"Copernicus Sentinel data {t2.year}", handle, f"{i}/3")
        slides.append(im)
    im = D.canvas(W, H)
    D.write(im, (M, 80), "WHY THIS PLACE", 30, W - 2 * M, "mono", D.HOT)
    y = D.write(im, (M, 150), p["why"], 70, W - 2 * M, gap=1.12)
    y = D.write(im, (M, y + 60), "What the pictures can show", 46, W - 2 * M, fill=D.HOT)
    D.write(im, (M, y + 20), "Large ships, docks, water and new building work. Each dot is 10 metres wide, so people, cars and small damage "
            "are invisible.", 40, W - 2 * M, "mono", D.INK, 1.35)
    D.footer(im, f"Copernicus Sentinel data {t2.year}", handle, "3/3")
    slides.append(im)
    for i, im in enumerate(slides, 1):
        im.save(folder / f"slide-{i}.jpg", quality=93, subsampling=0)
    (folder / "caption.txt").write_text(
        f"{p['name']}, seen from space on {day(t2)}, and {apart} days earlier.\n\n{p['why']}\n\n"
        "Swipe between the two pictures. What changed? Tell us in the comments.\n\nEach dot is 10 metres wide, so only large things show. "
        f"A difference between two pictures does not tell you why it happened.\n\nContains modified Copernicus Sentinel data {t2.year}.\n\n"
        "Send this to someone who loves maps.\n\n#osint #satellite #geopolitics #maps #shipping", "utf8")
    return f"satellite-{p['id']}-{a['at'][:10]}"


def timeline(topic):
    r = requests.get("https://api.gdeltproject.org/api/v2/doc/doc", headers=collect.UA, timeout=25,
                     params={"query": collect.TOPICS[topic], "mode": "timelinevol", "format": "json", "timespan": "7d"})
    r.raise_for_status()
    if not r.text.lstrip().startswith("{"):
        raise ValueError(r.text[:80])
    d = r.json()["timeline"][0]["data"]
    return [datetime.strptime(x["date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) for x in d], [x["value"] for x in d]


def pick_topic(recs, state):
    """The topic furthest from its week average that was not the subject of the last news post."""
    last = max(((v["at"], k) for k, v in state["posted"].items() if k.startswith("news-")), default=("", ""))[1]
    best = {}
    for r in recs[-48:]:  # about a day
        s = r["signals"].get("news", {})
        if s.get("status") == "ok" and s["data"]["week_mean"]:
            best[s["data"]["topic"]] = abs(s["data"]["last_6h"] / s["data"]["week_mean"] - 1)
    names = [t for t in collect.TOPICS if f"news-{t}-" not in last]
    return sorted(names, key=lambda t: -best.get(t, -1))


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
    W, H, M, FPS, DUR = 1080, 1920, 90, 30, 15
    w, box = W - 2 * M - 40, (M, 900, W - M, 1360)
    top = max(max(sm), mean) * 1.12 or 1
    span = (when[-1] - when[0]).total_seconds()
    xs = [box[0] + (box[2] - box[0]) * (t - when[0]).total_seconds() / span for t in when]  # by real time, so gaps show
    pts = [(x, box[3] - (box[3] - box[1]) * s / top) for x, s in zip(xs, sm)]
    ym = box[3] - (box[3] - box[1]) * mean / top
    base = D.canvas(W, H)
    D.chip(base, (M, 290), "NEWS RADAR", 34)
    y = D.write(base, (M, 390), head, 104, w, gap=1.06, hot=(topic,))
    D.write(base, (M, y + 24), "Last 24 hours against the 7-day average", 38, w, "mono", D.MUTE, 1.3)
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
    end = D.canvas(W, H)
    D.write(end, (M, 300), "WHAT IT MEANS", 34, w, "mono", D.HOT)
    y = D.write(end, (M, 370), "Attention, not events.", 118, w, gap=1.06)
    D.write(end, (M, y + 50), "This counts how much the world's media writes about a topic. Loud news is not always important, and quiet news is not "
            "always safe.", 46, w, "mono", D.INK, 1.35)
    D.footer(end, "Data: GDELT Project", handle, y=1500, x=M)
    colour = D.MUTE if flat else D.UP if pct > 0 else D.DOWN

    def frame(t):
        if t >= 10:
            return end
        im, q = base.copy(), min(1, max(0, (t - .6) / 4))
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
    from .post_index import sound
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        wav = Path(tmp) / "a.wav"
        sound(wav, DUR, [0, 4.6, 10])
        p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                              f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                              str(folder / "reel.mp4")], stdin=subprocess.PIPE)
        try:
            for i in range(DUR * FPS):
                t = i / FPS
                if i == 0 or t < 4.8 or 10 <= t < 10.04:
                    raw = frame(t).tobytes()
                p.stdin.write(raw)
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg failed")
    frame(9).save(folder / "cover.png")
    end.save(folder / "end.png")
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
    post_daily.build(res, at, folder, handle)
    return f"board-{now:%Y-%m-%d}"


MAKERS = {"news": news, "satellite": satellite, "board": board}
