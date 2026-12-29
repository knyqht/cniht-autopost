"""Explainer: does the Pizza Index work?  python -m intel.post_index [carousel|reel]"""
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from . import design as D
from .events import pizza

ROOT = D.ROOT
OUT = ROOT / "previews" / "pizza-index"
S = json.loads((ROOT / "data" / "studies" / "pizza_index.json").read_text("utf8"))
EP, N, MID = S["episodes"], len(S["episodes"]), S["midday"]
COUNT = [sum(e["hour"] == h for e in EP) for h in range(24)]
LUNCH = set(range(10, 15))
PHOTO = ROOT / "assets" / "photos" / "pentagon-usgs.jpg"
HANDLE = "@cniht"
SRC = "Data: Pentagon Pizza Alert"

CAPTION = f"""Does the Pentagon Pizza Index work? We counted.

A tracker recorded crowd levels at places near the Pentagon for {S['days']} days in 2026 and published {N} unusual spikes. {MID} of the {N} began between 10 am and 3 pm. The biggest came on the Fourth of July.

We also checked two dated US operations. The list shows a spike just before the strikes in Syria on 10 January 2026, and none just before the strikes on Iran on 28 February 2026. A match like that happens on 37% of days by luck.

The tracker's own conclusion: it does not work as a warning sign.

What it measures is phones in or near a restaurant, from Google's crowd data. It does not see orders, deliveries or who is eating.

Source: pentagonpizzaalert.com/history (January to July 2026). The {MID} of {N} is our own count from its published list. Strike dates: Council on Foreign Relations. Photo: US Geological Survey.

Send this to someone who believes in the Pizza Index.
Which signal should we test next?

#osint #pentagon #geopolitics #pizzaindex #dataanalysis"""


def carousel():
    OUT.mkdir(parents=True, exist_ok=True)
    W, H, M = 1080, 1350, 80
    w = W - 2 * M
    s = []
    im = D.photo(PHOTO, W, H, .3)
    D.chip(im, (M, 80), "SIGNAL TEST 01", 30)
    y = D.write(im, (M, 790), "Does the Pizza Index work?", 112, w, hot=("Pizza", "Index"), gap=1.05)
    D.write(im, (M, y + 28), f"{S['days']} days. {N} spikes. We counted when they happened.", 42, w, "mono")
    D.footer(im, "Photo: USGS", HANDLE, "1/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE THEORY", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Late nights at the Pentagon mean more pizza.", 78, w, gap=1.1)
    y = D.write(im, (M, y + 50), "So a busy pizzeria near the building could hint that something is coming.", 42, w, "mono", D.MUTE, 1.35)
    y = D.write(im, (M, y + 70), "What it really measures", 48, w)
    D.write(im, (M, y + 22), "Google's estimate of how crowded a place is, from phones. Not orders. Not deliveries. "
            "Not who is eating.", 42, w, "mono", D.INK, 1.35)
    D.footer(im, SRC, HANDLE, "2/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE TEST", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), f"{MID} of {N} spikes began between 10am and 3pm.", 70, w, gap=1.1, hot=(str(MID),))
    D.write(im, (M, y + 18), "Spikes by starting hour, Washington time", 34, w, "mono", D.MUTE)
    D.hours(im, (M, 590, W - M, 1100), COUNT, LUNCH)
    D.footer(im, SRC, HANDLE, "3/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE BIGGEST FIVE", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "The top spike was the Fourth of July.", 74, w, gap=1.1, hot=("Fourth", "July"))
    y += 60
    d = ImageDraw.Draw(im)
    for i, e in enumerate(EP[:5]):
        d.line((M, y, W - M, y), fill=D.LINE, width=2)
        d.text((M, y + 34), e["date"].replace(", 2026", ""), font=D.font("bold", 46), fill=D.HOT if i == 0 else D.INK)
        t = f"{e['day']} {e['time']}"
        d.text((M + 430, y + 42), t, font=D.font("mono", 36), fill=D.MUTE)
        f, t, b = D.font("mono", 40), str(e["peak"]), f" vs {e['normal']:g}"
        x = W - M - f.getlength(" vs 00.0")
        d.text((x, y + 38), b, font=f, fill=D.MUTE)
        d.text((x - f.getlength(t), y + 38), t, font=f, fill=D.UP)
        D.arrow(im, x - f.getlength(t) - 40, y + 44, 26)
        y += 124
    D.write(im, (M, y + 20), "Index score at the peak vs normal for that hour", 30, w, "mono", D.MUTE)
    D.footer(im, SRC, HANDLE, "4/6")
    s.append(im)

    ev = pizza()
    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE REAL EVENTS", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Did it see the strikes coming?", 78, w, gap=1.1) + 60
    d = ImageDraw.Draw(im)
    for r in ev["rows"]:
        up = bool(r["spikes"])
        d.line((M, y, W - M, y), fill=D.LINE, width=2)
        D.write(im, (M, y + 28), r["event"], 44, w)
        D.write(im, (M, y + 92), {"2026-01-10": "10 January", "2026-02-28": "28 February"}[r["date"]], 34, w, "mono", D.MUTE)
        D.arrow(im, M, y + 160, 30, up)
        d.text((M + 48, y + 150), "Spike in the 2 days before" if up else "No spike in the 2 days before",
               font=D.font("bold", 40), fill=D.UP if up else D.DOWN)
        y += 240
    d.line((M, y, W - M, y), fill=D.LINE, width=2)
    D.write(im, (M, y + 34), f"Pure luck would match {ev['chance']:.0%} of days. One out of {ev['of']} proves nothing.", 40, w, "mono", D.INK, 1.35)
    D.footer(im, "Dates: CFR", HANDLE, "5/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE VERDICT", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Mostly, it found lunch.", 104, w, gap=1.05, hot=("lunch",))
    y = D.write(im, (M, y + 50), "The tracker's own authors say it does not work as a warning sign.", 44, w, "mono", D.INK, 1.35)
    y = D.write(im, (M, y + 60), "How we will use it", 48, w)
    D.write(im, (M, y + 22), "Never alone. Only next to other signals, with the time of every reading, "
            "including the nights when nothing happened.", 42, w, "mono", D.MUTE, 1.35)
    D.footer(im, SRC, HANDLE, "6/6")
    s.append(im)
    for i, im in enumerate(s, 1):
        im.save(OUT / f"slide-{i}.jpg", quality=94, subsampling=0)
    (OUT / "caption.txt").write_text(CAPTION, "utf8")
    sheet = Image.new("RGB", (6 * 432 + 50, 540), "#444")
    for i, im in enumerate(s):
        sheet.paste(im.resize((432, 540), Image.LANCZOS), (i * 442, 0))
    sheet.save(OUT / "sheet.png")


def sound(path, dur, hits, sr=48000):
    """Quiet low drone with a soft knock on each scene change. Generated here, so nobody else's music is used."""
    t = np.arange(int(dur * sr)) / sr
    a = sum(g * np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * r * t)) for f, g, r in
            ((55, .5, .07), (82.4, .28, .05), (110, .16, .11), (164.8, .06, .09)))
    a *= .32 * np.minimum(1, t / 1.5) * np.minimum(1, (dur - t) / 1.5)
    for h in hits:
        k = t >= h
        u = t[k] - h
        a[k] += .5 * np.exp(-u * 7) * np.sin(2 * np.pi * (48 * u + 5 * (1 - np.exp(-u * 18))))
    a = np.tanh(a) * .8
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(sr)
        f.writeframes((a * 32767).astype("<i2").tobytes())


def reel():
    OUT.mkdir(parents=True, exist_ok=True)
    W, H, M, FPS = 1080, 1920, 90, 30
    w = W - 2 * M - 40
    cuts = [0, 3.6, 8.0, 14.5, 20.0]
    base = D.photo(PHOTO, round(W * 1.12), round(H * 1.12), .35)
    ease = lambda v: 1 - (1 - min(1, max(0, v))) ** 3

    def still(n):
        im = D.canvas(W, H)
        if n == 1:
            D.write(im, (M, 300), "THE THEORY", 34, w, "mono", D.HOT)
            y = D.write(im, (M, 370), "Late nights at the Pentagon mean more pizza.", 88, w, gap=1.1)
            D.write(im, (M, y + 50), "But the index only sees phones near a restaurant. Not orders. Not who is eating.",
                    46, w, "mono", D.MUTE, 1.35)
        if n == 2:
            D.write(im, (M, 300), f"{N} SPIKES IN {S['days']} DAYS", 34, w, "mono", D.HOT)
            D.write(im, (M, 370), f"{MID} of {N} began between 10am and 3pm.", 72, w, gap=1.1, hot=(str(MID),))
            D.write(im, (M, 690), "By starting hour, Washington time", 34, w, "mono", D.MUTE)
        if n == 3:
            D.write(im, (M, 300), "THE VERDICT", 34, w, "mono", D.HOT)
            y = D.write(im, (M, 370), "Mostly, it found lunch.", 128, w, gap=1.05, hot=("lunch",))
            y = D.write(im, (M, y + 50), "Biggest spike: the Fourth of July.", 50, w, "mono", D.INK, 1.35)
            D.write(im, (M, y + 30), "The tracker's own authors say it does not work as a warning sign.", 46, w, "mono", D.MUTE, 1.35)
        D.footer(im, SRC, HANDLE, y=1500, x=M)
        return im
    stills = {n: still(n) for n in (1, 2, 3)}
    blank = D.canvas(W, H)

    def frame(t):
        n = max(i for i, c in enumerate(cuts[:-1]) if t >= c)
        u = t - cuts[n]
        if n == 0:
            z = u / cuts[1]
            x, y = round((base.width - W) * z), round((base.height - H) * (1 - z) * .6)
            im = base.crop((x, y, x + W, y + H))
            D.chip(im, (M, 300), "SIGNAL TEST 01", 34)
            y = D.write(im, (M, 900), "Does the Pizza Index work?", 124, w, hot=("Pizza", "Index"), gap=1.05)
            if u > .7:
                D.write(im, (M, y + 30), f"{S['days']} days of data. We counted.", 46, w, "mono", D.INK, 1.3)
            D.footer(im, "Photo: USGS", HANDLE, y=1500, x=M)
            return im
        im = stills[n].copy()
        if n == 2:
            D.hours(im, (M, 850, W - M, 1370), COUNT, LUNCH, (u - .4) / 2.6)
        return Image.blend(blank, im, ease(u / .35)) if u < .35 else im
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        sound(wav, cuts[-1], cuts[:-1])
        p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt",
                              "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264",
                              "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                              "-shortest", "-movflags", "+faststart", str(OUT / "reel.mp4")], stdin=subprocess.PIPE)
        last = key = None
        try:
            for i in range(int(cuts[-1] * FPS)):
                t = i / FPS
                n = max(k for k, c in enumerate(cuts[:-1]) if t >= c)
                moving = n == 0 or t - cuts[n] < (3.2 if n == 2 else .4)
                if moving or key != n:
                    last = frame(t).tobytes()
                key = None if moving else n
                p.stdin.write(last)
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg failed")
    sheet = Image.new("RGB", (5 * 405 + 40, 720), "#444")
    for i, t in enumerate((2, 6, 9.4, 13, 18)):
        sheet.paste(frame(t).resize((405, 720), Image.LANCZOS), (i * 415, 0))
    sheet.save(OUT / "reel-sheet.png")


if __name__ == "__main__":
    {"carousel": carousel, "reel": reel}[sys.argv[1]]()
