"""Background effects layered over any scene (low-res float frame, 0..1): rising embers, magic sparkles,
dust motes drifting in the light, low fog rolling past, and soft light rays from above."""
from __future__ import annotations

import math

import numpy as np

from .art import bayer, noise

EMBER = np.array([1.0, 0.62, 0.22], np.float32)
EMBER_HOT = np.array([1.0, 0.9, 0.55], np.float32)
MOTE = np.array([1.0, 0.95, 0.82], np.float32)


def _put(f, x, y, col, a):
    x, y = int(x), int(y)
    if 0 <= x < f.shape[1] and 0 <= y < f.shape[0]:
        f[y, x] = f[y, x] * (1 - a) + col * a


class Effects:
    def __init__(self, kinds, H, W, seed, tint=(1, 1, 1), sparkle_cols=None):
        rng = np.random.default_rng(seed + 4242)
        self.kinds, self.H, self.W = list(kinds), H, W
        self.tint = np.asarray(tint, np.float32)
        if "embers" in self.kinds:
            self.embers = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(6, 16), rng.uniform(0, 6.3))
                           for _ in range(46)]
        if "sparkles" in self.kinds:
            cols = sparkle_cols or ["#fff4c0", "#c8e8ff", "#f0c8ff"]
            self.sparks = [(rng.uniform(0, W), rng.uniform(0, H * 0.9), rng.uniform(0.6, 1.6), rng.uniform(0, 6.3),
                            np.array([int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32))
                           for c in rng.choice(cols, 34)]
        if "motes" in self.kinds:
            self.motes = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0, 6.3), rng.uniform(1.5, 4))
                          for _ in range(60)]
        if "fog" in self.kinds:
            self.fog = noise(rng, W * 2, H, 60, 14, octaves=3)
            y = np.arange(H, dtype=np.float32)[:, None] / H
            self.fog_band = np.clip((y - 0.55) / 0.25, 0, 1) * np.clip((1.02 - y) / 0.1, 0, 1)
            self.fog_col = np.array([0.86, 0.88, 0.92], np.float32) * self.tint / max(self.tint.max(), 1e-3)
        if "rays" in self.kinds:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            sx = rng.uniform(0.15, 0.85) * W
            self.ray_ang = np.arctan2(yy + H * 0.15, xx - sx)
            self.ray_fall = np.clip(1 - yy / (H * 0.95), 0, 1) ** 1.3

    def draw(self, f, t):
        H, W = self.H, self.W
        if "rays" in self.kinds:
            p = np.sin(self.ray_ang * 14 + t * 0.15) + 0.6 * np.sin(self.ray_ang * 31 - t * 0.11)
            a = np.clip((p - 0.8) * 0.25, 0, 0.12) * self.ray_fall
            a = np.where(a > bayer(H, W) * 0.04, a, 0)[..., None]
            f = f + MOTE * self.tint * a
        if "fog" in self.kinds:
            off = int(t * 3) % W
            d = self.fog[:, off:off + W]
            a = (np.clip((d - 0.35) * 1.4, 0, 0.5) * self.fog_band)[..., None]
            f = f * (1 - a) + self.fog_col * a
        if "motes" in self.kinds:
            for x, y, ph, sp in self.motes:
                xx = (x + math.sin(t * 0.4 + ph) * 6 + t * sp * 0.6) % W
                yy = (y + math.sin(t * 0.3 + ph * 2) * 5 - t * sp * 0.3) % H
                _put(f, xx, yy, MOTE, 0.25 + 0.2 * math.sin(t * 2 + ph))
        if "embers" in self.kinds:
            for x, y, sp, ph in self.embers:
                yy = (y - t * sp) % (H + 10)
                xx = (x + math.sin(t * 1.3 + ph) * 4 + math.sin(t * 3.1 + ph) * 1.5) % W
                glow = 0.55 + 0.45 * math.sin(t * 7 + ph * 3)
                _put(f, xx, yy, EMBER_HOT if glow > 0.85 else EMBER, 0.5 + 0.45 * glow)
        if "sparkles" in self.kinds:
            for x, y, sp, ph, col in self.sparks:
                v = max(0.0, math.sin(t * sp * 2 + ph)) ** 3
                if v < 0.05:
                    continue
                _put(f, x, y, col, min(1.0, v * 1.2))
                if v > 0.55:  # a little cross of light at the peak
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        _put(f, x + dx, y + dy, col, (v - 0.55) * 1.6)
        return np.clip(f, 0, 1)
