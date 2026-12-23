"""What the knight's scenes share: a camera that can push in on him, and blood that drips, lands and stays."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

from .art import W
from .knight import BLOOD, BLOOD_D, Track
from .realms import _px

G = 230.0  # gravity, picture pixels per second squared


class Camera:
    """Zoom and aim, eased over time. at(t) gives (zoom, offset x, offset y): picture = point * zoom + offset."""

    def __init__(self, H, anchor=0.66):
        self.H, self.anchor = H, anchor
        self.tr = {"z": Track(1.0), "x": Track(W / 2), "y": Track(H * anchor)}

    def to(self, t0, t1, z, x=None, y=None):
        for k, v in (("z", z), ("x", x), ("y", y)):
            if v is not None:
                self.tr[k].to(t0, t1, v, "s")

    def at(self, t):
        z = max(float(self.tr["z"].at(t)), 1.0)
        ox = W / 2 - float(self.tr["x"].at(t)) * z
        oy = self.H * self.anchor - float(self.tr["y"].at(t)) * z
        return z, min(max(ox, W - W * z), 0.0), min(max(oy, self.H - self.H * z), 0.0)

    def view(self, f, cam):
        """The painted background seen through the camera (soft when close, like a lens on the figure)."""
        z, ox, oy = cam
        if z < 1.004:
            return f
        im = Image.fromarray(np.clip(f, 0, 255).astype(np.uint8))
        box = (-ox / z, -oy / z, (W - ox) / z, (self.H - oy) / z)
        return np.asarray(im.resize((W, self.H), Image.BILINEAR, box=box), np.float32).copy()


class Blood:
    """Drops thrown by a wound or running off a blade. They fall, land and leave a mark."""

    def __init__(self, ground, seed):
        self.ground, self.rng = ground, np.random.default_rng(seed + 77)
        self.drops = []   # t0, x, y, vx, vy, landing time, landing y
        self.pools = []   # t0, x, y, size

    def drop(self, t, x, y, vx=0.0, vy=0.0, ground=None):
        g = (self.ground if ground is None else ground) + self.rng.uniform(0, 4)
        fall = (-vy + math.sqrt(max(vy * vy + 2 * G * max(g - y, 0.1), 0))) / G
        self.drops.append((t, x, y, vx, vy, t + fall, g))

    def burst(self, t, x, y, d, n=16):
        """A blow lands: blood flies the way the blade went (d = -1 or 1)."""
        for _ in range(n):
            self.drop(t + self.rng.uniform(0, 0.08), x, y, d * self.rng.uniform(-12, 62), self.rng.uniform(-75, 12))

    def drip(self, t0, t1, where, gap=0.3, slow=0.0):
        """Drops leave the point where(t) one by one; slow makes them rarer as time goes on."""
        t = t0
        while t < t1:
            x, y = where(t)
            self.drop(t, x, y)
            t += gap * self.rng.uniform(0.6, 1.4)
            gap *= 1 + slow

    def blade(self, k, t0, t1, slow=0.05):
        k.bloody = min(k.bloody, t0)

        def low(t):  # the lowest point of the blade's red half
            a, b = k.sword_line(t)
            m = (a[0] * 0.45 + b[0] * 0.55, a[1] * 0.45 + b[1] * 0.55)
            return b if b[1] >= m[1] else m
        self.drip(t0 + 0.05, min(t1, k.sword_until), low, 0.16, slow)

    def draw(self, f, t, cam=(1.0, 0.0, 0.0), marks=True):
        z, ox, oy = cam
        s = max(int(round(z)), 1)
        if marks:
            for t0, x, y, size in self.pools:
                if t > t0:
                    r = size * min((t - t0) / 5, 1) ** 0.5
                    cx, cy = x * z + ox, y * z + oy
                    x0, x1 = max(int(cx - r * z), 0), min(int(cx + r * z) + 1, W)
                    y0, y1 = max(int(cy - r * z * 0.17), 0), min(int(cy + r * z * 0.17) + 1, f.shape[0])
                    if x1 > x0 and y1 > y0 and r > 1:
                        yy, xx = np.mgrid[y0:y1, x0:x1]
                        m = ((xx - cx) / (r * z)) ** 2 + ((yy - cy) / (r * z * 0.17)) ** 2 < 1 + 0.12 * np.sin(xx * 0.7)
                        reg = f[y0:y1, x0:x1]
                        reg[m] = reg[m] * 0.25 + BLOOD_D * 0.75
        for t0, x, y, vx, vy, tl, g in self.drops:
            if t < t0:
                continue
            if t >= tl:
                if marks:
                    X, Y = (x + vx * (tl - t0)) * z + ox, g * z + oy
                    for q in range(-s, s + 1):
                        _px(f, X + q, Y, BLOOD_D, 0.8)
                continue
            u = t - t0
            X, Y = (x + vx * u) * z + ox, (y + vy * u + G * u * u / 2) * z + oy
            for a in range(s):
                for b in range(s + 1):
                    _px(f, X + a, Y - b, BLOOD, 0.95)
