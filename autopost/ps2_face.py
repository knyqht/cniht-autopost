"""Painted face texture for the character (RGB, mapped spherically onto his head).

u runs around the head (0.5 = centre of the face, +u = his left / viewer's right),
v runs from the crown (0) to under the chin (1).
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 512  # painted at 512, stored at 128


def _uv(x, y):
    """Point on the unit head sphere (x right, y up, front) -> texture pixel."""
    z = -math.sqrt(max(0.0, 1 - x * x - y * y))
    u = math.atan2(x, -z) / (2 * math.pi) + 0.5
    v = math.acos(max(-1.0, min(1.0, y))) / math.pi
    return u * S, v * S


def _poly(d, pts, **kw):
    d.polygon([_uv(x, y) for x, y in pts], **kw)


def _line(d, pts, **kw):
    d.line([_uv(x, y) for x, y in pts], **kw)


def _ellipse(d, cx, cy, rx, ry, n=20, **kw):
    _poly(d, [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n)], **kw)


@lru_cache(maxsize=1)
def face_texture() -> np.ndarray:
    skin = (217, 181, 154)
    im = Image.new("RGB", (S, S), skin)
    d = ImageDraw.Draw(im)
    # soft shading: darker towards the sides and under the brow/nose, warm cheeks
    shade = Image.new("L", (S, S), 0)
    ds = ImageDraw.Draw(shade)
    for x in range(S):
        u = x / S - 0.5
        ds.line([(x, 0), (x, S)], fill=int(min(255, (abs(u) / 0.25) ** 1.6 * 90)))
    im = Image.composite(Image.new("RGB", (S, S), (168, 128, 104)), im, shade.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(im)
    blush = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    db = ImageDraw.Draw(blush)
    for sx in (-1, 1):
        _ellipse(db, 0.42 * sx, -0.2, 0.14, 0.09, fill=(214, 140, 120, 70))
    # stubble shadow around the jaw and upper lip
    for sx in (-1, 1):
        _ellipse(db, 0.3 * sx, -0.62, 0.3, 0.2, fill=(120, 100, 90, 45))
    _ellipse(db, 0, -0.42, 0.14, 0.05, fill=(120, 100, 90, 40))
    im.paste(Image.alpha_composite(im.convert("RGBA"), blush.filter(ImageFilter.GaussianBlur(10))).convert("RGB"))
    d = ImageDraw.Draw(im)
    # hairline (covered by hair geometry, painted so gaps read as hair)
    d.rectangle([0, 0, S, int(_uv(0, 0.62)[1])], fill=(24, 20, 22))
    # brows: thick, dark, slightly angled
    for sx in (-1, 1):
        _poly(d, [(0.16 * sx, 0.25), (0.4 * sx, 0.27), (0.64 * sx, 0.23), (0.62 * sx, 0.205), (0.4 * sx, 0.235),
                  (0.18 * sx, 0.215)], fill=(34, 26, 26))
    # brow-ridge shadow and eye sockets
    for sx in (-1, 1):
        _ellipse(d, 0.42 * sx, 0.06, 0.24, 0.12, fill=(196, 156, 132))
    # eyes: almond white, brown iris, pupil, dark upper lid, small highlight
    for sx in (-1, 1):
        cx, cy = 0.42 * sx, 0.05
        almond = [(cx + 0.17 * math.cos(a), cy + (0.075 if math.sin(a) > 0 else 0.05) * math.sin(a))
                  for a in np.linspace(0, 2 * math.pi, 24)]
        _poly(d, almond, fill=(236, 230, 224))
        _ellipse(d, cx + 0.01 * sx, cy, 0.075, 0.07, fill=(78, 52, 36))
        _ellipse(d, cx + 0.01 * sx, cy, 0.035, 0.035, fill=(18, 14, 14))
        _ellipse(d, cx - 0.02 + 0.01 * sx, cy + 0.03, 0.015, 0.015, fill=(250, 250, 250))
        _line(d, [(cx - 0.18, cy + 0.005), (cx - 0.08, cy + 0.07), (cx + 0.08, cy + 0.07), (cx + 0.18, cy + 0.01)],
              fill=(28, 20, 20), width=7)
        _line(d, [(cx - 0.12, cy - 0.06), (cx + 0.12, cy - 0.065)], fill=(176, 136, 116), width=3)
    # nose: bridge highlight, side shadows, nostrils
    _poly(d, [(-0.05, 0.0), (0.05, 0.0), (0.07, -0.3), (-0.07, -0.3)], fill=(226, 192, 166))
    for sx in (-1, 1):
        _line(d, [(0.1 * sx, -0.05), (0.13 * sx, -0.3)], fill=(184, 142, 118), width=6)
        _ellipse(d, 0.07 * sx, -0.34, 0.035, 0.02, fill=(120, 78, 66))
    # lips: thin upper lip, fuller lower lip, dark parting line
    _poly(d, [(-0.2, -0.5), (-0.06, -0.47), (0, -0.48), (0.06, -0.47), (0.2, -0.5), (0, -0.52)], fill=(172, 112, 100))
    _poly(d, [(-0.18, -0.505), (0.18, -0.505), (0.1, -0.57), (-0.1, -0.57)], fill=(190, 128, 112))
    _line(d, [(-0.2, -0.5), (0, -0.51), (0.2, -0.5)], fill=(96, 56, 52), width=4)
    # scar on his left cheek (viewer's right): pink line with a pale edge
    scar = [(0.56, -0.08), (0.53, -0.17), (0.47, -0.26), (0.38, -0.33)]
    _line(d, scar, fill=(236, 190, 170), width=10)
    _line(d, scar, fill=(150, 78, 70), width=5)
    for a_, b_ in (((0.5, -0.19), (0.57, -0.22)), ((0.43, -0.27), (0.49, -0.31))):  # stitch marks
        _line(d, [a_, b_], fill=(160, 96, 86), width=3)
    # tinted rimless lenses painted over the eyes (teal tint + glint)
    lens = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lens)
    for sx in (-1, 1):
        cx = 0.42 * sx
        _poly(dl, [(cx - 0.25, 0.135), (cx + 0.25, 0.135), (cx + 0.25, -0.0), (cx + 0.22, -0.035),
                   (cx - 0.22, -0.035), (cx - 0.25, -0.0)], fill=(30, 170, 130, 130))
        _line(dl, [(cx - 0.14, 0.1), (cx + 0.02, 0.1)], fill=(220, 255, 240, 160), width=4)
        _line(dl, [(cx - 0.26, 0.135), (cx + 0.26, 0.135)], fill=(30, 30, 32, 230), width=5)
        _line(dl, [(cx - 0.25, 0.135), (cx - 0.25, -0.0), (cx - 0.22, -0.035), (cx + 0.22, -0.035),
                   (cx + 0.25, -0.0), (cx + 0.25, 0.135)], fill=(60, 70, 66, 170), width=2)
    im = Image.alpha_composite(im.convert("RGBA"), lens).convert("RGB")
    a = np.asarray(im.resize((128, 128), Image.LANCZOS)).astype(np.float32) / 255
    return a / np.array([217, 181, 154], np.float32) * 255  # stored as a multiplier over the skin colour
