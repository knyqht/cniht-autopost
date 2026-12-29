"""Reel: Havana harbour before and after 28 December 2026, without music.  python -m intel.reel_havana [fetch]"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from . import design as D
from .post_havana import CREDIT, KM, LAT, LON

OUT = D.ROOT / "previews" / "havana-reel"
W, H, M, FPS, DUR = 1080, 1920, 90, 30, 18
DAYS = {"before": "2026-12-08", "after": "2026-12-28"}
CAPTION = """Havana from space, about nine hours after the US strikes on Cuba.

The pictures: 8 December 2026, and 28 December 2026 at 11:17 am in Washington.

What they show: the harbour, on the second date under broken cloud, with parts of the waterfront hidden.
What they cannot show: damage. Each dot is 10 metres wide, so a hit on a single building can be missed. We are not claiming to see any.

Contains modified Copernicus Sentinel data 2026. Strike time: US reports, 28 December 2026.

Send this to someone who trusts every "satellite picture" post.
What do you notice between the two? Tell us in the comments.

#osint #satellite #cuba #havana #geopolitics"""


def fetch():
    from . import satellite as S
    b = S.box(LAT, LON, KM, H / W)

    def one(item):
        p = S.passes(b, item[1], item[1])[-1]
        im = S.picture(p, b, 1296, 2304)
        print(item[0], p["at"], "cloud", p["cloud"], "empty", p["empty"], "hole", round(S.hole(im), 4), flush=True)
        im.save(OUT / f"{item[0]}.png")
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(one, DAYS.items()))


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def main():
    pics = {k: Image.open(OUT / f"{k}.png").convert("RGB") for k in DAYS}
    y = np.linspace(0, 1, H)[:, None].repeat(W, 1)
    fade = Image.fromarray((np.clip((y - .46) / .2, 0, 1) * 235).astype("uint8"))  # darkens the part under the text
    dark, w = D.canvas(W, H), W - 2 * M - 40

    def scene(key, t, tag, head, sub, size=92):
        z = 1 - .16 * t / DUR  # slow push in; the same for both dates, so the ground lines up
        im = pics[key]
        bw, bh = im.width * z, im.height * z
        x0, y0 = (im.width - bw) / 2, (im.height - bh) / 2
        im = Image.composite(dark, im.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + bw, y0 + bh)), fade)
        D.chip(im, (M, 270), tag, 38)
        yy = D.write(im, (M, 1130), head, size, w, gap=1.08)
        D.write(im, (M, yy + 18), sub, 38, w, "mono", D.INK, 1.3)
        D.footer(im, CREDIT, "@cniht", y=1500, x=M)
        return im
    before = lambda t: scene("before", t, "8 DECEMBER 2026", "Before.", "20 days before the strikes. Clear sky.")
    after = lambda t: scene("after", t, "28 DECEMBER 2026", "After.", "11:17 am ET, about nine hours after the strikes.")
    hook = lambda t: scene("after", t, "HAVANA, 28 DECEMBER 2026", "Nine hours after the strikes.", "What can a satellite really see?")

    def wipe(a, b, q):
        x = round(W * ease(q))
        out = b.copy()
        out.paste(a.crop((x, 0, W, H)), (x, 0))
        if 0 < x < W:
            ImageDraw.Draw(out).rectangle((x - 4, 0, x + 4, H), fill=D.HOT)
        return out
    end = D.canvas(W, H)
    D.write(end, (M, 290), "WHAT THIS CAN AND CANNOT SHOW", 34, w, "mono", D.HOT)
    yy = D.write(end, (M, 370), "No proof of damage in this picture.", 104, w, gap=1.06)
    for up, s in ((True, "Real pictures, dated, free for anyone to check."), (False, "Cloud hides part of the waterfront."),
                  (False, "Each dot is 10 metres wide. A hit on one building can be missed.")):
        D.arrow(end, M, yy + 64, 32, up)
        yy = D.write(end, (M + 62, yy + 50), s, 44, w - 62, "mono", D.INK, 1.35)
    D.footer(end, CREDIT, "@cniht", y=1500, x=M)

    def frame(t):
        if t < 2.8:
            return hook(t)
        if t < 3.4:
            return wipe(hook(t), before(t), (t - 2.8) / .6)
        if t < 6.4:
            return before(t)
        if t < 8.6:
            return wipe(before(t), after(t), (t - 6.4) / 2.2)
        if t < 12:
            return after(t)
        if t < 12.4:
            return Image.blend(after(t), end, ease((t - 12) / .4))
        return end
    p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                          "-movflags", "+faststart", str(OUT / "reel.mp4")], stdin=subprocess.PIPE)
    raw = None
    with ThreadPoolExecutor(4) as ex:
        for i in range(0, DUR * FPS, 12):
            for im in ex.map(lambda j: None if j / FPS >= 12.5 else frame(j / FPS).tobytes(), range(i, min(i + 12, DUR * FPS))):
                raw = im or raw
                p.stdin.write(raw)
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    (OUT / "caption.txt").write_text(CAPTION, "utf8")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    fetch() if "fetch" in sys.argv else main()
