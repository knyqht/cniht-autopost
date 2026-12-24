"""The basics every picture is made with: the low-res width, colours, ordered dithering and noise."""
from __future__ import annotations

import numpy as np
from PIL import Image

W = 216
SCALE = 5
FINE = 2      # people are drawn this many times finer than the scenery around them
_BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16


def rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def bayer(h: int, w: int) -> np.ndarray:
    return np.tile(_BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]


def noise(rng, w, h, cx, cy, octaves=4, persistence=0.5) -> np.ndarray:
    """Fractal value noise in [0, 1], cell size cx by cy at the first octave."""
    total = np.zeros((h, w), np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        sx, sy = max(cx / 2 ** o, 1.0), max(cy / 2 ** o, 1.0)
        gw, gh = int(w / sx) + 3, int(h / sy) + 3
        g = rng.random((gh, gw)).astype(np.float32)
        a = np.asarray(Image.fromarray(g, "F").resize((int(gw * sx), int(gh * sy)), Image.BICUBIC))[:h, :w]
        total += amp * a
        norm += amp
        amp *= persistence
    total /= norm
    lo, hi = np.percentile(total, 1), np.percentile(total, 99)
    return np.clip((total - lo) / (hi - lo + 1e-6), 0, 1)


def fine(f):
    """The picture on the finer grid that people are drawn on; the scenery keeps its big pixels."""
    return np.repeat(np.repeat(f, FINE, 0), FINE, 1)


def shift(a, dx=0, dy=0):
    """The picture moved right and down, its edge repeated instead of wrapping round."""
    h, w = a.shape[:2]
    return a[np.clip(np.arange(h) - dy, 0, h - 1)][:, np.clip(np.arange(w) - dx, 0, w - 1)]
