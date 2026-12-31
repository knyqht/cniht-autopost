"""Pages for alert pieces. Each maker returns draw(q, z): q runs 0..1 while the page builds up, z runs 0..1 over the whole scene.
The same pages become carousel slides (1080x1350, finished state) or reel scenes (1080x1920, moving)."""
import shutil
import subprocess
import tempfile
from datetime import timedelta
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from . import design as D

FPS = 30
CHROMES = ("google-chrome", "chromium", "C:/Program Files/Google/Chrome/Application/chrome.exe")


class Size:
    def __init__(s, reel):
        s.reel, s.W, s.H = reel, 1080, 1920 if reel else 1350
        s.M, s.top, s.bottom = (90, 290, 1440) if reel else (80, 80, 1200)
        s.w = s.W - 2 * s.M - (40 if reel else 0)  # reels keep clear of the buttons on the right

    def page(s, label, source, handle):
        im = D.canvas(s.W, s.H)
        D.write(im, (s.M, s.top), label, 30, s.w, "mono", D.HOT)
        s.foot(im, source, handle)
        return im, s.top + 72

    def foot(s, im, source, handle):
        D.footer(im, source, handle, y=1500 if s.reel else None, x=s.M)


def num(v):
    return f"{v:.0f}" if abs(v) >= 10 or v == int(v) else f"{v:.1f}"


def tall(text, size, width, kind="bold", gap=1.18):
    return len(D.wrap(text, D.font(kind, size), width)) * round(size * gap)


def best(text, sizes, width, room, kind="bold", gap=1.18, role="text"):
    """The largest size at which the text fits, and no word is wider than the page. The owner may want it smaller or larger."""
    k = {"small": .72, "large": 1.35}.get(D.LOOK.get(role, {}).get("size"), 1)
    sizes = [round(s * k) for s in sizes] + ([sizes[-1]] if k > 1 else [])
    fits = lambda s: tall(text, s, width, kind, gap) <= room and all(D.font(kind, s).getlength(w) <= width for w in text.split())
    return next(filter(fits, sizes), sizes[-1])


def fit(im, xy, text, sizes, width, bottom, kind="bold", gap=1.18, **k):
    """Write at the largest size that stays above `bottom`."""
    s = best(text, sizes, width, bottom - xy[1], kind, gap)
    return D.write(im, xy, text, s, width, kind, gap=gap, **k)


def typed(S, t):
    """Letters to type out in a reel; 0 for short lines and carousels, which show at once."""
    return len(t) if S.reel and len(t) >= 45 and D.LOOK.get("typing", True) else 0


def cover(S, src, handle, chip, head, stamp, picture=None, credit=""):
    base = D.photo(picture, round(S.W * 1.1), round(S.H * 1.1), .3) if picture else None
    room = S.bottom - 60 - (S.top + (330 if picture else 170))
    size = best(head, (108, 96, 84, 72, 62, 54, 46), S.w, room, gap=1.08, role="headline")
    low, place = S.bottom - 60 - tall(head, size, S.w, gap=1.08), D.LOOK.get("headline", {}).get("place", "auto")
    y0 = {"top": S.top + 110, "middle": (S.top + low) // 2, "bottom": low}.get(place, low if picture else S.top + 250)

    def draw(q, z):
        if base:
            dx, dy = base.width - S.W, base.height - S.H
            m = 1 - .8 * z
            im = base.crop((round(dx / 2 * m), round(dy / 2 * m), base.width - round(dx / 2 * m), base.height - round(dy / 2 * m))).resize((S.W, S.H), Image.BILINEAR)
        else:
            im = D.canvas(S.W, S.H)
        D.chip(im, (S.M, S.top), chip, 34, S.w)
        y = D.write(im, (S.M, y0), head, size, S.w, gap=1.08, role="headline")
        D.write(im, (S.M, y + 20), stamp, 36, S.w, "mono", role="stamp")
        S.foot(im, credit or src, handle)
        return im
    draw.live = bool(base) and S.reel
    draw.words = len(head.split()) + 4
    return draw


def text(S, src, handle, label, body, note=""):
    n = typed(S, body)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = fit(im, (S.M, y), body, (72, 64, 56, 50, 44, 38, 34), S.w, S.bottom - 90, gap=1.25, shown=round(n * q) if n and q < 1 else None)
        D.write(im, (S.M, y + 26), note, 32, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.typed = False, len((body + " " + note).split()), n
    return draw


def points(S, src, handle, label, head, items):
    """A short headline and separate paragraphs."""
    n = typed(S, "".join(items))

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, 84, S.w, gap=1.08)
        size = next((s for s in (46, 42, 38, 34) if y + sum(48 + tall(t, s, S.w, "mono", 1.35) for t in items) <= S.bottom), 30)
        left = round(n * q)
        for t in items:
            y = D.write(im, (S.M, y + 48), t, size, S.w, "mono", gap=1.35, shown=max(0, left) if n and q < 1 else None)
            left -= len(t)
        return im
    draw.live, draw.words, draw.typed = False, len(" ".join((head, *items)).split()), n
    return draw


def bars(S, src, handle, label, head, rows, unit="", top=None, note=""):
    """Horizontal bars from zero. The first bar is highlighted unless they all share one scale."""
    peak = top or max(v for _, v in rows) or 1
    n = typed(S, head)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = fit(im, (S.M, y), head, (64, 56, 48, 42), S.w, y + 240, gap=1.12, shown=round(n * q) if n and q < 1 else None) + 40
        d, f = ImageDraw.Draw(im), D.font("bold", 40)
        thick = max(24, min(90, (S.bottom - 90 - y) // len(rows) - 86))
        for i, (name, v) in enumerate(rows):
            t = f"{num(v)}{unit}"
            d.text((S.M, y), name, font=f, fill=D.INK)
            d.text((S.M + S.w - f.getlength(t), y), t, font=f, fill=D.INK)
            d.rectangle((S.M, y + 56, S.M + S.w, y + 56 + thick), fill=D.LINE)
            if v and q:
                d.rectangle((S.M, y + 56, S.M + max(1, S.w * min(1, v / peak) * q), y + 56 + thick), fill=D.HOT if top or i == 0 else D.BAR)
            y += thick + 86
        D.write(im, (S.M, y + 6), note, 32, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.typed = False, len((head + note).split()) + 2 * len(rows), n
    return draw


def chart(S, src, handle, label, head, series, normal=None, unit="", note="", zone=None):
    """Readings over real time from a zero line, with holes left open where readings are missing."""
    t0, t1 = series[0][0], series[-1][0]
    peak = max(max(v for _, v in series), normal or 0, 1) * 1.12
    n = typed(S, head)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = fit(im, (S.M, y), head, (72, 64, 56, 48, 42), S.w, y + 300, gap=1.1, shown=round(n * q) if n and q < 1 else None)
        x0, y0, x1, y1 = S.M + 70, y + 90, S.M + S.w, S.bottom - 190
        d, f = ImageDraw.Draw(im), D.font("mono", 28)
        px = lambda t: x0 + (x1 - x0) * (t - t0) / (t1 - t0)
        py = lambda v: y1 - (y1 - y0) * v / peak
        for v in (0, peak / 2.24, peak / 1.12):
            d.line((x0, py(v), x1, py(v)), fill=D.LINE if v else D.MUTE, width=2)
            d.text((x0 - 14 - f.getlength(num(round(v, 1))), py(v) - 16), num(round(v, 1)), font=f, fill=D.MUTE)
        if normal is not None:
            for x in range(round(x0), round(x1), 22):
                d.line((x, py(normal), x + 11, py(normal)), fill=D.MUTE, width=3)
            d.text((x0, y0 - 54), f"- - normal {num(normal)}", font=f, fill=D.MUTE)
        days = max(1, (t1 - t0).days)
        tick = (t0.astimezone(zone) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        while tick < t1:
            if x0 + 60 < px(tick) < x1 - 60:
                d.text((px(tick) - 40, y1 + 14), f"{tick.day} {tick:%b}", font=f, fill=D.MUTE)
            tick += timedelta(days=max(1, round(days / 5)))
        end = t0 + (t1 - t0) * q
        seen = [p for p in series if p[0] <= end]
        for a, b in zip(seen, seen[1:]):
            if b[0] - a[0] <= timedelta(hours=4):
                d.line((px(a[0]), py(a[1]), px(b[0]), py(b[1])), fill=D.HOT, width=6)
        if seen:
            x, yy = px(seen[-1][0]), py(seen[-1][1])
            d.ellipse((x - 12, yy - 12, x + 12, yy + 12), fill=D.HOT, outline=D.BG, width=4)
            if q >= 1:
                t, b = f"{num(seen[-1][1])} {unit}".strip(), D.font("bold", 40)
                d.text((x1 - b.getlength(t), y0 - 64), t, font=b, fill=D.INK)
        D.write(im, (S.M, y1 + 66), note, 30, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.typed = False, len((head + " " + note).split()) + 4, n
    return draw


def hours(S, src, handle, label, head, counts, hot, note):
    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = fit(im, (S.M, y), head, (72, 64, 56, 48), S.w, y + 300, gap=1.1)
        D.hours(im, (S.M, y + 90, S.M + S.w, S.bottom - 200), counts, hot, q)
        D.write(im, (S.M, S.bottom - 120), note, 32, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words = False, len((head + " " + note).split()) + 4
    return draw


def space(S, src, handle, picture, chip, head, note):
    """Satellite picture filling the frame; `picture` is 1.15 times the page so a reel can move in slowly."""
    fade = Image.linear_gradient("L").resize((S.W, S.H)).point(lambda v: min(255, max(0, round((v - 120) * 2.6))))
    dark = D.canvas(S.W, S.H)
    size = best(head, (108, 96, 84, 78, 62), S.w, 130, gap=1.08)  # on one line if it can
    y0 = S.bottom - tall(head, size, S.w, gap=1.08) - tall(note, 34, S.w, "mono") - 20

    def draw(q, z):
        mx, my = (picture.width - S.W) / 2 * z, (picture.height - S.H) / 2 * z
        im = picture.resize((S.W, S.H), Image.BILINEAR, (mx, my, picture.width - mx, picture.height - my))
        im = Image.composite(dark, im, fade)
        D.chip(im, (S.M, S.top), chip, 34)
        y = D.write(im, (S.M, y0), head, size, S.w, gap=1.08)
        D.write(im, (S.M, y + 14), note, 34, S.w, "mono")
        S.foot(im, src, handle)
        return im
    draw.live, draw.words = S.reel, len((head + " " + note).split())
    return draw


def named(S, src, handle, picture, chip, marks):
    """The same picture, held where `space` stopped, while the names of what it shows are typed in one after another.
    `marks`: (name, across, down), as shares of the whole picture."""
    mx, my = (picture.width - S.W) // 2, (picture.height - S.H) // 2
    low = Image.new("L", (S.W, S.H))  # dark only behind the source line, so the ground stays visible
    low.paste(255, (0, S.bottom + 90, S.W, S.H))
    low.paste(Image.linear_gradient("L").resize((S.W, 200)), (0, S.bottom - 110))
    base = Image.composite(D.canvas(S.W, S.H), picture.crop((mx, my, mx + S.W, my + S.H)), low)
    D.chip(base, (S.M, S.top), chip, 34)
    S.foot(base, src, handle)
    places = [label(S, t, x * picture.width - mx, y * picture.height - my) for t, x, y in marks]
    n = sum(len(t) for t, *_ in places) if S.reel else 0

    def draw(q, z):
        im, left = base.copy(), round(n * q) if n and q < 1 else 10 ** 9
        d = ImageDraw.Draw(im)
        for t, x, y, box in places:
            if left > 0:
                d.rectangle(box, fill=D.BG)
                d.text((box[0] + 16, box[1] + 7), t[:left], font=D.font("mono", 36), fill=D.INK)
                d.ellipse((x - 13, y - 13, x + 13, y + 13), fill=D.HOT, outline=D.BG, width=4)
            left -= len(t)
        return im
    draw.live, draw.words, draw.typed, draw.secs, draw.places = False, len(marks) * 2, n, 6, places
    return draw


def label(S, text, x, y):
    """A name beside its spot, on whichever side has room: (text, x, y, box)."""
    w = D.font("mono", 36).getlength(text) + 32
    x0 = x + 28 if x + 28 + w <= S.W - 40 else x - 28 - w
    return text, x, y, (x0, y - 29, x0 + w, y + 29)


def board(S, src, handle, label, rows):
    """One line per signal: (name, small print, word, state). They appear one after the other."""
    def draw(q, z):
        im, y = S.page(label, src, handle)
        d, step = ImageDraw.Draw(im), min(130, (S.bottom - y) // len(rows))
        for name, small, word, state in rows[:max(1, round(len(rows) * q))]:
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            d.text((S.M, y + 10), name, font=D.font("bold", 34), fill=D.INK)
            d.text((S.M, y + 52), small, font=D.font("mono", 25), fill=D.MUTE)
            hot = state in ("up", "down")
            f = D.font("bold" if hot else "mono", 30)
            x = S.M + S.w - f.getlength(word)
            d.text((x, y + 12), word, font=f, fill={"up": D.UP, "down": D.DOWN}.get(state, D.MUTE))
            if hot:
                D.arrow(im, x - 40, y + 18, 24, state == "up")
            y += step
        return im
    draw.live, draw.words, draw.secs = False, 0, 9
    return draw


def clip(S, src, handle, shots, chip, head, note):
    """Real footage in the upper part of a reel, with what it is and what it is not below it. `shots` are JPEG frames, one per reel frame."""
    from .footage import picture
    first = picture(shots[0])
    fade = Image.linear_gradient("L").resize(first.size).point(lambda v: min(255, max(0, round((v - 200) * 4.8))))
    dark = D.canvas(*first.size)
    size = next((s for s in (72, 64, 56, 48) if tall(head, s, S.w, gap=1.08) <= 170), 42)
    y0 = S.bottom - tall(head, size, S.w, gap=1.08) - tall(note, 32, S.w, "mono", 1.3) - 24

    def draw(q, z):
        im = D.canvas(S.W, S.H)
        im.paste(Image.composite(dark, picture(shots[min(len(shots) - 1, int(z * len(shots)))]), fade), (0, 0))
        D.chip(im, (S.M, S.top), chip, 34)
        y = D.write(im, (S.M, y0), head, size, S.w, gap=1.08)
        D.write(im, (S.M, y + 18), note, 32, S.w, "mono", gap=1.3)
        S.foot(im, src, handle)
        return im
    draw.live, draw.words = True, 99  # as long as a page may last
    return draw


def paper(S, src, handle, label, shot, note):
    """A screenshot of the real page, on the dark background."""
    def draw(q, z):
        im, y = S.page(label, src, handle)
        room = S.bottom - 70 - y
        s = shot.resize((S.w, round(shot.height * S.w / shot.width)), Image.LANCZOS)
        if s.height > room:  # stop between two lines of text, never through one
            g = np.asarray(s.convert("L"))[:room]
            quiet = np.flatnonzero(g.max(1).astype(int) - g.min(1) < 12)
            s = s.crop((0, 0, s.width, int(quiet[-1]) if len(quiet) and quiet[-1] > room * .6 else room))
        im.paste(s, (S.M, y))
        ImageDraw.Draw(im).rectangle((S.M - 3, y - 3, S.M + s.width + 2, y + s.height + 2), outline=D.HOT, width=3)
        D.write(im, (S.M, y + s.height + 22), note, 30, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words = False, 14
    return draw


def screenshot(url, must):
    """Pictures of a White House page's headline and first paragraphs, or None if it did not load properly.
    Its text is public domain and the site is open to automated readers."""
    exe = next((c for c in map(shutil.which, CHROMES) if c), None)
    if not exe or not url.startswith("https://www.whitehouse.gov/"):
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        out = Path(t) / "s.png"  # very tall window: the sign-up box sticks to the bottom and is cut off
        r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={Path(t) / 'p'}", "--window-size=540,3000",
                            "--force-device-scale-factor=2", "--virtual-time-budget=8000", "--dump-dom", f"--screenshot={out}", url],
                           capture_output=True, timeout=60)
        dom = r.stdout.decode("utf8", "ignore")
        if must not in dom or not out.exists():
            print("screenshot not usable:", url)
            return None
        with Image.open(out) as im:
            s = im.convert("RGB").crop((0, 226, 1080, 3400))  # below the site menu
    if max(s.convert("L").resize((40, 60)).getcolors(2400))[0] > 2200:
        print("screenshot is blank:", url)
        return None
    white = np.asarray(s.convert("L")).mean(1) > 250  # the headline block is dark, the text below it is on white
    top = next((y for y in range(300, len(white) - 1500) if white[y:y + 60].all()), None)
    return [s.crop((0, 0, 1080, top)), s.crop((0, top + 50, 1080, s.height))] if top else [s]


def carousel(folder, pages, S):
    for i, draw in enumerate(pages, 1):
        im = draw(1, 0)
        f, d = D.font("mono", 26), ImageDraw.Draw(im)
        t = f"{i}/{len(pages)}"
        if i > 1:
            d.text((S.W - S.M - f.getlength(t), S.top + 2), t, font=f, fill=D.INK)
        im.save(folder / f"slide-{i}.jpg", quality=94, subsampling=0)


def building(draw):
    """Seconds a page needs to build up: typing at a steady pace, or the short growth of a chart."""
    n = getattr(draw, "typed", 0)
    return min(5, max(1.6, n / 38)) if n else 1.6


def seconds(draw):
    if getattr(draw, "secs", None):  # a video of the owner plays in full, or the owner chose the time
        return draw.secs
    if getattr(draw, "typed", 0):  # long texts stay readable for a moment after the last letter
        return min(13, max(building(draw) + 1.8, 1.6 + draw.words / 4))
    return min(6.5, max(3.2, 1.6 + draw.words / 4))


def reel(folder, pages, S):
    from . import sounds
    secs = [seconds(draw) for draw in pages]
    ease = lambda v: 1 - (1 - min(1, max(0, v))) ** 3
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        wav = Path(tmp) / "a.wav"
        frames = [round(s * FPS) for s in secs]
        starts = [sum(frames[:i]) / FPS for i in range(len(frames))]
        sounds.track(wav, sum(frames) / FPS, starts, [(t, min(building(p), n / FPS)) for t, p, n in zip(starts, pages, frames) if getattr(p, "typed", 0)],
                     [(t, p.pcm) for t, p in zip(starts, pages) if getattr(p, "pcm", None) is not None])
        p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{S.W}x{S.H}",
                              "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(folder / "reel.mp4")], stdin=subprocess.PIPE)
        try:
            for draw, n in zip(pages, frames):
                build, raw = round(building(draw) * FPS), None
                pace = (lambda v: min(1, v)) if getattr(draw, "typed", 0) else ease
                for i in range(n):
                    if raw is None or i <= build or draw.live:
                        raw = draw(pace(i / build), i / n).tobytes()
                    p.stdin.write(raw)
        finally:
            p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg failed")
