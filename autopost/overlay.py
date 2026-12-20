"""Quote text in dark per-line boxes, rendered crisp and pixel-like, plus a handle watermark."""
from __future__ import annotations

import os
import textwrap
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_CANDIDATES = [
    os.environ.get("QUOTE_FONT", ""),
    *(str(p) for p in sorted((ROOT / "fonts").glob("*.ttf"))),
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]
PIX = 2  # text is drawn at 1/PIX size without anti-aliasing, then scaled up
TEXT = (246, 233, 204, 255)
BOX = (24, 21, 26, 168)


@lru_cache(None)
def font(size: int):
    for p in FONT_CANDIDATES:
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def layout(text: str, W: int, H: int, reel: bool):
    """Pick a font size so the quote fits in at most max_lines lines."""
    w, h = W // PIX, H // PIX
    max_lines = 7 if reel else 6
    max_w = int(w * 0.8)
    for size in range(int(w * (0.054 if len(text) < 70 else 0.046)), 9, -1):
        f = font(size)
        cw = f.getlength("M")
        lines = textwrap.wrap(text, max(8, int((max_w - size) / cw)))
        if len(lines) <= max_lines:
            break
    lh = int(size * 1.42)
    x0 = int(w * 0.09)
    y0 = int(h * (0.24 if reel else 0.14))
    return f, size, lines, lh, x0, y0


def text_layer(text: str, W: int, H: int, reel: bool, visible: int | None = None) -> Image.Image:
    f, size, lines, lh, x0, y0 = layout(text, W, H, reel)
    small = Image.new("RGBA", (W // PIX, H // PIX), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    d.fontmode = "1"
    pad = int(size * 0.32)
    left = len(text) if visible is None else visible
    for i, line in enumerate(lines):
        if left <= 0:
            break
        shown = line[:left]
        left -= len(line) + 1
        y = y0 + i * lh
        bw = int(f.getlength(line)) + 2 * pad
        d.rounded_rectangle((x0, y, x0 + bw, y + lh), radius=3, fill=BOX)
        d.text((x0 + pad, y + (lh - size) // 2 - 1), shown, font=f, fill=TEXT)
    return small.resize((W, H), Image.NEAREST)


AUTHOR = (232, 196, 120, 255)


def author_layer(text: str, author: str, W: int, H: int, reel: bool, alpha: float = 1.0) -> Image.Image:
    """'— Author' in warm gold, right under the last line of the quote."""
    f, size, lines, lh, x0, y0 = layout(text, W, H, reel)
    small = Image.new("RGBA", (W // PIX, H // PIX), (0, 0, 0, 0))
    a = max(0.0, min(1.0, alpha))
    if a > 0 and author:
        d = ImageDraw.Draw(small)
        d.fontmode = "1"
        fa = font(max(9, int(size * 0.9)))
        label = "— " + author
        pad = int(size * 0.32)
        y = y0 + len(lines) * lh + int(lh * 0.45)
        bw = int(fa.getlength(label)) + 2 * pad
        d.rounded_rectangle((x0, y, x0 + bw, y + lh), radius=3, fill=BOX[:3] + (int(BOX[3] * a),))
        d.text((x0 + pad, y + (lh - size) // 2 - 1), label, font=fa, fill=AUTHOR[:3] + (int(255 * a),))
    return small.resize((W, H), Image.NEAREST)


HOOK_FONTS = [
    os.environ.get("HOOK_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


@lru_cache(None)
def hook_font(size: int):
    for p in HOOK_FONTS:
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return font(size)


def hook_layer(text: str, W: int, H: int, words: int, alpha: float = 1.0, pop: float = 1.0) -> Image.Image:
    """The opening hook: big bold white words with a dark outline, centred in the upper half.
    `words` = how many words are shown so far (they land one by one), `pop` scales the newest word in."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if words <= 0 or alpha <= 0:
        return im
    size = int(W * 0.085)
    f = hook_font(size)
    lines = textwrap.wrap(text, 16)
    d = ImageDraw.Draw(im)
    lh = int(size * 1.25)
    y = int(H * 0.3) - len(lines) * lh // 2
    shown = 0
    a = int(255 * alpha)
    for line in lines:
        ws = line.split()
        lw = f.getlength(line)
        x = (W - lw) / 2
        for wd in ws:
            if shown >= words:
                break
            shown += 1
            ff = f
            yy = y
            if shown == words and pop < 1:
                ff = hook_font(max(8, int(size * (1.25 - 0.25 * pop))))
                yy = y - (ff.size - size) // 2
            d.text((x, yy), wd, font=ff, fill=(255, 255, 255, a), stroke_width=max(3, size // 12),
                   stroke_fill=(10, 8, 12, int(a * 0.9)))
            x += f.getlength(wd + " ")
        y += lh
    return im


def watermark_layer(handle: str, W: int, H: int, reel: bool) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not handle:
        return im
    d = ImageDraw.Draw(im)
    f = font(int(W * 0.02))
    y = int(H * (0.62 if reel else 0.74))
    d.text((int(W * 0.40), y), handle, font=f, fill=(255, 255, 255, 120))
    return im


def compose(base: np.ndarray, layers: list[Image.Image]) -> np.ndarray:
    im = Image.fromarray(base).convert("RGBA")
    for l in layers:
        im.alpha_composite(l)
    return np.asarray(im.convert("RGB"))
