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
