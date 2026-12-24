"""Fantasy depths: caves the knight walks into with a torch (same interface as art.Scene: render(t) -> uint8 frame).

  gems       crystals as tall as he is; they wake and glow as he comes near.
  hoard      a hill of gold with a dragon asleep on it. He takes nothing, and as he leaves it opens one eye.
  mushrooms  a grotto of giant glowing mushrooms and drifting spores.
  gate       two stone knights guard a door; its runes light one after another, then it opens.
  fire       a river of lava under black rock.

Without a visitor the same caves are the backdrop for a fight below ground.
"""
from __future__ import annotations

import math

import numpy as np

from .knight import LOOKS, Knight, ell, loose
from .pixels import FINE, W, bayer, fine, noise, rgb, shift
from .realms import World, _ease, _px

KINDS = {  # rock from dark to light, the air in the distance, light that is always there
    "gems": (("#1a1830", "#2a2648", "#3e3862", "#565080", "#7670a0"), "#4a4a90", (0.40, 0.40, 0.56)),
    "hoard": (("#1e1410", "#34241a", "#503828", "#70503a", "#947050"), "#8a5c30", (0.46, 0.38, 0.32)),
    "mushrooms": (("#0e1c20", "#183034", "#26484a", "#3a6460", "#588478"), "#2c6a6c", (0.36, 0.46, 0.46)),
    "gate": (("#16181e", "#262a32", "#3a404a", "#545c66", "#767e86"), "#4c5a6c", (0.40, 0.42, 0.48)),
    "fire": (("#140e12", "#241a1e", "#382a2c", "#54403c", "#785a4e"), "#8a3418", (0.40, 0.32, 0.32)),
}
GEMS = {"amethyst": "#a050f0", "sapphire": "#3a80f8", "emerald": "#28d088", "ruby": "#f03c60", "aqua": "#38d8e8", "topaz": "#f8a830"}
GOLD = [rgb(c) for c in ("#4a2c0c", "#8a5a16", "#c88c24", "#f0c044", "#ffe88a", "#fffbe0")]


class Cave(World):
    def __init__(self, seed: int, height: int, dur: float = 25.0, kind: str | None = None, visitor: bool = True):
        super().__init__(seed, height, "dungeon")
        rng, H = self.rng, height
        self.sound, self.dur = "dungeon", dur
        self.kind = kind or str(rng.choice(["gems", "gems", "hoard", "hoard", "mushrooms", "gate", "fire"]))
        tones, mist, amb = KINDS[self.kind]
        self.tones, self.mist, self.amb = np.stack([rgb(c) for c in tones]), rgb(mist), np.array(amb, np.float32)
        self.fy = int(H * 0.80)              # where the floor begins
        self.ky = self.fy + 10               # where he walks
        self.d = int(rng.choice([-1, 1]))    # the way he is going
        self.yy, self.xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.b = bayer(H, W)
        self.alb, self.emit = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 3), np.float32)
        self.lights = []                     # (map, colour 0..1, brightness as a function of time)
        self.moving = []                     # drawn in every frame, behind him
        self.front = []                      # and in front of him
        self.pool = None
        self.twinkles = []                   # (x, y, colour, speed, phase)
        self.wake = 3.2 if visitor else -9.0
        self.cx = W / 2 + rng.uniform(-14, 14)
        self._rock()
        self.events = [(None, "drone")] + [(float(t), "drip") for t in sorted(rng.uniform(0.5, dur, int(rng.integers(5, 9))))]
        getattr(self, "_" + self.kind)()
        self.fx = {"gems": ["sparkles"], "hoard": ["motes"], "mushrooms": ["motes"], "gate": ["motes"], "fire": ["embers"]}[self.kind]
        self.ground_y = np.full(W, self.fy)
        self.horizon, self.focus = self.fy, (W // 2, self.fy)
        self.k = None
        if visitor:
            self._visitor()

    # ------------------------------------------------------------ rock
    def _shade(self, n, v=0.0):
        """Which tone of rock: lit on the side that faces the middle of the cave."""
        s = np.sign(self.cx - self.xx)
        g = np.where(s > 0, n - shift(n, 3), n - shift(n, -3))
        return np.clip(((0.44 + g * -2.2 + v + (self.b - 0.5) * 0.18) * 5).astype(int), 0, 4)

    def _rock(self):
        """Three arches of rock one inside the other, with stone teeth above and below."""
        rng, H, xx, yy = self.rng, self.H, self.xx, self.yy
        n, fine = noise(rng, W, H, 34, 44, 5), noise(rng, W, H, 13, 20, 4)
        cy = self.fy * 0.70
        air = np.exp(-((xx - self.cx) / 74) ** 2 - ((yy - cy) / 104) ** 2)
        far = self.tones[self._shade(n, 0.10)]
        a = np.floor((0.34 + 0.5 * air) * 7 + self.b) / 7
        self.alb[:] = far * (1 - a[..., None]) + self.mist * a[..., None]
        for _ in range(int(rng.integers(2, 4))):  # pillars where the teeth have met
            self._pillar(rng.uniform(20, W - 20), rng.uniform(5, 11), 0.42)
        q = np.hypot((xx - self.cx) / (W * 0.5), (yy - self.fy * 0.92) / (H * 0.62)) + (n - 0.5) * 0.42
        for lim, dim, haze, count in ((0.80, 0.84, 0.2, 15), (1.08, 0.5, 0.0, 11)):
            ring = (q > lim) & (yy < self.fy + 6)
            col = self.tones[self._shade(fine, 0.05)] * dim
            self.alb[ring] = (col * (1 - haze) + self.mist * haze)[ring]
            edge = ring & ~np.roll(ring, -1, 0)
            self.alb[edge] = self.tones[3] * dim
            for _ in range(count):
                x = int(rng.integers(4, W - 4))
                col_ = np.nonzero(~ring[: self.fy, x])[0]
                if len(col_) and col_[0] > 4:
                    self._tooth(x, int(col_[0]) - 3, rng.uniform(10, 46) * (0.6 + 0.4 * dim), 1, dim, haze)
        self.floor = (self.fy - 5 * noise(rng, W, 4, 26, 4, 3)[1]).astype(int)
        for _ in range(9):
            x = int(rng.choice([rng.uniform(0, 62), rng.uniform(W - 62, W)]))
            self._tooth(x, int(self.floor[min(x, W - 1)]) + 3, rng.uniform(8, 30), -1, 0.72, 0.1)
        d = yy - self.floor[None, :]
        v = 0.34 * np.exp(-np.maximum(d, 0) / 9) - 0.24 * np.clip(d / 60, 0, 1)
        slab = self.tones[self._shade(noise(rng, W, H, 22, 6, 4), v)]
        self.alb[d >= 0] = slab[d >= 0]

    def _tooth(self, x, y, ln, way, dim=1.0, haze=0.0):
        """A stalactite (way 1) or stalagmite (-1)."""
        half = 1.5 + ln * 0.13
        for k in range(int(ln)):
            w = half * (1 - k / ln) ** 0.8
            yy = int(y + way * k)
            for q in range(int(-w), int(w) + 1):
                if 0 <= yy < self.H and 0 <= x + q < W:
                    u = q / max(w, 0.8) * (1 if x < self.cx else -1)
                    c = self.tones[int(np.clip(2.1 + u * 1.7 + (self.b[yy, x + q] - 0.5), 0, 4))] * dim
                    self.alb[yy, x + q] = c * (1 - haze) + self.mist * haze

    def _pillar(self, x0, w, haze):
        v = np.clip((self.yy - self.H * 0.14) / (self.fy - self.H * 0.14), 0, 1) * 2 - 1
        half = w * (0.55 + 1.7 * np.abs(v) ** 3)
        off = (self.xx - x0 - np.sin(self.yy * 0.05 + x0) * 2) / half
        m = (np.abs(off) < 1) & (self.yy < self.fy + 2)
        s = 1 if x0 < self.cx else -1
        col = self.tones[np.clip((2.2 + off * s * 1.6 + (self.b - 0.5) * 1.1 + np.sin(self.yy * 0.5 + off * 3) * 0.3).astype(int), 0, 4)]
        self.alb[m] = (col * (1 - haze) + self.mist * haze)[m]

    def _light(self, x, y, r, col, fn, squash=1.0):
        y0, y1, x0, x1 = max(int(y - r / squash), 0), min(int(y + r / squash) + 2, self.H), max(int(x - r), 0), min(int(x + r) + 2, W)
        s = (slice(y0, y1), slice(x0, x1))
        m = np.clip(1 - np.hypot(self.xx[s] - x, (self.yy[s] - y) * squash) / r, 0, 1) ** 1.8
        self.lights.append((s, m[..., None] * (rgb(col) / 255 if isinstance(col, str) else col).astype(np.float32) * 1.15, fn))

    def _woken(self, t0):
        """Dim until he comes, then bright and slowly breathing."""
        return lambda t: 0.34 + 0.66 * _ease((t - t0) / 2.2) + 0.09 * math.sin(t * 1.4 + t0)

    # ------------------------------------------------------------ crystals
    def _crystal(self, x, y, ang, ln, w, col, haze=0.0):
        """A six-sided crystal growing from (x, y) along ang; its own light goes into the glow picture."""
        ca, sa = math.cos(ang), math.sin(ang)
        R = int(ln + w) + 2
        x0, x1, y0, y1 = max(int(x) - R, 0), min(int(x) + R, W), max(int(y) - R, 0), min(int(y) + R, self.H)
        if x1 <= x0 or y1 <= y0:
            return
        s = (slice(y0, y1), slice(x0, x1))
        dx, dy = self.xx[s] - x, self.yy[s] - y
        u, v = dx * ca + dy * sa, -dx * sa + dy * ca
        tip = w * 1.5
        half = np.where(u < ln - tip, w * (0.82 + 0.18 * u / ln), w * np.clip((ln - u) / tip, 0, 1))
        m = (u >= 0) & (u <= ln) & (np.abs(v) <= half)
        q = v / np.maximum(half, 0.6)
        if ca * (1 if x < self.cx else -1) < 0:
            q = -q
        tone = np.select([q < -0.42, q < 0.34], [0.42, 0.74], 1.05) + 0.22 * np.clip(u / ln, 0, 1) + (self.b[s] - 0.5) * 0.12
        seam = (np.abs(q + 0.42) < 0.09 * 6 / max(w, 2)) | (np.abs(q - 0.34) < 0.09 * 6 / max(w, 2)) | (u > ln - 2.5)
        c = col * tone[..., None]
        c[seam] = c[seam] * 0.45 + 255 * 0.5
        c = c * (1 - haze) + self.mist * haze
        self.alb[s][m] = np.clip(c, 0, 255)[m]
        self.emit[s][m] = (c / 255 * 0.42 * (1 - haze))[m]

    def _cluster(self, x, y, ang, size, col, haze=0.0, n=None):
        rng = self.rng
        n = n or int(rng.integers(4, 8))
        for k in sorted(range(n), key=lambda _: rng.random()):
            a = ang + (k / max(n - 1, 1) - 0.5) * rng.uniform(1.3, 1.9)
            ln = size * (1 - 0.55 * abs(k / max(n - 1, 1) - 0.5) * 2) * rng.uniform(0.7, 1.1)
            self._crystal(x + rng.uniform(-0.12, 0.12) * size, y, a, ln, max(ln * rng.uniform(0.09, 0.15), 1.6), col * rng.uniform(0.86, 1.1), haze)

    def _knob(self, x, y, r, way):
        """The lump of rock a cluster grows out of. way: where the crystals point."""
        n = noise(self.rng, W, self.H, 6, 6, 3)
        dx, dy = self.xx - x + math.cos(way) * r * 0.5, self.yy - y + math.sin(way) * r * 0.5
        m = np.hypot(dx / 1.25, dy) + (n - 0.5) * r * 0.9 < r * 0.86
        self.alb[m] = self.tones[self._shade(n, 0.12)][m] * 0.9
        self.emit[m] = 0

    def _gems(self):
        rng = self.rng
        names = list(rng.choice(list(GEMS), 3, replace=False))
        cols = [rgb(GEMS[n]) for n in names]
        up, down = -math.pi / 2, math.pi / 2
        for _ in range(4):  # far away
            x = rng.uniform(30, W - 30)
            self._cluster(x, self.fy - rng.uniform(4, 40), up, rng.uniform(16, 30), cols[int(rng.integers(0, 3))], 0.5)
        big = self.cx + rng.uniform(-10, 10)
        foot = self.floor[int(big)] + 4
        self._cluster(big, foot, up, rng.uniform(70, 84), cols[1], 0.22, 6)
        self._cluster(big, foot, up, rng.uniform(98, 122), cols[0], 0.06, 9)
        self._cluster(big, foot + 1, up, rng.uniform(26, 34), cols[0], 0.0, 9)
        self._knob(big, foot + 5, 12, up)
        self._light(big, self.fy - 46, 135, cols[0] / 255, self._woken(self.wake))
        for k, (x, y, a, size) in enumerate((
                (rng.uniform(2, 14), rng.uniform(210, 250), -0.35, rng.uniform(34, 52)),
                (W - rng.uniform(2, 14), rng.uniform(200, 250), math.pi + 0.35, rng.uniform(34, 52)),
                (rng.uniform(22, 60), rng.uniform(40, 66), down, rng.uniform(30, 52)),
                (W - rng.uniform(22, 60), rng.uniform(34, 60), down, rng.uniform(30, 52)),
                (rng.uniform(18, 46), self.fy + 5, up, rng.uniform(26, 44)),
                (W - rng.uniform(18, 46), self.fy + 5, up, rng.uniform(26, 44)))):
            c = cols[1 + k % 2]
            self._cluster(x, y, a, size, c, n=7)
            self._knob(x, y, size * 0.3, a)
            self._light(x + math.cos(a) * size * 0.5, y + math.sin(a) * size * 0.5, 74, c / 255, self._woken(self.wake + 0.7 + 0.5 * k))
        for _ in range(46):  # small stones set in the rock
            x, y = int(rng.integers(2, W - 3)), int(rng.integers(20, self.fy - 6))
            c = cols[int(rng.integers(0, 3))]
            self.alb[y, x:x + 2] = c * 0.8
            self.alb[y + 1, x:x + 2] = c * 0.5
            self.emit[y, x] = c / 255 * 0.5
            self.twinkles.append((x, y, np.minimum(c * 0.4 + 170, 255), rng.uniform(0.5, 1.3), rng.uniform(0, 6.3)))
        self.pool = (self.ky + 13, cols[0] * 0.22 + rgb("#0c1024") * 0.78)
        self.events += [(self.wake + 0.2 + 0.7 * k, "chime") for k in range(3)] + [(None, "hum")]

    # ------------------------------------------------------------ the hoard
    def _hoard(self):
        rng, xx, yy = self.rng, self.xx, self.yy
        c0 = self.cx + self.d * 18
        lump = noise(rng, W, 4, 18, 4, 3)[1]
        tall = 50 * np.exp(-((np.arange(W) - c0) / 62) ** 2) + 9 + 9 * lump
        top = (self.fy + 5 - tall).astype(int)
        d = yy - top[None, :]
        m = (d >= 0) & (yy < self.fy + 6 + 3 * lump[None, :])
        tex = noise(rng, W, self.H, 3.2, 1.8, 2)
        slope = np.gradient(tall)[None, :]
        v = 0.36 + (tex - 0.5) * 0.95 + 0.26 * np.exp(-np.maximum(d, 0) / 8) - slope * 0.13 * -self.d + (self.b - 0.5) * 0.16
        self.alb[m] = np.stack(GOLD)[np.clip((v * 6).astype(int), 0, 5)][m]
        spill = (rng.random((self.H, W)) < 0.10) & (yy > self.fy) & (yy < self.fy + 34)
        self.alb[spill] = GOLD[3]
        self.alb[np.roll(spill, 1, 0)] = GOLD[1]
        self.heap = top
        # things half buried in it
        for name, x in (("chest", c0 + self.d * rng.uniform(56, 70)), ("blade", c0 - self.d * rng.uniform(34, 44)), ("cup", c0 + self.d * rng.uniform(26, 44)),
                        ("crown", c0 + rng.uniform(-14, 14)), ("cup", c0 - self.d * rng.uniform(4, 24)), *(("gem", c0 + q) for q in rng.uniform(-80, 80, 7))):
            x = int(np.clip(x, 13, W - 14))
            self._treasure(name, x, max(int(top[x]) + 12, self.fy - 4) + int(rng.integers(0, 9)))
        for _ in range(60):
            x = int(rng.integers(4, W - 4))
            y = int(rng.integers(top[x], self.fy + 5))
            self.twinkles.append((x, y, np.array([255, 250, 214], np.float32), rng.uniform(0.35, 1.0), rng.uniform(0, 6.3)))
        self._light(c0, self.fy - 40, 150, "#ffb850", lambda t: 0.72 + 0.04 * math.sin(t * 0.9))
        # a shaft of daylight from a hole far above
        sx = c0 - self.d * 30
        self.beam = np.clip(1 - np.abs(xx - sx - (yy - 60) * 0.16 * self.d) / (9 + yy * 0.06), 0, 1) * np.clip((self.fy - yy) / 90, 0.25, 1) * (yy < self.fy)
        self.hide = rgb(str(rng.choice(["#8e2a26", "#2e6a48", "#4a4a78", "#3a3a44"])))
        self.lair = c0 + self.d * 6
        self.eye = self.dur - 6.2
        self.moving.append(self._dragon)
        self.events += [(None, "wind")]

    def _treasure(self, name, x, y):
        a = self.alb

        def box(x0, y0, x1, y1, c):
            a[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)] = c
        if name == "chest":
            wood = rgb("#6e4020")
            box(x - 11, y - 9, x + 11, y + 1, wood)
            box(x - 11, y - 9, x + 11, y - 7, GOLD[2])
            box(x - 11, y - 9, x - 9, y + 1, GOLD[2])
            box(x + 9, y - 9, x + 11, y + 1, GOLD[2])
            box(x - 1, y - 8, x + 2, y - 4, GOLD[4])
            for k in range(6):
                box(x - 11 + k // 2, y - 11 - k, x + 11 - k // 2, y - 10 - k, wood * (0.8 - 0.06 * k))
            box(x - 9, y - 10, x + 9, y - 9, GOLD[5])
        elif name == "crown":
            box(x - 5, y - 3, x + 6, y, GOLD[3])
            for q in (-5, -2, 0, 2, 5):
                box(x + q, y - 6 - (q == 0) * 2, x + q + 1, y - 3, GOLD[4])
            box(x, y - 2, x + 1, y - 1, rgb("#e03050"))
        elif name == "cup":
            box(x - 3, y - 8, x + 4, y - 4, GOLD[3])
            box(x - 3, y - 8, x - 1, y - 4, GOLD[5])
            box(x, y - 4, x + 1, y - 1, GOLD[2])
            box(x - 2, y - 1, x + 3, y, GOLD[3])
        elif name == "blade":  # standing in the coins, its guard swept down in a V
            for k in range(20):
                box(x + k // 7, y - 4 - k, x + k // 7 + 2, y - 3 - k, rgb("#dfe4ee"))
            for k in range(5):
                box(x + 2 - k, y - 24 + k // 2, x + 3 - k, y - 22 + k // 2, GOLD[3])
                box(x + 4 + k, y - 24 + k // 2, x + 5 + k, y - 22 + k // 2, GOLD[3])
            box(x + 3, y - 30, x + 5, y - 24, rgb("#5a3a24"))
        else:
            c = rgb(GEMS[str(self.rng.choice(list(GEMS)))])
            for k in range(4):
                box(x - 3 + k, y - 3 + k, x + 4 - k, y - 2 + k, c * (1.1 - 0.16 * k))
            box(x - 2, y - 4, x + 3, y - 3, np.minimum(c * 0.5 + 128, 255))
            self.emit[max(y - 4, 0):y, x - 2:x + 3] = c / 255 * 0.3

    def _dragon(self, f, t):
        """Asleep, breathing; near the end one eye opens and follows him out."""
        br = math.sin(t * 1.15)
        c, u = self.hide, 1.0
        belly = np.minimum(c * 0.55 + rgb("#d8b070") * 0.45, 255)
        look = _ease((t - self.eye) / 0.7) * (1 - _ease((t - self.eye - 4.4) / 0.8))
        d = -self.d  # it faces the way he came from
        X, Y = self.lair, float(self.heap[int(np.clip(self.lair, 0, W - 1))]) + 9

        def P(x, y):
            return (x * d, y)

        def draw(i):
            sp = c * 0.62
            tail = [P(-30, 9), P(-46, 5), P(-52, -3), P(-40, -9), P(-20, -10), P(0, -8), P(12, -9)]
            i.taper(tail, 10, 2.5, c * 0.72)
            i.poly([P(12, -5), P(20, -10), P(11, -13)], sp)
            i.limb(P(-26, 9), P(14, 9 + br * 0.4), 14 + br * 0.5, 12 + br * 0.9, c)
            for q in range(6):
                i.path([P(-14 + q * 5, -1), P(-13 + q * 5, 3.5 + br * 0.5)], 3.2, belly * (0.72 + 0.05 * q))
            for q in range(8):  # the ridge along its back
                x = -36 + q * 7
                y = 20 + 4.5 * math.sin((q + 1) / 9 * math.pi) + br * 0.9
                i.poly([P(x - 2.6, y - 3), P(x - 2.6, y + 4.6), P(x + 3.4, y - 3)], sp)
            wy = 15 + br * 1.3   # a folded wing
            i.poly([P(8, wy + 6), P(-10, wy + 15), P(-44, wy + 1), P(-34, wy - 7), P(-22, wy - 5), P(-8, wy - 9)], c * 0.56)
            for a in ((-44, wy + 1), (-34, wy - 7), (-22, wy - 5), (-8, wy - 9)):
                i.path([P(8, wy + 6), P(*a)], 1.2, c * 0.95)
            i.limb(P(8, wy + 6), P(-10, wy + 15), 2.2, 1.6, c * 1.05)
            i.limb(P(-22, 2), P(-30, -6), 9, 5, c * 0.94)
            i.limb(P(-30, -6), P(-20, -9), 4, 3, c * 0.9)
            up = 5 * look
            neck = [P(12, 13), P(22, 16 + br * 0.3), P(31, 11 + up * 0.4), P(36, 3 + up)]
            i.taper(neck, 13, 9, c)
            i.taper([(p[0], p[1] - 2.8) for p in neck], 5, 4, belly * 0.85)
            for p in neck[:3]:
                i.poly([(p[0] - 2.4 * d, p[1] + 4), (p[0] - 3.4 * d, p[1] + 9.5), (p[0] + 2 * d, p[1] + 4.5)], sp)
            hy = 0 + up
            i.disc(P(38, hy + 1), 6.4, c)
            i.poly([P(37, hy + 6.4), P(47, hy + 3.6), P(58, hy + 1.8), P(59, hy - 2), P(47, hy - 3), P(36, hy - 4)], c)
            i.poly([P(37, hy - 2), P(58, hy - 2.2), P(56, hy - 4.6), P(40, hy - 5.8)], belly * 0.86)
            i.path([P(42, hy - 2.2), P(58, hy - 2.0)], 0.9, c * 0.4)
            i.disc(P(56.4, hy + 0.9), 0.9, c * 0.3)
            for q in (0, 3.4):
                i.taper([P(35 - q, hy + 5), P(29 - q, hy + 11), P(20 - q, hy + 13)], 3, 1, rgb("#d8c8a8") * (1 - 0.06 * q))
            i.path([P(41, hy + 5), P(47, hy + 4.2)], 1.5, sp)
            if look > 0.15:
                i.disc(P(44, hy + 2.3), 0.7 + 1.7 * look, rgb("#ffd23c"))
                i.path([P(44, hy + 2.3 - 1.4 * look), P(44, hy + 2.3 + 1.4 * look)], 0.8, rgb("#1a0c04"))
            else:
                i.path([P(42, hy + 2.6), P(44, hy + 1.7), P(46, hy + 2.3)], 0.9, c * 0.35)
        ell(f, X, Y + 9, 62, 8, 0.35)
        loose(f, [(X, Y, u, draw)], unit=1.0, rim=rgb("#ffcf80"), pad=70)
        nx, ny = X + d * 60, Y - 1 - 5 * look
        for k in range(12):  # breath out of its nose
            q = (t * 0.366 + k * 0.045) % 2.0
            if br < 0.2 and q < 1:
                _px(f, nx + d * q * 15 + math.sin(q * 5 + k), ny - q * q * 10 - k % 3, np.array([0.86, 0.82, 0.78], np.float32), 0.34 * (1 - q))

    # ------------------------------------------------------------ mushrooms
    def _mushrooms(self):
        rng = self.rng
        cols = [rgb(c) for c in rng.permutation(["#30e0c8", "#b068f8", "#ff8a4c", "#58a8ff"])[:3]]
        spots = [(rng.uniform(20, W - 20), self.fy - rng.uniform(2, 26), rng.uniform(26, 58), 0.5) for _ in range(6)]
        spots += [(self.cx - 62, self.fy + 3, rng.uniform(96, 128), 0.06), (self.cx + 58, self.fy + 4, rng.uniform(74, 104), 0.0),
                  (self.cx + rng.uniform(-20, 20), self.fy + 1, rng.uniform(44, 66), 0.12)]
        spots += [(rng.choice([rng.uniform(2, 50), rng.uniform(W - 50, W - 2)]), self.fy + rng.uniform(6, 12), rng.uniform(12, 30), 0.0) for _ in range(9)]
        for k, (x, y, h, haze) in enumerate(spots):
            c = cols[k % 3]
            cap = self._mushroom(x, y, h, c, haze)
            if h > 24 and haze < 0.4:
                self._light(*cap, 40 + h * 0.62, c / 255, self._woken(self.wake + 0.3 * (k % 5)))
        for _ in range(13):  # threads hanging from the roof, a drop of light at the end
            x, y0, ln = rng.uniform(6, W - 6), rng.uniform(20, 60), rng.uniform(26, 96)
            c = cols[int(rng.integers(0, 3))]
            for q in range(int(ln)):
                self.alb[int(y0 + q), int(x + math.sin(q * 0.09) * 2) % W] = self.tones[3]
            self.twinkles.append((int(x + math.sin(ln * 0.09) * 2) % W, int(y0 + ln), np.minimum(c * 0.6 + 100, 255), 0.35, rng.uniform(0, 6.3)))
        spores = [(rng.uniform(0, W), rng.uniform(0, self.H), rng.uniform(4, 11), rng.uniform(0, 6.3), cols[int(rng.integers(0, 3))] / 255 * 0.7 + 0.3) for _ in range(74)]

        def drift(f, t):
            for x, y, sp, ph, c in spores:
                yy = self.fy + 26 - (y + t * sp) % (self.fy - 20)
                a = 0.25 + 0.75 * max(0.0, math.sin(t * 1.2 + ph))
                _px(f, (x + math.sin(t * 0.7 + ph) * 9) % W, yy, c, a)
        self.front.append(drift)
        self.events += [(None, "hum"), (self.wake + 0.4, "chime"), (self.wake + 1.6, "chime")]

    def _mushroom(self, x, y, h, col, haze):
        rng = self.rng
        bend, w = rng.uniform(-0.14, 0.14) * h, max(h * 0.32, 5)
        stem, cx, cy = rgb("#cfc6b4") * 0.8, x + bend, y - h
        mix = lambda c: np.clip(c * (1 - haze) + self.mist * haze, 0, 255)  # noqa: E731
        for k in range(int(h)):
            u = k / h
            half = max(h * 0.05 * (1.35 - 0.6 * u), 0.7)
            px = x + bend * u * u
            for q in range(int(-half), int(half) + 1):
                xx, yy = int(px + q), int(y - k)
                if 0 <= xx < W and 0 <= yy < self.H:
                    s = q / max(half, 1) * (1 if x < self.cx else -1)
                    self.alb[yy, xx] = mix(stem * (0.62 + 0.3 * (s > -0.2) + 0.16 * (s > 0.45)))
        top = w * 0.74
        for yy in range(int(cy - top) - 1, int(cy + w * 0.2) + 2):
            for xx in range(int(cx - w) - 1, int(cx + w) + 2):
                if not (0 <= xx < W and 0 <= yy < self.H):
                    continue
                a, b = (xx - cx) / w, (yy - cy)
                if b <= 0 and a * a + (b / top) ** 2 <= 1:      # the cap
                    s = 0.62 - 0.44 * b / top + 0.2 * a * (1 if x < self.cx else -1) + (self.b[yy, xx] - 0.5) * 0.18
                    c = col * (0.5 + 0.5 * min(max(s, 0), 1.15))
                    if math.sin(a * 9 + h) * math.sin(b / top * 7 + h * 2) > 0.72:
                        c = np.minimum(col * 0.4 + 150, 255)
                    self.alb[yy, xx] = mix(c)
                    self.emit[yy, xx] = c / 255 * 0.36 * (1 - haze)
                elif b > 0 and a * a + (b / (w * 0.2)) ** 2 <= 1:  # the gills under it, the brightest part
                    c = np.minimum(col * (0.7 if int(xx - cx) % 3 else 0.42) + 60, 255)
                    self.alb[yy, xx] = mix(c)
                    self.emit[yy, xx] = c / 255 * 0.55 * (1 - haze)
        return cx, cy

    # ------------------------------------------------------------ the gate
    def _gate(self):
        rng, xx, yy = self.rng, self.xx, self.yy
        gx, half, high = int(self.cx), 31, 112
        base = self.fy + 2
        spring = base - high + half
        stone = [rgb(c) for c in ("#3a3e46", "#545a62", "#727880", "#949a9e")]

        def arch(r):
            return ((np.abs(xx - gx) < r) & (yy >= spring) | (np.hypot(xx - gx, yy - spring) < r) & (yy < spring)) & (yy < base)
        inside, frame = arch(half), arch(half + 13) & ~arch(half)
        n = noise(rng, W, self.H, 8, 8, 3)
        ang = np.arctan2(yy - spring, xx - gx)
        joint = np.where(yy < spring, np.abs((ang * 6 / math.pi * 1.5) % 1 - 0.5) > 0.44, (yy - spring) % 15 < 1)
        s = np.sign(gx - xx) * -1
        v = 1.7 + (n - 0.5) * 1.9 + s * 0.2 + (self.b - 0.5) * 0.6
        self.alb[frame] = (np.stack(stone)[np.clip(v.astype(int), 0, 3)] * np.where(joint, 0.55, 1)[..., None])[frame]
        rim = frame & ~arch(half + 11.5)
        self.alb[rim] = stone[3]
        self.leaf = np.stack(stone)[np.clip((1.2 + (n - 0.5) * 1.6 + (self.b - 0.5) * 0.5).astype(int), 0, 3)] * 0.8
        band = (np.abs((yy - spring) % 27 - 13) < 1.6) | (np.abs(np.abs(xx - gx) - half * 0.52) < 0.9)
        self.leaf[band] = rgb("#8a6c38")
        self.leaf[np.abs(xx - gx) < 0.8] = 14
        self.deep = (0.66 + 0.5 * np.exp(-((xx - gx) / 20) ** 2 - ((yy - base + 30) / 60) ** 2))[..., None]
        fan = np.abs(xx - gx) / (half * 0.8 + np.maximum(yy - base, 0) * 1.1)
        self.spill = np.clip(1.25 - fan, 0, 1) * np.clip(1 - (yy - base) / 90, 0, 1) * (yy >= base)
        blue = np.array([0.42, 0.82, 1.0], np.float32)
        glyphs = ["101010111010101", "111100110100111", "010111010101101", "110101110101011", "011110010010110", "100110111011001", "111010010010111"]
        spots = [(gx - half - 6, base - 18 - k * 21) for k in range(3)] + [(gx + math.cos(a) * (half + 6.5), spring + math.sin(a) * (half + 6.5)) for a in np.linspace(-math.pi * 0.9, -math.pi * 0.1, 5)] + \
                [(gx + half + 6, base - 18 - (2 - k) * 21) for k in range(3)]
        start = 4.6 if self.wake > 0 else -20.0
        self.t_open = start + len(spots) * 0.42 + 0.8
        runes = [(x, y, glyphs[int(rng.integers(0, len(glyphs)))], start + 0.42 * k) for k, (x, y) in enumerate(spots)]
        for x, y, _, t0 in runes:
            self._light(x, y, 32, blue, lambda t, t0=t0: 1.1 * _ease((t - t0) / 0.35))
        self._light(gx, base - 46, 190, np.array([1.0, 0.92, 0.7], np.float32), lambda t: 1.35 * _ease((t - self.t_open) / 4.0) if self.wake > 0 else 0.0)

        def draw(f, t):
            k = _ease((t - self.t_open) / 4.0) * 0.86 if self.wake > 0 else 0.0
            gap = half * k
            glow = np.array([1.0, 0.95, 0.78], np.float32) * (0.95 + 0.05 * math.sin(t * 3))
            open_ = inside & (np.abs(xx - gx) < gap)
            for side in (-1, 1):  # the leaves slide into the rock
                m = inside & ~open_ & ((xx - gx) * side >= 0)
                src = np.clip(xx - side * gap, 0, W - 1).astype(int)
                f[m] = (self.leaf[yy.astype(int), src] / 255 * (self.amb + 0.25))[m] + f[m] * 0.12
            f[open_] = (glow * self.deep)[open_]
            f += (self.spill * k)[..., None] * glow * (0.34 + 0.02 * math.sin(t * 2.1))
            edge = inside & ~open_ & (np.abs(np.abs(xx - gx) - gap) < 1.6) & (gap > 0.5)
            f[edge] = f[edge] * 0.4 + glow * 0.6
            for x, y, g, t0 in runes:
                a = _ease((t - t0) / 0.35)
                c = np.array([0.22, 0.25, 0.3], np.float32) * (1 - a) + (blue * 0.8 + 0.25) * a
                for q, bit in enumerate(g):
                    if bit == "1":
                        _px(f, x - 1 + q % 3, y - 2 + q // 3, c)
        self.moving.append(draw)
        st = dict(steel="#6c7076", cloth="#585c62", emblem="#7c8086")  # stone watchmen
        self.watch = [Knight(self.fy + 4, d, st, 1.5, cape=False, tint=(1, 1, 1), x=gx - d * 66, stance=4.0, crouch=0.0, lean=0.0, puff=0.0,
                             hand=(9.0, -14.0), off=(9.5, -13.0), two=1.0, sang=-math.pi / 2, eye=0.0).bake(0.1) for d in (1, -1)]
        for k in self.watch:
            k.c["blade"] = rgb("#8a8e94")
            k.c["gold"] = k.c["grip"] = rgb("#5c6066")

        def statues(f, t):
            lit = 0.62 + (0.35 * _ease((t - self.t_open) / 4.0) if self.wake > 0 else 0)
            for k in self.watch:
                k.draw(f, 0.0, unit=1.0, lit=lit)
        self.moving.append(statues)
        if self.wake > 0:
            self.events += [(r[3], "chime") for r in runes[::3]] + [(self.t_open, "scrape"), (self.t_open + 0.6, "thud"), (self.t_open + 3.6, "thud"), (None, "hum")]

    # ------------------------------------------------------------ fire
    def _fire(self):
        rng, xx, yy = self.rng, self.xx, self.yy
        lava = np.stack([rgb(c) for c in ("#6a1408", "#b02c0c", "#e85c14", "#fc9c2c", "#ffd86a", "#fff6c8")]) / 255
        top = self.ky + 12
        n = noise(rng, W * 2, self.H, 26, 7, 4)
        cr = noise(rng, W, self.H, 11, 11, 4)
        cracks = (np.abs(cr - 0.5) < 0.018) & (yy > self.floor[None, :] + 3) & (yy < top)
        self.emit[cracks] = lava[3]
        falls = [(rng.uniform(18, 54), rng.uniform(6, 10)), (W - rng.uniform(18, 58), rng.uniform(5, 9))]
        tex = noise(rng, 32, 256, 3, 26, 3)
        self._light(W / 2, self.H + 6, 190, "#ff6a1c", lambda t: 0.95 + 0.08 * math.sin(t * 1.3))
        for x, w in falls:
            self._light(x, self.fy - 60, 92, "#ff7a28", lambda t, x=x: 0.7 + 0.06 * math.sin(t * 2 + x))
        edge = top + (noise(rng, W, 4, 20, 4, 3)[1] * 7).astype(int)
        river = yy >= edge[None, :]
        pops = [(rng.uniform(6, W - 6), rng.uniform(top + 12, self.H - 4), rng.uniform(0, 6)) for _ in range(9)]

        def draw(f, t):
            for x, w in falls:
                y0 = 70 + int(x) % 30
                for y in range(y0, self.fy + 2):
                    ww = int(w * (0.8 + 0.4 * (y - y0) / (self.fy - y0)))
                    x0 = int(x - ww / 2 + math.sin(y * 0.07) * 2)
                    q = np.clip((tex[int(y - t * 26) % 256, :ww] * 4.6 + 1.2).astype(int), 0, 5)
                    f[y, x0:x0 + ww] = lava[q]

        def flow(f, t):
            off = int(t * 5) % W
            v = n[:, off:off + W] * 4.2 + 0.6 + 0.5 * math.sin(t * 1.1) + (self.b - 0.5) * 0.9
            v = np.where(yy < edge[None, :] + 2, 4.4, v)
            f[river] = lava[np.clip(v.astype(int), 0, 5)][river]
            for x, y, ph in pops:
                u = (t * 0.6 + ph) % 2.0
                if u < 0.8:
                    for a in np.linspace(0, math.pi, 9):
                        _px(f, x + math.cos(a) * 5 * u, y - math.sin(a) * 5 * u, lava[5])
        far = np.exp(-((yy - self.fy + 7) / 5) ** 2) * (yy < self.floor[None, :]) * (0.5 + 0.5 * noise(rng, W, self.H, 18, 5, 3))
        self.emit += (far * (np.abs(xx - self.cx) < 74))[..., None] * lava[3]
        for _ in range(5):  # black spires standing in it
            x0, h = self.cx + rng.uniform(-64, 64), rng.uniform(26, 74)
            m = (np.abs(xx - x0) < 2 + (yy - self.fy + h) * 0.13 + (cr - 0.5) * 5) & (yy > self.fy - h) & (yy < self.floor[None, :] + 2)
            self.alb[m] = (self.tones[self._shade(cr, -0.05)] * 0.55)[m]
            self.emit[m] = 0
        for x, w in falls:
            y0 = 70 + int(x) % 30
            m = np.hypot((xx - x) / (w * 1.9), (yy - y0 + 1) / 7.5) + (cr - 0.5) * 0.7 < 1
            self.alb[m] = self.tones[self._shade(cr, 0.16)][m]
        self.moving.append(draw)
        self.front.append(flow)
        self.events += [(None, "crackle")]

    # ------------------------------------------------------------ the visitor
    def _visitor(self):
        """He comes in behind his torch, stops where the cave shows itself, looks, and goes on."""
        rng, d, dur = self.rng, self.d, self.dur
        far = W / 2 - d * (W / 2 + 26)
        stop = {"gems": self.cx - d * 40, "hoard": self.cx - d * 56, "gate": self.cx - d * 46}.get(self.kind, self.cx - d * 24)
        carry = dict(hand=(15.0, 1.0), sang=1.3, head=0.0, lean=0.05, off=(-1.0, -22.0))
        k = self.k = Knight(self.ky, d, int(rng.integers(0, len(LOOKS))), 1.12, seed=2.0, sword=False, wind=-0.2 * d, x=far, stance=5.0,
                            tint=(0.92, 0.84, 0.82), rim="#ffc070", light=(0.6 * d, -0.6), **carry)
        k.to(0.2, 4.3, "l", x=stop)
        k.to(3.6, 4.6, "s", hand=(12.0, 11.0), head=-0.30, lean=-0.04)          # lifts the torch and looks up
        k.to(6.4, 7.4, "s", head=-0.16, hand=(14.0, 6.0))
        out = dur - 5.0
        gone = W / 2 + d * (W / 2 + 34)
        if self.kind == "gems":  # kneels and holds a hand to the light
            k.to(7.6, 8.8, "s", crouch=16.0, stance=9.0, lean=0.12, head=0.05, off=(19.0, -2.0), hand=(6.0, 4.0))
            k.to(11.2, 12.2, "s", crouch=2.0, stance=5.0, **carry)
            self.events.append((8.2, "cloth"))
        elif self.kind == "hoard":  # reaches for the gold, and lets it lie
            k.to(7.6, 8.6, "s", lean=0.36, crouch=9.0, head=0.24, off=(20.0, -20.0))
            k.to(9.6, 10.5, "s", **{**carry, "off": (3.0, -14.0), "head": 0.22}, crouch=2.0)
            k.to(self.eye + 0.7, self.eye + 1.0, "o", head=-0.10, lean=-0.10, crouch=5.0)  # it is awake
            self.events += [(self.eye + 0.8, "gasp"), (self.eye - 1.5, "heart", 5.0), (9.8, "sigh")]
            out = dur - 3.9
        elif self.kind == "gate":  # the light reaches him
            k.to(self.t_open + 0.6, self.t_open + 1.8, "s", hand=(8.0, -12.0), off=(15.0, 6.0), lean=-0.08, head=0.10)
            k.to(self.t_open + 3.6, self.t_open + 4.8, "s", off=(1.0, -22.0), head=-0.14, lean=0.0)
            out = dur + 5
            k.to(dur - 3.2, dur, "l", x=self.cx - d * 6)
        k.to(out, out + 0.4, "s", **carry)
        k.to(out, out + abs(gone - stop) / 27, "l", x=gone)
        k.bake(dur)
        k.hold = self._torch
        self.events += [(tt, "step") for tt, _ in k.steps] + [(None, "crackle")]

    def _torch(self, ink, j, t):
        x, y = j["hN"]
        a = 1.42 + j["up"][0] * 0.5
        ca, sa = math.cos(a), math.sin(a)
        ink.path([(x - ca * 5, y - sa * 5), (x + ca * 13, y + sa * 13)], 2.0, rgb("#5a3c26"))
        fx, fy = x + ca * 14, y + sa * 14
        for r, h, c in ((3.8, 9.5, "#e8501c"), (2.8, 6.6, "#fca030"), (1.5, 3.4, "#fff0b0")):
            s = math.sin(t * 13) * 0.8 + math.sin(t * 7.3) * 0.9
            ink.poly([(fx - r, fy), (fx - r * 0.7, fy + h * 0.45), (fx + s, fy + h * (1 + 0.14 * math.sin(t * 17))), (fx + r * 0.7, fy + h * 0.4), (fx + r, fy), (fx, fy - r * 0.8)], rgb(c))

    def render(self, t: float = 0.0) -> np.ndarray:
        light = np.broadcast_to(self.amb, self.alb.shape).copy()
        for s, m, fn in self.lights:
            light[s] += m * fn(t)
        if self.k is not None:
            j, _ = self.k.joints(t)
            x, y = self.k.screen(t, (j["hN"][0], j["hN"][1] + 15))
            fl = 1.0 + 0.06 * math.sin(t * 11) + 0.05 * math.sin(t * 17.3)
            light += (np.clip(1 - np.hypot(self.xx - x, self.yy - y) / 92, 0, 1) ** 1.7 * fl)[..., None] * np.array([1.25, 0.78, 0.38], np.float32)
        wake = 0.5 + 0.5 * _ease((t - self.wake) / 3.0) + 0.05 * math.sin(t * 1.4)
        f = self.alb / 255 * light + self.emit * wake * 1.5
        if self.kind == "hoard":
            f += self.beam[..., None] * np.array([0.30, 0.25, 0.15], np.float32) * (0.9 + 0.1 * math.sin(t * 0.7))
        for fn in self.moving:
            fn(f, t)
        for x, y, c, sp, ph in self.twinkles:
            v = max(0.0, math.sin(t * sp * 2 + ph)) ** 6 * wake
            if v > 0.05:
                _px(f, x, y, c / 255, v)
                if v > 0.6:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        _px(f, x + dx, y + dy, c / 255, (v - 0.6) * 1.5)
        if self.k is not None:
            big = fine(f)                # he is drawn finer than the cave
            self.k.draw(big, t, unit=1.0, cam=(FINE, 0.0, 0.0))
            self.k.draw(f, t, unit=1.0)
            behind = f.copy()
        if self.pool:  # still water in front, holding it all upside down
            y0, deep = self.pool
            for y in range(y0, self.H):
                u = (y - y0) / (self.H - y0)
                k = math.sin(y * 0.9 + t * 1.9) * (0.4 + 1.8 * u) + math.sin(y * 0.31 - t * 1.1) * (0.3 + 1.2 * u)
                src = max(y0 - 1 - int((y - y0) * 2.1), 0)
                f[y] = np.roll(f[src], int(round(k)), 0) * (0.62 - 0.2 * u) + deep / 255 * (0.5 + 0.3 * u)
            f[y0] = f[y0] * 0.5 + 0.3
        for fn in self.front:
            fn(f, t)
        if self.k is not None:           # what lies in front of him keeps its place
            f = np.where(fine(np.abs(f - behind).max(-1, keepdims=True) > 1e-4), fine(f), big)
        return np.clip(f * 255, 0, 255).astype(np.uint8)
