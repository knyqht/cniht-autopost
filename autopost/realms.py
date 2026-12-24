"""Game-like worlds, drawn as original pixel art with the same interface as art.Scene (render(t) -> uint8 frame):

  Realm    other-worlds: a castle on floating islands above the clouds, a whale of stars swimming over a
           still sea, or a ring of old stone on a hill with a galaxy turning inside it.

The knight's own scenes are in knight_scenes.py, knight_tales.py, princess.py, visions.py and vigils.py, the caves in caves.py.

Each world lists its sounds as (time, kind) events and picks a sound mood for the soundtrack.
"""
from __future__ import annotations

import math

import numpy as np

from .art import W, bayer, noise, rgb
from .pixels import FINE, fine, shift

TAU = 2 * math.pi


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _px(f, x, y, col, a=1.0):
    x, y = int(round(x)), int(round(y))
    if 0 <= x < f.shape[1] and 0 <= y < f.shape[0]:
        if f.shape[1] > W:  # on the fine grid a pixel of scenery is still a big one
            f[y:y + FINE, x:x + FINE] = f[y:y + FINE, x:x + FINE] * (1 - a) + col * a
        else:
            f[y, x] = f[y, x] * (1 - a) + col * a


def _rect(f, x0, y0, x1, y1, col, a=1.0):
    x0, x1 = max(int(x0), 0), min(int(x1), f.shape[1])
    y0, y1 = max(int(y0), 0), min(int(y1), f.shape[0])
    if x1 > x0 and y1 > y0:
        f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a


def _line(f, x0, y0, x1, y1, col, a=1.0):
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for i in range(n + 1):
        u = i / n
        _px(f, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, col, a)


def _gradient(H, cols, top=0, bottom=None):
    """Dithered vertical gradient through a list of hex colours."""
    bottom = bottom or H
    c = np.stack([rgb(x) for x in cols])
    n = len(cols) - 1
    y = np.clip((np.arange(H, dtype=np.float32)[:, None] - top) / max(1, bottom - top), 0, 1) * n
    i = np.minimum(y.astype(int), n - 1)
    pick = np.where(y - i > bayer(H, W), i + 1, i)
    return c[np.minimum(pick, n)].astype(np.float32)


class World:
    """Common attributes the renderer and soundtrack expect from a scene."""
    life = None
    weather = None
    shore = None
    season = "summer"

    def __init__(self, seed: int, height: int, mood: str):
        self.rng = np.random.default_rng(seed + 9001)
        self.seed, self.H, self.mood = seed, height, mood
        self.tint = np.ones(3, np.float32)
        self.horizon = int(height * 0.55)
        self.ground_y = np.full(W, int(height * 0.8))
        self.focus = (W // 2, int(height * 0.6))
        self.fx: list[str] = []
        self.events: list[tuple] = []
        self.sound = "realm"
        self.subject = type(self).__name__.lower()


# =========================================================================== realms
SKIES = {  # from the top of the sky to the horizon, then the light on things
    "ember": (("#160c2e", "#3a1c56", "#7a3468", "#d0685e", "#ffc27a"), "#ffcf9a"),
    "jade": (("#04141e", "#0c3444", "#1a6266", "#4ea082", "#d8eaa0"), "#e6f4c0"),
    "rose": (("#120a28", "#34184e", "#6e2e72", "#c45a86", "#ffb0a0"), "#ffd0c4"),
    "azure": (("#060c1e", "#101e46", "#24407a", "#4a7ab0", "#b8dcf0"), "#dcecff"),
}


class Realm(World):
    def __init__(self, seed: int, height: int, dur: float = 25.0):
        super().__init__(seed, height, "realm")
        rng = self.rng
        self.dur, self.kind = dur, str(rng.choice(["islands", "whale", "ring"]))
        names = {"islands": list(SKIES), "whale": ["azure", "rose", "jade"], "ring": ["rose", "azure", "jade"]}[self.kind]
        cols, light = SKIES[str(rng.choice(names))]
        self.cols, self.lit = cols, rgb(light)
        self.yy, self.xx = np.mgrid[0:height, 0:W].astype(np.float32)
        self.b = bayer(height, W)
        self.events = [(None, "drone")] + [(float(t), "chime") for t in sorted(rng.uniform(1, 24, int(rng.integers(5, 9))))]
        getattr(self, "_setup_" + self.kind)()

    # ------------------------------------------------------------ sky
    def _heavens(self, hz, river=0.6):
        """The sky with a river of stars across it."""
        rng, H = self.rng, self.H
        self.sky = _gradient(H, self.cols, 0, hz)
        slope, off = rng.choice([-1, 1]) * rng.uniform(0.5, 0.9), rng.uniform(0.18, 0.34) * H
        d = (self.yy - off - (self.xx - W / 2) * slope) / 34
        n = noise(rng, W, H, 26, 26, 5)
        band = np.exp(-d * d) * np.clip(n * 1.9 - 0.45, 0, 1) * np.clip(1.25 - self.yy / hz, 0, 1)
        a = np.floor(band * river * 6 + self.b * 0.95) / 6
        dust = rgb(self.cols[3]) * 0.4 + 150
        self.sky = self.sky * (1 - a[..., None]) + dust * a[..., None]
        self.stars = []
        while len(self.stars) < 170:
            x, y = int(rng.integers(0, W)), int(rng.integers(0, int(hz * 0.86)))
            if rng.random() < 0.35 + 0.65 * band[y, x] * 2:
                self.stars.append((x, y, rng.uniform(0.3, 1), rng.uniform(1, 4), rng.uniform(0, 6.3), rng.random() < 0.09))

    def _planet(self, px, py, r):
        rng, xx, yy = self.rng, self.xx, self.yy
        d = np.hypot(xx - px, yy - py)
        disc = d < r
        pc = rgb(str(rng.choice(["#d89a6a", "#8ab0d8", "#c8b4e8", "#e0c890"])))
        u = (yy - py) + (xx - px) * 0.28
        bands = noise(rng, W, self.H, 60, 5, 3) * 0.7 + 0.3 * np.sin(u * 0.55 + 4 * noise(rng, W, self.H, 26, 9, 2))
        side = np.clip(0.30 + 0.85 * ((px - xx) * 0.6 + (py - yy) * 0.75) / r + 0.16, 0.10, 1.08)
        tone = np.floor((side * (0.72 + 0.42 * bands)) * 7 + self.b) / 7
        body = pc * tone[..., None] + self.sky * 0.22
        glow = np.clip(1 - (d - r) / 26, 0, 1) ** 2 * (d >= r) * 0.34
        self.sky += glow[..., None] * pc * 0.6
        self.sky[disc] = body[disc]
        q = np.hypot(xx - px, ((yy - py) + (xx - px) * 0.22) / 0.26)
        ring = ((q > r * 1.42) & (q < r * 1.62)) | ((q > r * 1.70) & (q < r * 1.80))
        ring &= ((yy - py) + (xx - px) * 0.22 > 0) | ~disc
        self.sky[ring] = (self.sky * 0.35 + rgb("#f4e4c8") * 0.62)[ring]

    def _clouds(self, y, thick, seed_scale, tone):
        """One bank of a sea of clouds; twice as wide as the picture, so it can drift."""
        n = noise(self.rng, W * 2, self.H, seed_scale, seed_scale * 0.36, 5)
        n = np.concatenate([n[:, :W], n[:, W - 1::-1]], 1)
        yy = np.arange(self.H, dtype=np.float32)[:, None]
        rise = np.clip((yy - y) / thick, -1.4, 1)
        m = n + rise * 0.62 > 0.62
        edge = m & ~shift(m, 0, 2)
        lum = np.clip(0.74 + (n - shift(n, 5, 5)) * 1.9 - np.clip((yy - y) / thick, 0, 2) * 0.24, 0, 1)
        lum = np.floor(lum * 5 + bayer(self.H, W * 2) * 0.9) / 5
        dark, light = rgb(self.cols[2]) * 0.6 + rgb(self.cols[3]) * 0.4, self.lit * 0.55 + rgb(self.cols[4]) * 0.45
        img = dark * (1 - lum[..., None]) + light * lum[..., None]
        img[edge] = np.minimum(light * 1.06, 255)
        return m, img * tone

    # ------------------------------------------------------------ islands above the clouds
    def _setup_islands(self):
        rng, H = self.rng, self.H
        self.horizon = int(H * 0.8)
        self._heavens(int(H * 0.82))
        self._planet(rng.uniform(0.2, 0.8) * W, rng.uniform(0.09, 0.17) * H, rng.uniform(26, 40))
        self.banks = [(*self._clouds(H * y, H * th, sc, tone), sp) for y, th, sc, tone, sp in
                      ((0.70, 0.10, 34, 0.74, 1.0), (0.80, 0.09, 44, 0.9, 2.2), (0.93, 0.08, 60, 1.04, 4.6))]
        self.green = [rgb(c) for c in (("#2c5c34", "#3f7e3e", "#5ea24a", "#8cc862") if rng.random() < 0.6 else ("#4a3466", "#6a4888", "#9464ac", "#c890d0"))]
        big = rng.uniform(100, 116)
        cx = W / 2 + rng.uniform(-14, 14)
        s = rng.choice([-1, 1])
        self.isles = []   # (picture, x, y, phase, speed, how far away, falls)
        for x, y, w, far, what in ((W / 2 - s * rng.uniform(64, 84), H * 0.50, 30, 0.55, "tree"), (W / 2 + s * rng.uniform(70, 88), H * 0.555, 40, 0.42, "ruin"),
                                   (W / 2 + s * rng.uniform(30, 52), H * 0.475, 20, 0.62, ""), (W / 2 - s * rng.uniform(72, 90), H * 0.72, 46, 0.15, "house"),
                                   (cx, H * 0.635, big, 0.0, "castle"), (W / 2 + s * rng.uniform(66, 84), H * 0.77, 38, 0.0, "tree")):
            img, ox, oy, falls = self._isle(int(w), what, far)
            self.isles.append((img, int(x - ox), int(y - oy), rng.uniform(0, 6.3), rng.uniform(0.35, 0.7), far, falls))
        self.flyer = (s, rng.uniform(0.50, 0.56) * H, rng.uniform(0, 6))
        self.focus = (int(cx), int(H * 0.62))
        self.fx = ["sparkles", "motes"]
        self.events += [(None, "waterfall"), (None, "wind")]

    def _isle(self, w, what, far):
        """A floating island as a picture: turf over hanging rock, and what stands on it."""
        rng = self.rng
        room = {"castle": 78, "house": 26, "tree": 26, "ruin": 24}.get(what, 6)
        deep = int(w * rng.uniform(0.72, 0.86)) + 8
        h, pad = room + deep + 6, 6
        img = np.zeros((h, w + 2 * pad, 4), np.float32)
        yy, xx = np.mgrid[0:h, 0:w + 2 * pad].astype(np.float32)
        b, n = bayer(h, w + 2 * pad), noise(rng, w + 2 * pad, h, 9, 13, 4)
        u = (xx - pad - w / 2) / (w / 2)
        top = room + 2.5 * np.abs(u) ** 3 + 2.0 * (noise(rng, w + 2 * pad, 4, 12, 4, 3)[1] - 0.5)
        spike = noise(rng, w + 2 * pad, 4, max(w * 0.13, 5), 4, 3)[2]
        bottom = room + deep * np.clip(1 - np.abs(u) ** 1.5, 0, 1) * (0.55 + 0.6 * spike) + 3
        d = yy - top
        rock = (d >= 0) & (yy < bottom) & (np.abs(u) < 1)
        g = (n - shift(n, 3)) * 2.6 - np.clip(d / deep, 0, 1) * 0.42 - u * 0.10 + 0.56 + (b - 0.5) * 0.2
        tones = np.stack([rgb(c) for c in ("#2a2030", "#443444", "#645058", "#8a7070", "#b09488")])
        img[rock, :3] = tones[np.clip((g * 5).astype(int), 0, 4)][rock]
        img[rock, 3] = 1
        drape = 3.0 + 5 * noise(rng, w + 2 * pad, 4, 4, 4, 2)[1]
        turf = rock & (d < drape)
        green = np.stack(self.green)
        k = np.clip(3.2 - d * 0.55 + (n - 0.5) * 2.4 + (b - 0.5), 0, 3).astype(int)
        img[turf, :3] = green[k][turf]
        for _ in range(w // 7):  # roots hanging under it
            x = int(rng.integers(pad + 4, w + pad - 4))
            y0 = int(bottom[0, x] if bottom.ndim == 2 else bottom[x])
            for q in range(int(rng.integers(3, 9))):
                if 0 <= y0 + q < h:
                    img[y0 + q, x] = (*tones[1], 1)
        line = top[0] if top.ndim == 2 else top
        at = lambda x: int(line[int(np.clip(x, 0, w + 2 * pad - 1))])  # noqa: E731
        c = pad + w / 2
        if what == "castle":
            self._keep(img, int(c - w * 0.03), at(c) + 2)
            for q in (-0.40, -0.31, 0.30, 0.38, 0.42):
                self._bush(img, c + q * w, at(c + q * w) + 1, rng.uniform(6, 10))
        elif what == "tree":
            self._bush(img, c, at(c) + 1, 15)
        elif what == "house":
            self._bush(img, c + 13, at(c + 13) + 1, 12)
            self._cot(img, int(c - 6), at(c) + 2)
        elif what == "ruin":
            for q, tall in ((-11, 15), (-4, 19), (5, 8), (11, 17)):
                y = at(c + q) + 2
                img[y - tall:y, int(c + q):int(c + q) + 4] = (*tones[4], 1)
                img[y - tall:y, int(c + q) + 3] = (*tones[2], 1)
            y = at(c) + 2
            img[y - 21:y - 18, int(c - 12):int(c + 1)] = (*np.minimum(tones[4] * 1.1, 255), 1)
        if far:  # the air in between
            img[..., :3] = img[..., :3] * (1 - far) + (rgb(self.cols[3]) * 0.75 + rgb(self.cols[2]) * 0.25) * far
        falls = [(int(c + q * w), at(c + q * w) + 2) for q in ((-0.36, 0.22) if what == "castle" else (0.2,) if what == "house" else ())]
        return img, c, room, falls

    def _bush(self, img, x, base, size):
        """A round tree lit from above."""
        rng, green = self.rng, self.green
        base = int(base)
        img[base - int(size * 0.7):base, int(x):int(x) + max(int(size * 0.16), 1)] = (*rgb("#4a3228"), 1)
        for _ in range(int(size * 1.6)):
            ox, oy, r = rng.normal(0, size * 0.28), -size * 0.95 + rng.normal(0, size * 0.22), size * rng.uniform(0.14, 0.26)
            for yy in range(int(-r), int(r) + 1):
                for xx in range(int(-r), int(r) + 1):
                    X, Y = int(x + ox + xx), int(base + oy + yy)
                    if xx * xx + yy * yy <= r * r and 0 <= Y < img.shape[0] and 0 <= X < img.shape[1]:
                        k = 1.7 - (oy + size * 0.95 + yy) / size * 3.2 - (ox + xx) / size + (bayer(2, 2)[Y % 2, X % 2] - 0.5)
                        img[Y, X] = (*green[int(np.clip(k, 0, 3))], 1)

    def _cot(self, img, x, base):
        wall, roof = rgb("#c8b090"), rgb("#8a4238")
        img[base - 8:base, x - 6:x + 7] = (*wall, 1)
        img[base - 8:base, x + 4:x + 7] = (*(wall * 0.7), 1)
        for k in range(7):
            img[base - 9 - k, x - 8 + k:x + 9 - k] = (*(roof * (0.8 + 0.06 * k)), 1)
        img[base - 6:base - 3, x - 4:x - 1] = (*rgb("#ffd880"), 1)
        img[base - 5:base, x + 1:x + 3] = (*rgb("#4a2c20"), 1)

    def _keep(self, img, x, base):
        """A white castle: five towers with steep blue roofs and lit windows."""
        rng = self.rng
        st = [rgb(c) for c in ("#6a6480", "#948ea6", "#c4bcc8", "#ece4e2")]
        rf = [rgb(c) for c in rng.choice([["#2c3a70", "#4458a0", "#6c84cc"], ["#6e2838", "#a03e48", "#cc6860"], ["#1e5a5c", "#2e8484", "#5cb4a8"]])]
        glow = rgb("#ffd070")

        def tower(cx, w, tall, roof):
            for q in range(-w, w + 1):
                v = q / w
                tone = 3 if v < -0.35 else 2 if v < 0.3 else 1 if v < 0.75 else 0
                img[base - tall:base, cx + q] = (*st[tone], 1)
                img[base - tall - 2:base - tall, cx + q] = (*np.minimum(st[tone] * 1.08, 255), 1)
            for q in range(tall // 5):  # courses of stone
                y = base - tall + 3 + q * 5
                img[y, cx - w + int(rng.integers(0, w + 1)):cx + w - int(rng.integers(0, w + 1)), :3] *= 0.9
            for k in range(roof):
                half = int((w + 2) * (1 - k / roof) ** 1.1 + 0.5)
                for q in range(-half, half + 1):
                    img[base - tall - 3 - k, cx + q] = (*rf[2 if q < -half * 0.3 else 1 if q < half * 0.45 else 0], 1)
            y = base - int(tall * 0.72)
            img[y:y + 4, cx - (w > 4):cx + 1] = (*glow, 1)
            if tall > 34:
                img[base - int(tall * 0.40):base - int(tall * 0.40) + 3, cx - (w > 4):cx + 1] = (*glow * 0.92, 1)
        tower(x - 13, 4, 32, 12)
        tower(x + 14, 4, 37, 14)
        tower(x + 1, 6, 48, 19)
        # wall in front, with a gate
        for q in range(-27, 28):
            up = 17 + 2 * ((q + 27) % 5 < 3)
            img[base - up:base, x + q] = (*st[2 if q < 8 else 1], 1)
        img[base - 12:base - 11, x - 27:x + 28, :3] *= 0.88
        for k, half in enumerate((3, 3, 3, 3, 3, 3, 2, 2, 1)):
            img[base - 1 - k, x - half:x + half + 1] = (*(rgb("#5a3420") if k < 7 else rgb("#3c2418")), 1)
        tower(x - 27, 5, 25, 12)
        tower(x + 27, 5, 28, 13)
        self.flags = [(x + 1 - img.shape[1] // 2, base - 48 - 22, rf[1])]

    def _draw_islands(self, f, t):
        for i, (m, img, sp) in enumerate(self.banks):
            if i == 1:
                self._flying(f, t)
                for isle in self.isles[:-1]:
                    self._float(f, t, isle)
            if i == 2:
                self._float(f, t, self.isles[-1])
            off = int(t * sp + 40 * i) % (2 * W)
            idx = (np.arange(W) + off) % (2 * W)
            mm = m[:, idx]
            f[mm] = img[:, idx][mm]

    def _float(self, f, t, isle):
        img, x, y, ph, sp, far, falls = isle
        y0 = int(round(y + math.sin(t * sp + ph) * 2.4 * (1 - far * 0.5)))
        h, w = img.shape[:2]
        ys, xs = slice(max(0, y0), min(self.H, y0 + h)), slice(max(0, x), min(W, x + w))
        if ys.stop <= ys.start or xs.stop <= xs.start:
            return
        sub = img[ys.start - y0:ys.stop - y0, xs.start - x:xs.stop - x]
        m = sub[..., 3] > 0
        f[ys, xs][m] = sub[..., :3][m]
        for fx, fy in falls:  # water leaves the island and is mist before it lands
            end = int(self.H * 0.86)
            for yy in range(y0 + fy, end):
                u = (yy - y0 - fy) / (end - y0 - fy)
                half = 2.0 + 3.0 * u
                for q in range(int(-half), int(half) + 1):
                    v = math.sin(yy * 0.42 - t * 11 + q * 1.9 + fx) + 0.6 * math.sin(yy * 0.17 - t * 7 + q)
                    c = np.array([236, 248, 255], np.float32) if v > 0.3 else np.array([150, 196, 230], np.float32)
                    if self.b[yy % self.H, (x + fx + q) % W] > u * 1.1 - 0.3:
                        _px(f, x + fx + q, yy, c, 0.95 * (1 - u * 0.6))

    def _flying(self, f, t):
        """Far off, a small dragon rides the wind."""
        s, y, ph = self.flyer
        X = W / 2 + s * (-150 + 11.5 * t)
        Y = y + math.sin(t * 0.7 + ph) * 5
        c = rgb(self.cols[1]) * 0.9
        flap = math.sin(t * 3.4 + ph)
        for k in range(17):
            _px(f, X - s * (k - 6), Y + math.sin(k * 0.45 - t * 2) * 1.4, c)
            if k < 9:
                _px(f, X - s * (k - 6), Y + 1 + math.sin(k * 0.45 - t * 2) * 1.4, c)
        for k in range(11):  # wings
            for q in range(max(1, 6 - abs(k - 4))):
                _px(f, X + s * (3 - k * 0.55 - q), Y - k * 0.8 * flap - 1 + q * 0.2, c)
        for q in range(3):
            _px(f, X + s * (8 + q), Y - 1 + q * 0.4, c)

    # ------------------------------------------------------------ a whale of stars
    def _setup_whale(self):
        rng, H = self.rng, self.H
        hz = self.horizon = int(H * 0.755)
        self._heavens(hz, 0.8)
        n = noise(rng, W, 4, 30, 4, 4)[1]
        far = (hz - 5 - n * 15).astype(int)
        m = (self.yy >= far[None, :]) & (self.yy < hz)
        self.sky[m] = rgb(self.cols[2]) * 0.55 + rgb(self.cols[3]) * 0.2
        self.way = float(rng.choice([-1, 1]))
        self.size = rng.uniform(1.0, 1.12)
        self.specks = [(rng.uniform(0.03, 0.9), rng.uniform(-0.8, 0.75), rng.uniform(0.8, 3), rng.uniform(0, 6.3), rng.random() < 0.16) for _ in range(120)]
        self.trail = [(rng.uniform(0, 1), rng.normal(0, 1), rng.uniform(0, 6.3)) for _ in range(90)]
        self.boat = W / 2 - self.way * rng.uniform(16, 34)
        self.focus = (W // 2, int(H * 0.58))
        self.fx = ["sparkles"]
        self.events += [(None, "hum"), (None, "stream")]

    def _whale(self, f, t):
        """Seen from the side, swimming toward self.way. Its skin is the night sky."""
        from .knight import loose
        s, L = self.way, 118.0
        X = W / 2 - s * (t - self.dur * 0.5) * 3.2 * -1
        Y = self.H * 0.575 + math.sin(t * 0.55) * 5
        deep, mid, pale = rgb(self.cols[1]) * 0.75 + 8, rgb(self.cols[2]) * 0.95, rgb(self.cols[4]) * 0.8 + 40
        bend = lambda u: math.sin(t * 1.1 - u * 3.0) * 11 * u ** 1.9 + 2 * math.sin(t * 0.55) * (1 - u)  # noqa: E731
        up = lambda u: 19.5 * min(1, (u / 0.24) ** 0.55) * (1 - max(0, (u - 0.24) / 0.76) ** 1.35) + 2.0  # noqa: E731
        down = lambda u: 17.5 * min(1, (u / 0.30) ** 0.7) * (1 - max(0, (u - 0.36) / 0.64) ** 0.9) + 1.8  # noqa: E731
        P = lambda u, v: (s * (0.5 - u) * L, bend(u) + (up(u) * v if v > 0 else down(u) * v))  # noqa: E731
        us = np.linspace(0, 1, 26)

        def draw(i):
            a, tip = 0.45 * math.sin(t * 1.1 - 3.5), P(1.0, 0)
            for q, tone in ((1, 0.8), (-1, 1.0)):  # flukes
                i.poly([P(0.95, 1), (tip[0] - s * 9, tip[1] + q * 5 + a * 12), (tip[0] - s * 21, tip[1] + q * 13 + a * 16),
                        (tip[0] - s * 14, tip[1] + q * 3 + a * 11), P(0.95, -1)], mid * tone)
            fl = math.sin(t * 1.1 + 0.6)
            r = P(0.34, -0.5)
            i.poly([r, (r[0] - s * 13, r[1] - 12 - 8 * fl), (r[0] - s * 28, r[1] - 17 - 13 * fl), (r[0] - s * 14, r[1] - 3)], deep * 0.8)
            i.poly([P(u, 1) for u in us] + [P(u, -1) for u in us[::-1]], deep)
            i.poly([P(u, 0.92) for u in us[2:-3]] + [P(u, 0.35) for u in us[2:-3][::-1]], deep * 0.55 + mid * 0.45)
            i.poly([P(u, -0.30 - 0.25 * u) for u in us[:16]] + [P(u, -1) for u in us[:16][::-1]], pale * 0.72)
            for q in np.linspace(-0.45, -0.92, 5):
                i.path([P(u, q) for u in us[1:15]], 0.8, pale * 0.5)
            i.path([P(u, -0.22 - 1.4 * (0.2 - u) ** 2) for u in us[:6]], 1.0, deep * 0.5)
            r = P(0.30, -0.42)
            i.poly([r, (r[0] - s * 10, r[1] - 16 + 9 * fl), (r[0] - s * 24, r[1] - 25 + 15 * fl), (r[0] - s * 18, r[1] - 9 + 5 * fl), P(0.42, -0.40)], mid)
            i.poly([P(0.66, 0.9), (P(0.72, 1)[0], P(0.72, 1)[1] + 6), P(0.75, 0.9)], mid * 0.9)
            e = P(0.175, -0.06)
            i.disc(e, 1.7, deep * 0.35)
            i.disc((e[0] + s * 0.4, e[1] + 0.5), 0.7, np.array([255, 250, 230], np.float32))
        g = np.clip(1 - np.hypot((self.xx - X) / 120, (self.yy - Y) / 62), 0, 1) ** 1.6
        f += (np.floor(g * 7 + self.b * 0.9) / 7)[..., None] * (rgb(self.cols[3]) * 0.42 + 10)
        for u, v, ph in self.trail:  # stardust it leaves behind
            q = (u + t * 0.05) % 1
            x, y = X - s * (L * 0.42 + q * 100), Y - math.sin(t * 1.1 - 3.4 - q * 2) * 8 + v * (4 + 13 * q)
            _px(f, x, y, self.lit, max(0, (1 - q)) * (0.45 + 0.55 * math.sin(t * 3 + ph)) if math.sin(t * 3 + ph) > -0.6 else 0)
        loose(f, [(X, Y, self.size, draw)], rim=self.lit * 0.6 + 60, pad=95)
        for u, v, sp, ph, big in self.specks:
            x, y = P(u, v)
            a = 0.35 + 0.65 * max(0, math.sin(t * sp + ph))
            x, y = X + x * self.size, Y - y * self.size
            _px(f, x, y, np.array([255, 252, 236], np.float32), a)
            if big and a > 0.7:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    _px(f, x + dx, y + dy, self.lit, a * 0.5)

    def _draw_whale(self, f, t):
        self._whale(f, t)
        H, hz = self.H, self.horizon
        for y in range(hz, H):  # the sea holds all of it
            u = (y - hz) / (H - hz)
            k = math.sin(y * 0.8 + t * 1.5) * (0.4 + 2.6 * u) + math.sin(y * 0.27 - t * 0.9) * (0.3 + 1.6 * u)
            f[y] = np.roll(f[max(hz - 1 - int((y - hz) * 1.9), 0)], int(round(k)), 0) * (0.74 - 0.26 * u) + rgb(self.cols[0]) * 0.20
        f[hz] = f[hz] * 0.6 + self.lit * 0.25
        # someone in a small boat, with a lantern
        from .knight import loose
        x, y = self.boat + math.sin(t * 0.3) * 3, hz + 34 + math.sin(t * 0.9) * 0.9
        s, tilt = self.way, 0.03 * math.sin(t * 0.8)
        wood, cloak = rgb("#5c3a28"), rgb("#1c1a2a")

        def draw(i):
            R = lambda a, b: (a * math.cos(tilt) - b * math.sin(tilt), a * math.sin(tilt) + b * math.cos(tilt))  # noqa: E731
            i.poly([R(-s * 5, 3), R(-s * 6.5, 10), R(-s * 3.5, 15.5), R(s * 0.5, 14), R(s * 3, 7), R(s * 5, 3)], cloak)
            i.disc(R(-s * 0.8, 16.6), 3.2, cloak * 1.35)
            i.path([R(s * 15, 5), R(s * 16, 17), R(s * 20, 18.5)], 1.0, wood * 0.8)
            i.poly([R(-22, 6), R(-15, -2.5), R(15, -2.5), R(22, 6), R(17, 3.6), R(-17, 3.6)], wood)
            i.path([R(-21, 5.4), R(-16, 3.2), R(16, 3.2), R(21, 5.4)], 1.2, wood * 1.5)
            i.path([R(-17, 0.6), R(17, 0.6)], 0.7, wood * 0.65)
            i.disc(R(s * 20, 15.5), 1.9, np.array([255, 214, 120], np.float32))
        lx, ly = x + s * 20, y - 15.5
        g = np.clip(1 - np.hypot(self.xx - lx, self.yy - ly) / 34, 0, 1) ** 2 * (0.9 + 0.08 * math.sin(t * 9))
        for k in range(26):  # its light and its shadow on the water
            q = math.sin(k * 1.3 + t * 2.4) * (0.6 + k * 0.07)
            for o in range(-1, 2):
                _px(f, lx + q + o, y + 5 + k, np.array([255, 200, 110], np.float32), 0.6 * (1 - k / 26))
            _px(f, x + q * 3, y + 4 + k * 0.4, cloak, 0.35)
        loose(f, [(x, y, 1.0, draw)], rim=self.lit * 0.55, pad=36)
        f += g[..., None] * np.array([120, 78, 30], np.float32)

    # ------------------------------------------------------------ the ring on the hill
    def _setup_ring(self):
        from .knight import LOOKS, Knight
        rng, H, xx, yy = self.rng, self.H, self.xx, self.yy
        self._heavens(int(H * 0.8))
        self.pcol = [rgb(c) for c in rng.choice([["#2a1060", "#7a3ae0", "#c89aff", "#fff0ff"], ["#063a4a", "#18a8b0", "#8af0dc", "#f4fff4"],
                                                 ["#4a1038", "#e0508a", "#ffb09a", "#fff4e0"], ["#0c1c5c", "#3a70f0", "#a0ccff", "#f8fcff"]])]
        for lift, wide, tone in ((0.66, 46, 0.55), (0.72, 34, 0.34)):  # far ranges
            r = (H * lift - (noise(rng, W, 4, wide, 4, 5)[1] - 0.4) * 62).astype(int)
            m = yy >= r[None, :]
            n = noise(rng, W, H, 12, 16, 4)
            lum = np.floor(np.clip(0.75 + (n - shift(n, 3)) * 3, 0.4, 1.3) * 5 + self.b) / 5
            self.sky[m] = ((rgb(self.cols[2]) * tone + rgb(self.cols[3]) * tone * 0.45) * lum[..., None])[m]
        d = self.d = int(rng.choice([-1, 1]))
        px, r = W / 2 + d * 14, 47.0
        gy = H * 0.80 + 5 * np.cos((np.arange(W) - px) / 60) * -1 + 4 * (noise(rng, W, 4, 30, 4, 3)[1] - 0.5)
        self.pc, self.pr = (px, float(gy[int(px)]) - r + 7), r
        self.horizon = int(H * 0.8)
        n, fine = noise(rng, W, H, 16, 6, 4), noise(rng, W, H, 3, 3, 2)
        g = yy >= gy[None, :]
        turf = np.stack([rgb(c) for c in ("#10181c", "#18262a", "#243a38", "#345248")])
        lum = 1.5 + (n - 0.5) * 4 + (fine - 0.5) * 1.6 - np.clip((yy - gy[None, :]) / 70, 0, 1) * 1.1 + (self.b - 0.5)
        self.sky[g] = turf[np.clip(lum.astype(int), 0, 3)][g]
        self.rad, self.ang = np.hypot(xx - px, yy - self.pc[1]), np.arctan2(yy - self.pc[1], xx - px)
        stone = np.stack([rgb(c) for c in ("#2c2a38", "#464456", "#666478", "#8e8c9c", "#b8b4be")])
        # the ring: great wedges of worn stone
        rr = self.rad + (fine - 0.5) * 2.4
        ring = (rr >= r) & (rr < r + 12) & (yy < gy[None, :] + 4)
        seg = (self.ang / (2 * math.pi) * 18) % 1
        k = np.floor(self.ang / (2 * math.pi) * 18).astype(int) % 18
        cut = np.abs(seg - 0.5) > 0.455
        side = -np.sin(self.ang) * 0.7 - np.cos(self.ang) * 0.4
        v = 2.0 + side * 1.1 + (n - 0.5) * 2.2 + ((k * 7) % 5 - 2) * 0.22 + (self.b - 0.5) * 0.9
        self.sky[ring] = stone[np.clip(v.astype(int), 0, 4)][ring]
        self.sky[ring & cut] = stone[0]
        inner = ring & (rr < r + 1.8)
        self.sky[inner] = stone[1]
        self.carved = [(px + math.cos(a) * (r + 6.5), self.pc[1] + math.sin(a) * (r + 6.5), i) for i, a in enumerate((np.arange(18) + 0.5) / 18 * 2 * math.pi)
                       if self.pc[1] + math.sin(a) * (r + 6.5) < gy[int(px)] - 2]
        for q, tall, w in ((-88, 40, 11), (-70, 26, 8), (76, 34, 10), (94, 46, 12)):  # standing stones
            x = px + q + rng.uniform(-3, 3)
            if not 2 < x < W - 2:
                continue
            base = gy[int(np.clip(x, 0, W - 1))] + 5
            lean = rng.uniform(-0.1, 0.1)
            m = (np.abs(xx - x - (base - yy) * lean) < w / 2 * (1 - 0.25 * (base - yy) / tall) + (fine - 0.5) * 2) & (yy < base) & (yy > base - tall + (n - 0.5) * 9)
            v = 1.7 + np.sign(px - x) * (xx - x) / w * 2.2 + (n - 0.5) * 2 + (self.b - 0.5)
            self.sky[m] = stone[np.clip(v.astype(int), 0, 3)][m]
        self.inside = (self.rad < r + 0.5) & (yy < gy[None, :] + 1)
        self.light = np.clip(1 - self.rad / 150, 0, 1) ** 1.6 * np.where(self.sky.sum(-1) > 0, 1, 0)
        self.gy = gy
        self.specks = [(rng.uniform(4, r - 2), rng.uniform(0, 6.3), rng.uniform(1, 4), rng.uniform(0, 6.3)) for _ in range(70)]
        # he has come this far, and stands before it
        kx = px - d * 47
        self.k = Knight(float(gy[int(kx)]) + 9, d, int(rng.integers(0, len(LOOKS))), 1.06, seed=1.4, wind=0.75 * d, x=kx - d * 30, stance=5.0, tint=(0.86, 0.84, 0.96),
                        rim="#%02x%02x%02x" % tuple(int(v) for v in self.pcol[2]), light=(0.9 * d, -0.2), hand=(7.0, -13.0), sang=-0.95, off=(-1.0, -22.0), head=-0.08)
        self.k.to(1.0, 4.4, "l", x=kx)
        self.k.to(6.4, 8.2, "s", off=(19.0, 1.0), lean=0.06, head=-0.16)     # he holds a hand out to it
        self.k.to(self.dur - 5.2, self.dur - 3.8, "s", off=(1.0, -20.0), lean=0.0, head=0.10)
        self.k.bake(self.dur)
        self.events += [(tt, "step") for tt, _ in self.k.steps] + [(6.6, "cloth"), (None, "hum"), (None, "wind")]
        self.focus = (int(px), int(self.pc[1]))
        self.fx = ["sparkles"]

    def _draw_ring(self, f, t):
        cx, cy = self.pc
        c = self.pcol
        beat = 1 + 0.10 * math.sin(t * 1.2)
        f *= 1 + (self.light * 0.75 * beat)[..., None] * c[1] / 190
        f += (np.floor(self.light * 8 + self.b * 0.9) / 8 * 0.30 * beat)[..., None] * c[1]
        # a galaxy turning slowly inside the stone
        q = np.log(np.maximum(self.rad, 1.0))
        arm = 0.5 + 0.5 * np.sin(self.ang * 2 + q * 3.6 - t * 0.7)
        arm2 = 0.5 + 0.5 * np.sin(self.ang * 3 + q * 5.2 - t * 1.1 + 1.3)
        core = np.exp(-(self.rad / 13) ** 2)
        v = arm ** 1.7 * 1.9 + arm2 * 0.6 + core * 2.6 - (self.rad / self.pr) ** 2 * 0.9 + (self.b - 0.5) * 0.9
        m = self.inside
        pal = np.stack([c[0] * 0.42, c[0], c[1], c[2], c[3]])
        f[m] = pal[np.clip((v + 0.4).astype(int), 0, 4)][m]
        for r, a, sp, ph in self.specks:
            a += t * 9 / (r + 8)
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
            if y < self.gy[int(np.clip(x, 0, W - 1))]:
                _px(f, x, y, c[3], 0.4 + 0.6 * max(0, math.sin(t * sp + ph)))
        for x, y, i in self.carved:  # signs cut in the stone, waking in turn
            v = 0.35 + 0.65 * max(0.0, math.sin(t * 1.3 - i * 0.6))
            for dx, dy in ((0, -2), (0, -1), (0, 0), (0, 1), (-1 if i % 2 else 1, -1 if i % 3 else 1), (1 if i % 4 else -1, 0 if i % 2 else 1)):
                _px(f, x + dx, y + dy, c[2], v)
        for k in range(26):  # leaves and dust pulled toward it
            u = (t * 0.13 + k / 26) % 1
            a = k * 2.4 + u * 2.2
            r = (1 - u) ** 0.8 * 112 + 8
            y = cy + math.sin(a) * r * 0.7
            _px(f, cx + math.cos(a) * r, y, c[2] if k % 3 else c[3], min(1.0, u * 4) * 0.8)

    # ------------------------------------------------------------ frame
    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.sky.copy()
        for x, y, b, sp, ph, big in self.stars:
            if f[y, x].sum() < 330:
                v = b * (0.55 + 0.45 * math.sin(t * sp + ph))
                f[y, x] = f[y, x] * (1 - v) + np.array([250, 246, 230]) * v
                if big and v > 0.4:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        _px(f, x + dx, y + dy, np.array([250, 246, 230], np.float32), v * 0.4)
        getattr(self, "_draw_" + self.kind)(f, t)
        if self.kind == "ring":
            f = fine(f)
            self.k.draw(f, t, cam=(FINE, 0.0, 0.0))
        return np.clip(f, 0, 255).astype(np.uint8)


__all__ = ["Realm", "World"]
