"""What the knight's scenes share: a camera that can push in on him, blood that drips, lands and stays,
lamplight in the dark, and people made of light."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageFilter

from .art import W, bayer, noise, rgb
from .knight import BLOOD, BLOOD_D, Track
from .pixels import FINE, fine
from .realms import _px

G = 230.0  # gravity, picture pixels per second squared


class Camera:
    """Zoom and aim, eased over time. at(t) gives (zoom, offset x, offset y): picture = point * zoom + offset,
    on the fine grid that people are drawn on. view() puts the painted scenery on that grid."""

    def __init__(self, H, anchor=0.66):
        self.H, self.anchor = H, anchor
        self.tr = {"z": Track(1.0), "x": Track(W / 2), "y": Track(H * anchor)}

    def to(self, t0, t1, z, x=None, y=None):
        for k, v in (("z", z), ("x", x), ("y", y)):
            if v is not None:
                self.tr[k].to(t0, t1, v, "s")

    def at(self, t):
        z = 1 + max(float(self.tr["z"].at(t)) - 1, 0.0) * 0.85     # never too close
        ox = W / 2 - float(self.tr["x"].at(t)) * z
        oy = self.H * self.anchor - float(self.tr["y"].at(t)) * z
        return z * FINE, min(max(ox, W - W * z), 0.0) * FINE, min(max(oy, self.H - self.H * z), 0.0) * FINE

    def view(self, f, cam):
        """The painted background seen through the camera (soft when close, like a lens on the figure)."""
        z, ox, oy = (v / FINE for v in cam)
        if z < 1.004:
            return fine(f)
        im = Image.fromarray(np.clip(f, 0, 255).astype(np.uint8))
        box = (-ox / z, -oy / z, (W - ox) / z, (self.H - oy) / z)
        return fine(np.asarray(im.resize((W, self.H), Image.BILINEAR, box=box), np.float32))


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
        s = max(int(round(z / 1.6)), 1)
        if marks:
            for t0, x, y, size in self.pools:
                if t > t0:
                    r = size * min((t - t0) / 5, 1) ** 0.5
                    cx, cy = x * z + ox, y * z + oy
                    x0, x1 = max(int(cx - r * z), 0), min(int(cx + r * z) + 1, f.shape[1])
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


# ------------------------------------------------------------------ light in the dark
_GRID = {}


def grid(H):
    """Every pixel's y and x, made once."""
    if H not in _GRID:
        _GRID[H] = np.mgrid[0:H, 0:W].astype(np.float32)
    return _GRID[H]


def lamps(f, dark, lights):
    """Night falls over the picture (dark: what is left of r, g, b) and each light (x, y, radius, colour, strength)
    brings it back around itself, in dithered steps."""
    n = f.shape[1] // W                 # worked out in the scenery's big pixels
    H = f.shape[0] // n
    yy, xx = grid(H)
    b = bayer(H, W)
    lit = np.empty((H, W, 3), np.float32)
    lit[:] = np.asarray(dark, np.float32)
    for x, y, r, col, a in lights:
        x, y, r = x / n, y / n, r / n
        if a > 0.01:
            u = np.clip(1 - np.hypot(xx - x, (yy - y) * 1.1) / r, 0, 1)
            lit += ((np.floor(u * 9 + b) / 9) ** 1.6 * a)[..., None] * (np.asarray(col, np.float32) / 255)
    f *= lit if n == 1 else fine(lit)


def blocks(f):
    """y, x and dither for every pixel of f, stepping in the scenery's big pixels."""
    n = f.shape[1] // W
    yy, xx = grid(f.shape[0] // n)
    if n == 1:
        return yy, xx, bayer(*f.shape[:2])
    return fine(yy) * n + n / 2, fine(xx) * n + n / 2, fine(bayer(f.shape[0] // n, W))


def dots(f, x, y, col, a):
    """Many single pixels at once."""
    x, y = np.round(x).astype(int), np.round(y).astype(int)
    a = np.broadcast_to(np.asarray(a, np.float32), x.shape)
    ok = (x >= 0) & (x < f.shape[1]) & (y >= 0) & (y < f.shape[0]) & (a > 0.02)
    a = a[ok][:, None]
    f[y[ok], x[ok]] = f[y[ok], x[ok]] * (1 - a) + np.broadcast_to(col, x.shape + (3,))[ok] * a


class Glow:
    """Somebody made of light. draw(picture, t, cam) paints the figure as usual; show() turns it into light with a halo.
    It can gather out of loose grains and come apart into them again: sparks that rise, or mist the wind takes."""

    def __init__(self, seed, H, draw, low="#e8a45c", high="#fff8e8", halo="#ffb864", grains=520):
        self.rng, self.H, self.draw, self.n = np.random.default_rng(seed + 311), H, draw, grains
        self.low, self.high, self.halo = rgb(low), rgb(high), rgb(halo)
        self.turns = []   # (start, end, -1 gathers / +1 parts, field, grains)

    def _mask(self, t, cam=(1.0, 0.0, 0.0)):
        n = 1 if cam[0] < 1.5 and cam[1] == 0 and cam[2] == 0 else FINE
        buf = np.full((self.H * n, W * n, 3), -1.0, np.float32)
        self.draw(buf, t, cam)
        return buf, buf.min(-1) >= 0

    def turn(self, t0, t1, way=(0.0, -16.0), gather=False, first=(0.0, 1.0), life=2.6, stir=5.0):
        """Between t0 and t1 the figure comes apart (or together), beginning at the side first points to;
        the grains drift the way given, pixels a second."""
        r = self.rng
        _, m = self._mask(t1 if gather else t0)
        yy, xx = grid(self.H)
        ys, xs = np.nonzero(m)
        if len(ys) < 8:
            return
        ramp = -(first[0] * (xx - xs.mean()) / (np.ptp(xs) + 1) + first[1] * (yy - ys.mean()) / (np.ptp(ys) + 1))
        field = ramp + (noise(r, W, self.H, 11, 11, 3) - 0.5) * 0.7
        rank = np.sort(field[m])
        field = np.searchsorted(rank, field).astype(np.float32) / len(rank)   # an even flow from start to end
        i = r.integers(0, len(ys), self.n)
        g = dict(x=xs[i] + r.uniform(-.5, .5, self.n), y=ys[i] + r.uniform(-.5, .5, self.n), t=t0 + (t1 - t0) * field[ys[i], xs[i]],
                 vx=way[0] * r.uniform(0.6, 1.5, self.n), vy=way[1] * r.uniform(0.5, 1.6, self.n), ph=r.uniform(0, 6.3, self.n),
                 life=life * r.uniform(0.6, 1.3, self.n), stir=stir * r.uniform(0.4, 1.2, self.n))
        self.turns.append((t0, t1, -1 if gather else 1, field, g))

    def there(self, t):
        """How much of the figure there is, 0 to 1: the light it gives."""
        a = 0.0 if self.turns and self.turns[0][2] < 0 else 1.0
        for t0, t1, way, *_ in self.turns:
            if t >= t0:
                u = min((t - t0) / (t1 - t0), 1.0)
                a = u if way < 0 else 1 - u
        return a

    def show(self, f, t, cam=(1.0, 0.0, 0.0), a=1.0):
        z, ox, oy = cam
        here = self.there(t)
        if here > 0.004:
            buf, m = self._mask(t, cam)
            for t0, t1, way, field, _ in self.turns:
                if t0 <= t < t1:
                    yy, xx = np.ogrid[0:f.shape[0], 0:f.shape[1]]
                    fld = field[np.clip((yy - oy) / z, 0, self.H - 1).astype(int), np.clip((xx - ox) / z, 0, W - 1).astype(int)]
                    u = (t - t0) / (t1 - t0)
                    m = m & (fld <= u if way < 0 else fld > u)
            im = Image.fromarray(np.where(m, 255, 0).astype(np.uint8))
            near = np.asarray(im.filter(ImageFilter.GaussianBlur(2.2 * z)), np.float32) / 255
            far = np.asarray(im.filter(ImageFilter.GaussianBlur(9 * z)), np.float32) / 255
            far = np.floor(far * 14 + blocks(f)[2]) / 14
            f += (near * 0.55 + far * 0.75)[..., None] * self.halo * a
            v = np.clip((buf[m].mean(-1, keepdims=True) / 255 - 0.26) / 0.68, 0, 1)
            f[m] = f[m] * (1 - a) + (self.low * (1 - v) + self.high * v) * a
        for t0, t1, way, _, g in self.turns:
            if t0 - 4 < t < t1 + 5:
                age = (t - g["t"]) * way
                on = (age > 0) & (age < g["life"])
                if not on.any():
                    continue
                q = {k: v[on] for k, v in g.items()}
                age = age[on]
                for k in range(3):  # each grain draws a short tail
                    s = np.maximum(age - k * 0.07, 0)
                    x = q["x"] + q["vx"] * s * (0.4 + 0.3 * s) + np.sin(s * 2.1 + q["ph"]) * q["stir"] * np.minimum(s, 1.5)
                    y = q["y"] + q["vy"] * s * (0.4 + 0.3 * s) + np.cos(s * 1.7 + q["ph"] * 2) * q["stir"] * 0.6 * np.minimum(s, 1.5)
                    fade = (1 - age / q["life"]) ** 0.8 * (0.9 - 0.3 * k) * a
                    mix = (0.5 + 0.5 * np.sin(t * 8 + q["ph"]))[:, None]
                    X, Y, col = x * z + ox, y * z + oy, self.halo * (1 - mix) + self.high * mix
                    for i, j in ((0, 0), (1, 0), (0, 1), (1, 1))[:4 if k == 0 else 1]:
                        dots(f, X + i, Y + j, col, fade)
