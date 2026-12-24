"""Him alone, with nothing left but what he keeps faith with (same interface as art.Scene: render(t) -> uint8 frame).

  Flower      hurt, among spent arrows, he picks one small flower and holds it up to the moon.
  FarLight    from his fire he waves a burning brand at one window in a far castle, and the window answers.
  Valley      on a balcony at night the village goes to sleep, light by light, all but one.
  Butterfly   given up for dead in a ruined tower, until a golden butterfly lands on his hand.
  Oak         he falls under a great oak, and the seasons go over him until the tree is green again.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from .knight import Track, ell, loose, sword
from .knight_scenes import _grass
from .knight_tales import FURS, Campfire, _Cat
from .pixels import W, bayer, noise, rgb
from .princess import _Story
from .realms import _ease, _px
from .stagecraft import blocks, dots, grid
from .visions import WARM, Blooms, Night, _Vision, arch, flags, masonry, night

WOOD = rgb("#7a5a3c")


def _side(seed):
    return int(np.random.default_rng(seed + 9).choice([-1, 1]))


def arrow(k, q, a, cloth, L=17.0, tone=1.0):
    """An arrow standing in something: q is where it went in, a the way its tail points."""
    c, s = math.cos(a), math.sin(a)
    P = lambda u, v=0.0: (q[0] + c * u - s * v, q[1] + s * u + c * v)  # noqa: E731
    k.path([P(0), P(L)], 1.0, WOOD * tone)
    for m in (-1, 1):
        k.poly([P(L - 6), P(L - 4.4, 2.0 * m), P(L + 0.6, 2.0 * m), P(L - 0.8)], cloth * tone * (1 if m > 0 else 0.76))


def stone(rng, H, x, base, d, cols):
    """A standing rock with flat faces, its near edge at x, the rest of it toward d."""
    c = [rgb(q) for q in cols]
    edge = [(0, 0), (-1, 22), (2, 44), (7, 63), (16, 78), (27, 82), (38, 70), (45, 47), (52, 24), (58, 0)]
    pts = [(a + rng.uniform(-1.5, 1.5) * (b > 0), b * rng.uniform(0.96, 1.04)) for a, b in edge]
    mid = [(14, 0), (16, 24), (17, 46), (24, 62)]                # where the lit face turns into the dark one
    faces = [([*pts[:4], mid[3], mid[2]], 3), ([pts[3], pts[4], pts[5], mid[3]], 4), ([pts[0], pts[1], pts[2], mid[2], mid[1], mid[0]], 2),
             ([mid[3], pts[5], pts[6], (32, 50), mid[2]], 2), ([mid[2], (32, 50), (34, 22), mid[1]], 1), ([mid[1], (34, 22), (36, 0), mid[0]], 1),
             ([(32, 50), pts[6], pts[7], pts[8], (34, 22)], 1), ([(34, 22), pts[8], pts[9], (36, 0)], 0)]
    im = Image.new("L", (W, H), 0)
    g = ImageDraw.Draw(im)
    for f, tone in faces:
        g.polygon([(x + d * a, base - b) for a, b in f], fill=40 + tone * 40)
    a = np.asarray(im).astype(np.float32)
    on = a > 0
    v = (a - 40) / 40 + (noise(rng, W, H, 5, 4, 3) - 0.5) * 1.1 + (bayer(H, W) - 0.5) * 0.35
    crack = np.abs(noise(rng, W, H, 16, 26, 2) - 0.5) < 0.014
    img = np.stack(c)[np.clip(np.round(v), 0, 4).astype(int)] * np.where(crack, 0.62, 1.0)[..., None]
    return img, on


def posy(k, h, a, petal, eye, stem, L=9.0, r=1.0):
    """A small flower held at h, its head pointing along a."""
    c, s = math.cos(a), math.sin(a)
    P = lambda u, v=0.0: (h[0] + c * u - s * v, h[1] + s * u + c * v)  # noqa: E731
    k.path([P(-3.5, 0.4), P(L * 0.5, 0.5), P(L)], 0.8, stem)
    k.poly([P(L * 0.3, 0.3), P(L * 0.62, 2.2), P(L * 0.56, 0.3)], np.minimum(stem * 1.25, 255))
    for q in range(5):
        w = a + q * math.tau / 5 + 0.3
        k.disc((P(L + 0.4)[0] + math.cos(w) * 1.45 * r, P(L + 0.4)[1] + math.sin(w) * 1.45 * r), 1.15 * r, petal * (0.86 if q % 2 else 1.0))
    k.disc(P(L + 0.4), 0.85 * r, eye)


# =========================================================================== flower
class Flower(_Vision):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d = _side(seed)
        self.moon = (W / 2 + d * 58, 208, 19)
        _, T = self._begin(seed, height, season, dur, d=d, moon=self.moon)
        self.beacon = (-999, -999)      # nothing calls him tonight
        fy, rng = self.fy, self.rng
        x = self.x = W / 2 - d * 30
        self.rock, self.rock_on = stone(rng, height, x - d * 9, fy + 3, -d, ["#1c2540", "#2c3a5c", "#43557c", "#5f749c", "#8499bc"])
        k = self.k = self._knight(x, d, sword=False, crouch=31.5, hipx=-3.0, lean=-0.26, fw=1.0, fN=(17.0, 0.0), fF=(27.0, 0.0), head=0.10,
                                  hand=(8.0, -20.0), off=(6.0, -7.0), puff=2.4)
        k.rim, k.light = rgb("#cfe0ff"), (0.8 * d, -0.6)
        k.wounds += [(-60.0, (4.6, 11.0), 0.62)]
        k.to(T(1.5), T(2.5), "s", head=0.42, lean=-0.14)                                    # something small beside his hand
        self.t_pick = T(4.0)
        k.to(T(2.6), self.t_pick - 0.3, "s", hand=(18.0, -17.5), lean=0.02, head=0.50)
        k.to(self.t_pick, self.t_pick + 0.25, "o", hand=(17.0, -14.5))
        k.to(T(4.7), T(6.0), "s", hand=(13.5, -3.0), lean=-0.16, head=0.24, puff=1.5)         # up to his visor
        self.t_up = T(9.2)
        k.to(T(7.7), self.t_up, "s", hand=(20.5, 11.0), head=-0.34, lean=-0.10)              # and up to the moon
        self.t_heart = T(13.2)
        k.to(T(12.0), self.t_heart, "s", hand=(9.0, -8.5), head=0.30, lean=-0.18, puff=1.1)   # then he keeps it
        k.to(T(14.6), T(15.4), "s", eye=0.0)
        k.to(T(15.2), T(16.6), "s", head=0.66, off=(8.0, -17.0), puff=0.7)
        k.bake(dur)
        k.hold = self._held
        self.cloth = [rgb(c) for c in ("#a8483a", "#d8d0c0")]
        self.shafts = [(x + d * 47, fy + 5, math.pi / 2 - d * 0.42, 1.0), (x + d * 62, fy + 12, math.pi / 2 - d * 0.25, 1.1), (x + d * 84, fy + 3, math.pi / 2 - d * 0.55, 0.95),
                       (x - d * 14, fy - 62, math.pi / 2 - d * 1.15, 1.0), (x - d * 56, fy + 10, math.pi / 2 - d * 0.35, 1.05)]
        gold = ("#ffd84a", "#fff2b0")
        self.near = Blooms(rng, 74, 0, W, fy + 8, height - 8, *gold, self.gcol * 0.95)
        self.far = Blooms(rng, 26, 0, W, fy - 8, fy + 2, "#e8bc3c", "#fff2b0", self.gcol * 0.8, h=(3, 6))
        self.pollen = [(rng.uniform(0, W), rng.uniform(fy, height - 10), rng.uniform(5, 12), rng.uniform(0, 6.3), rng.uniform(0, 3)) for _ in range(70)]
        self.cam.to(T(1.8), T(4.2), 1.36, x + d * 12, fy - 30)
        self.cam.to(T(7.4), T(9.8), 1.0)
        self.cam.to(T(12.2), T(14.6), 1.24, x + d * 8, fy - 32)
        self.blood.pools.append((-9.0, x - d * 3, fy + 3, 11))
        self.events += [(0.2, "breath", T(4.4)), (T(1.2), "pain"), (self.t_pick, "cloth"), (T(6.3), "sigh"), (T(5), "breathslow", T(9)), (self.t_up, "chime"), (T(9.6), "peace", "night"),
                        (T(12.8), "plate"), (T(13.2), "heart", T(2.6)), (T(15.4), "sigh"), (T(15.6), "hush"), self.nature]
        self.focus = (int(x), fy - 30)

    def _held(self, ink, j, t):
        T = lambda a, b: (j["hip"][0] + j["fw"][0] * a + j["up"][0] * b, j["hip"][1] + j["fw"][1] * a + j["up"][1] * b)  # noqa: E731
        arrow(ink, T(4.2, 11.4), 0.34, self.cloth[0], 12)
        if t >= self.t_pick:
            u = _ease((t - self.t_pick) / 1.4)
            posy(ink, j["hN"], 0.5 + 0.75 * u + 0.05 * math.sin(t * 1.8), rgb("#ffcc30"), rgb("#fff0a8"), rgb("#5a8a4a"))

    def _bloom(self, i, t):
        """The flower's head again, over the darkness: the one bright thing there is."""
        for q in range(5):
            a = q * math.tau / 5 + 0.3 + 0.05 * math.sin(t * 1.8)
            i.disc((math.cos(a) * 1.6, math.sin(a) * 1.6), 1.25, rgb("#ffa818" if q % 2 else "#ffc030"))
        i.disc((0, 0), 0.95, rgb("#fff4c0"))

    def _tip(self, t):
        h = self.k.joints(t)[0]["hN"]
        a = 0.5 + 0.75 * _ease((t - self.t_pick) / 1.4) + 0.05 * math.sin(t * 1.8)
        return self.k.screen(t, (h[0] + math.cos(a) * 9.4, h[1] + math.sin(a) * 9.4))

    def _wave(self, t, x):
        """The brightness that goes out over the flowers from where he sits."""
        return _ease((t - self.t_up - 0.3 - abs(x - self.x) / 58) / 1.5)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k = self.k
        f = self.bg.render(t).astype(np.float32)
        f[self.rock_on] = self.rock[self.rock_on]
        ell(f, self.x - self.d * 22, self.fy + 3, 40, 4, 0.35)
        f = self.cam.view(f, cam)
        self.far.draw(f, t, cam)
        self.blood.draw(f, t, cam)
        loose(f, [(x * z + ox, y * z + oy, k.K * z * s, lambda i, a=a, q=q: arrow(i, (0, 0), a, self.cloth[q % 2], 18)) for q, (x, y, a, s) in enumerate(self.shafts)], rim=k.rim)
        k.draw(f, t, cam=cam)
        self.near.draw(f, t, cam)
        _grass(f, 0, W, self.fy * z + oy + 8, self.gcol, np.random.default_rng(self.seed + 5), t, 110)
        up = _ease((t - self.t_pick) / 1.5)
        X, Y = self._tip(t)
        w = _ease((t - self.t_up - 0.3) / 3.5)
        mx, my, _ = self.moon
        self._shade(f, cam, (0.66 + 0.08 * w, 0.69 + 0.08 * w, 0.84 + 0.02 * w), [(mx, my + 20, 190, rgb("#b8ccff"), 0.62), (X, Y, 42 + 26 * w, rgb("#ffe08a"), 0.6 * up),
                                                                               (self.x, self.fy + 20, 60 + 90 * w, rgb("#ffd870"), 0.85 * w)])
        if up > 0:
            loose(f, [(X * z + ox, Y * z + oy, k.K * z, lambda i: self._bloom(i, t))], pad=6)
            self.bg._glow(f, X * z + ox, Y * z + oy, (9 + 5 * w) * z, rgb("#ffd860"), (0.20 + 0.14 * w) * up)
        for x, y, sp, ph, late in self.pollen:      # their light goes up with him
            u = t - self.t_up - 0.6 - late - abs(x - self.x) / 58
            if 0 < u < 7:
                _px(f, (x + math.sin(u * 1.1 + ph) * 7) * z + ox, (y - u * sp) * z + oy, rgb("#ffe890"), min(u, 1, (7 - u) / 2) * (0.6 + 0.35 * math.sin(t * 3 + ph)))
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== far light
class FarLight(Campfire, _Story):
    """The campfire again, below the castle where she lives."""
    K = 1.1

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        super().__init__(seed, height, mood, season, dur)
        yy, xx = grid(height)
        self.glow[self.crag_on & (yy < self.fy - 6)] *= 0.16             # the mountain is too far away for his fire

    def _stage(self, seed, height, mood, season, dur, sound="rest", bg=None):
        super()._stage(seed, height, "night", season, dur, "vista", night(seed, height, season=season))

    def _act(self, k, warm, dur):
        s = dur / 18.0
        T = lambda u: u * s  # noqa: E731
        d, fy = self.d, self.fy
        self._oath(-d)
        self._keep(W / 2 + d * 66, 232)
        self.sips, self.star = [], 1e9
        self.t_lit, self.t_take, self.t_drop = T(2.6), T(5.2), T(14.0)
        self.t_dark, self.flare = T(11.8), T(12.9)
        self.sway = Track(0.04)                 # the way the brand points
        k.to(0, 0.01, "l", hand=(16.0, -14.0), off=(15.0, -16.0), lean=0.24, head=0.30)
        k.to(T(3.0), T(3.8), "s", head=-0.30, lean=0.06)                                      # her window
        k.to(T(4.2), self.t_take - 0.1, "s", hand=(18.0, -17.5), lean=0.60, crouch=23.0, head=0.10)         # a branch out of the fire
        k.to(self.t_take + 0.1, T(6.6), "s", crouch=3.0, fN=(8.0, 0.0), fF=(-5.0, 0.0), lean=0.02, head=-0.22, hand=(15.0, -2.0), off=(3.0, -21.0))   # and up on his feet
        self.sway.to(self.t_take, T(6.4), 1.25, "s")
        k.to(T(6.6), T(7.3), "s", hand=(12.0, 17.0), lean=-0.05)
        t, n = T(7.3), 0
        while t < T(9.6):                       # slowly, side to side, as they agreed
            k.to(t, t + 0.75, "s", hand=(18.0, 13.0) if n % 2 == 0 else (6.0, 20.0))
            self.sway.to(t, t + 0.75, 0.85 if n % 2 == 0 else 1.85, "s")
            t, n = t + 0.75, n + 1
        k.to(t, t + 0.7, "s", hand=(12.0, 17.0))
        self.sway.to(t, t + 0.7, 1.35, "s")
        self.blink = [T(10.0), T(10.9)]         # the window answers: twice dark, twice lit
        k.to(T(10.2), T(11.0), "s", off=(5.0, -9.0))                                         # a hand to his heart
        k.to(self.t_dark + 0.5, T(13.4), "s", hand=(17.0, -4.0), head=0.10, off=(3.0, -21.0))
        self.sway.to(self.t_dark + 0.5, T(13.4), 0.5, "s")
        k.to(T(13.2), self.t_drop, "s", crouch=20.0, fN=(17.0, 0.0), fF=(12.0, 0.0), lean=0.56, hand=(18.0, -17.0), head=0.30)       # it goes back in the fire
        self.sway.to(T(13.4), self.t_drop, 0.0, "s")
        k.to(self.t_drop + 0.3, T(15.6), "s", hand=(16.0, -15.0), off=(14.0, -17.0), lean=0.28, head=0.52)
        self.cam.to(T(3.8), T(5.4), 1.16, W / 2 + d * 8, fy - 40)
        self.cam.to(T(6.0), T(7.6), 1.0)
        self.cam.to(T(14.4), T(16.8), 1.22, self.x + d * 10, fy - 34)
        self.events += [(T(0.5), "sigh"), (self.t_lit, "chime"), (self.t_take, "stick"), (T(5.9), "plate"), (T(7.4), "cloth"), (T(8.8), "cloth"), (self.blink[0] + 0.7, "chime"),
                        (T(10.4), "heart", T(2.2)), (self.t_dark + 0.6, "sigh"), (self.t_drop, "thud"), (T(3.4), "hoot"), (self.t_dark, "hush")]

    def _keep(self, cx, base):
        """A crag with a small castle on it, and the one window that matters."""
        H, rng, d = self.H, self.rng, self.d
        yy, xx = grid(H)
        u = np.abs(xx - cx)
        n, b = noise(rng, W, H, 8, 15, 4), bayer(H, W)
        side = (xx - cx) * -d                     # the moon's side is a little lighter
        rock = yy > base + np.maximum(u - 25, 0) * 1.25 + (n - 0.5) * 9
        rock &= yy < base + 74 - u * 0.35 + b * 10
        cut = np.roll(n, -d * 2, 1) - np.roll(n, d * 2, 1)          # faces turned to the light, faces turned away
        v = 0.42 + side / 190 + cut * 1.5 + (n - 0.5) * 0.5 + (b - 0.5) * 0.22 - (yy - base) / 210
        tones = np.stack([rgb(c) for c in ("#18203a", "#202b49", "#2a3759", "#36466c")])
        self.crag = np.zeros((H, W, 3), np.float32)
        self.crag[rock] = tones[np.clip((v * 4).astype(int), 0, 3)][rock]
        self.crag_on = rock.copy()
        wall, roof = [rgb(c) for c in ("#252f50", "#364268", "#4d5b86")], [rgb(c) for c in ("#1c1f3a", "#2c3054")]

        def tower(x, w, top, cone):
            m = (np.abs(xx - x) <= w) & (yy >= top) & (yy < base + 6)
            c = np.clip(((xx - x) * -d / w * 0.5 + 0.5 + (b - 0.5) * 0.3) * 3, 0, 2).astype(int)
            self.crag[m] = np.stack(wall)[c][m]
            if cone:
                r = (np.abs(xx - x) <= (w + 2) * (yy - top + cone) / cone) & (yy >= top - cone) & (yy < top)
                self.crag[r] = np.stack(roof)[((xx - x) * -d > 0).astype(int)][r]
                m |= r
            else:
                r = (np.abs(xx - x) <= w + 1) & (yy >= top - 4) & (yy < top) & ((xx - x + w) % 4 < 2)
                r |= (np.abs(xx - x) <= w + 1) & (yy >= top - 1) & (yy < top + 1)
                self.crag[r] = wall[2] if not cone else 0
                m |= r
            self.crag_on |= m
        cx = int(cx)
        tower(cx, 21, base - 9, 0)
        tower(cx + d * 14, 5, base - 19, 11)
        tower(cx - d * 19, 4, base - 16, 9)
        tower(cx - d * 3, 7, base - 27, 0)
        self.pane = (cx - d * 3, base - 21)
        for x, y in ((cx + d * 14, base - 13), (cx - d * 19, base - 10), (cx + 5, base - 3), (cx - 9, base - 3)):
            self.crag[y:y + 3, x] = rgb("#10142a")

    def _lit(self, t):
        a = _ease((t - self.t_lit) / 0.5) * (1 - _ease((t - self.t_dark) / 0.7))
        for q in self.blink:
            a *= 1 - _ease((t - q) / 0.15) * (1 - _ease((t - q - 0.42) / 0.15))
        return a

    def _back(self, f, t):
        self._burn(f, t)
        f[self.crag_on] = self.crag[self.crag_on]
        x, y = self.pane
        a = self._lit(t)
        f[y:y + 4, x - 1:x + 2] = rgb("#10142a") * (1 - a) + rgb("#ffe08a") * a
        if a > 0.02:
            self.bg._glow(f, x, y + 2, 17, WARM, 0.62 * a)

    def _way(self, j, t):
        a = float(self.sway.at(t)) + 0.03 * math.sin(t * 3)
        h = j["hN"]
        return h, (h[0] + math.cos(a) * 25, h[1] + math.sin(a) * 25), (h[0] - math.cos(a) * 6, h[1] - math.sin(a) * 6)

    def _mug(self, ink, j, t):      # a burning branch
        if self.t_take <= t < self.t_drop:
            _, tip, end = self._way(j, t)
            ink.taper([end, tip], 2.4, 1.9, rgb("#5a3c2a"))
            m = (tip[0] * 0.78 + end[0] * 0.22, tip[1] * 0.78 + end[1] * 0.22)
            ink.path([m, tip], 1.9, rgb("#2a1a16"))

    def _over(self, f, t, cam):
        z, ox, oy = cam
        if not self.t_take <= t < self.t_drop:
            t0 = self.t_take if t < self.t_take else self.t_drop - 0.01      # it lies with one end in the fire
            h, tip, end = self._way(self.k.joints(t0)[0], t0)
            a, b = self.k.screen(t0, end), self.k.screen(t0, tip)
            low = (self.fy - a[1])

            def rest(i):     # on a flat stone beside the fire
                i.poly([(-11, -low), (-10.5, -low * 0.62), (-7, -low * 0.32), (-2.5, -1.2), (4, -1.2), (8.5, -low * 0.4), (10.5, -low * 0.7), (11, -low)], rgb("#45434d"))
                i.poly([(-2.5, -1.2), (4, -1.2), (6.4, -low * 0.3), (1, -low * 0.42), (-6, -low * 0.32)], rgb("#6a6670"))
                i.path([(1, -low * 0.42), (2.4, -low * 0.95)], 0.7, rgb("#33313a"))
                i.taper([(0, 0), (b[0] - a[0], a[1] - b[1])], 2.5, 2.0, rgb("#5a3c2a"))
            loose(f, [(a[0] * z + ox, a[1] * z + oy, z, rest)])
            return
        _, tip, _ = self._way(self.k.joints(t)[0], t)
        x, y = self.k.screen(t, tip)
        x0, y0 = self.k.screen(t - 0.12, self._way(self.k.joints(t - 0.12)[0], t - 0.12)[1])
        drag = np.clip((x0 - x) * 0.7, -7, 7)
        X, Y = x * z + ox, y * z + oy
        self.bg._glow(f, X, Y - 4 * z, 30 * z, rgb("#ffa040"), 0.36 + 0.05 * math.sin(t * 13))
        for col, w, h in (("#e8501c", 4.6, 15), ("#fc9a30", 3.3, 11), ("#fff0b0", 1.8, 6.5)):
            c, hh = rgb(col), h * z * (0.86 + 0.14 * math.sin(t * 12 + w))
            for q in range(int(hh)):
                u = q / hh
                half = w * z * (0.55 + 0.9 * u) * (1 - u) ** 0.8
                sx = X + (drag * u * u * 1.4 + math.sin(t * 9 + u * 5) * 1.3 * u) * z
                for o in range(int(-half), int(half) + 1):
                    _px(f, sx + o, Y + 2 * z - q, c, 0.95)
        r = np.random.default_rng(self.seed + 8)
        for _ in range(26):                      # sparks off it
            life, ph, vx = r.uniform(0.5, 1.4), r.uniform(0, 1.4), r.uniform(-7, 7)
            u = (t + ph) % life
            _px(f, X + (drag * u + vx * u) * z, Y - (6 + 26 * u) * z, rgb("#ffb050"), 0.9 * (1 - u / life))


# =========================================================================== valley
class Valley(_Vision):
    level = 0.735

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d = _side(seed)
        _, T = self._begin(seed, height, season, dur, d=d, subject="village", moon=(W / 2 + d * 66, 205, 14))
        self._perch(W / 2 - d * 20)
        fy, rng, H = self.fy, self.rng, height
        self.cx = W / 2 - d * 76
        x = self.x = self.cx + d * 30
        self._stone()
        k = self.k = self._knight(x, d, sword=False, crouch=31.5, hipx=-2.0, lean=-0.34, fw=1.0, fN=(11.0, -20.0), fF=(17.0, 0.0), head=0.12,
                                  hand=(10.0, -18.0), off=(17.0, -9.0), puff=0.9)
        k.rim, k.light = rgb("#cfe0ff"), (0.8 * d, -0.6)
        k.to(T(1.6), T(3.0), "s", head=0.34)                                                 # the houses below
        k.to(T(5.2), T(6.0), "s", head=-0.10)                                                # an owl
        self.star = T(8.6)
        k.to(self.star + 0.1, self.star + 0.9, "s", head=-0.36, lean=-0.36)
        k.to(T(10.6), T(11.8), "s", head=0.22, lean=-0.30)
        self.t_hold = T(13.6)
        k.to(T(12.2), self.t_hold - 0.2, "s", hand=(22.0, -5.0), lean=-0.16, head=0.20)         # as if he could take it in his hand
        k.to(self.t_hold + 0.9, T(16.0), "s", hand=(9.0, -8.0), lean=-0.32, head=0.30)          # and keep it
        for q in np.arange(0.0, dur, 3.4):         # his foot swings a little
            k.to(q, q + 1.6, "s", fN=(12.6, -19.6))
            k.to(q + 1.7, q + 3.3, "s", fN=(10.0, -20.0))
        k.bake(dur)
        self.fur = [rgb(c) * 0.9 for c in FURS[int(rng.integers(0, len(FURS)))]]
        # the lit windows, house by house; the last is the one he looks at
        lit = np.abs(self.bg.fg[..., :3].astype(np.float32) - rgb("#ffcf6a")).sum(-1) < 60
        ys, xs = np.nonzero(lit & (self.bg.fg[..., 3] > 0))
        groups = []
        for y, q in zip(ys, xs):
            g = next((g for g in groups if min(abs(q - a) + abs(y - b) for a, b in g) < 7), None)
            groups.append([(q, y)]) if g is None else g.append((q, y))
        seen = [g for g in groups if np.mean([b for _, b in g]) < fy - 4 and (np.mean([a for a, _ in g]) - x) * d > 24] or groups
        self.last = min(seen, key=lambda g: abs(np.mean([a for a, _ in g]) - (x + d * 66))) if seen else [(x + d * 60, fy - 24)]
        rest = [g for g in groups if g is not self.last]
        rng.shuffle(rest)
        self.out = [(T(2.2) + (T(12.2) - T(2.2)) * (i + rng.uniform(0, 0.6)) / max(len(rest), 1), g) for i, g in enumerate(rest)]
        self.lx, self.ly = (float(np.mean([p[i] for p in self.last])) for i in (0, 1))
        self.cam.to(T(10.4), T(13.4), 1.2, W / 2 + d * 6, fy - 24)
        self.cam.to(T(15.2), T(17.4), 1.0)
        self.events += [(0.4, "breathslow", dur - 1), (T(5.0), "hoot"), (T(1.4), "sigh"), (self.star, "chime"), (T(14.2), "heart", T(2.6)), (T(10.0), "purr", T(5)), (T(16.4), "sigh"),
                        (None, "crickets"), (None, "wind"), (0.8, "cloth")]
        self.focus = (int(x), fy - 34)

    def _stone(self):
        """The balcony: a pillar, an arch overhead, a balustrade and a flagged floor."""
        H, rng, d, fy = self.H, self.rng, self.d, self.fy
        yy, xx = grid(H)
        cols = ["#121830", "#1c2644", "#2c3a5e", "#42527a", "#6274a0"]
        c = np.stack([rgb(q) for q in cols])
        b = bayer(H, W)
        light = np.clip(0.40 + (xx - W / 2) * d / 500, 0.1, 0.9)
        img = masonry(rng, H, cols, light, 17, 10)
        inside = arch(H, W / 2 + d * 22, 16, 88, H, 1.2)
        frame = arch(H, W / 2 + d * 22, 9, 95, H, 1.2) & ~inside
        on = ~inside & (yy < fy)
        img[frame] = np.minimum(img[frame] * 1.3 + 5, 255)
        u = (xx - self.cx) / 10                       # the pillar
        shaft = (np.abs(u) < 1) & (yy > 96)
        v = np.clip((0.42 + u * d * 0.45 + (b - 0.5) * 0.25) * 5, 0, 4).astype(int)
        img[shaft] = c[v][shaft]
        img[(np.abs(u) < 1.4) & (np.abs(yy - 99) < 5)] = c[3]
        img[(np.abs(u) < 1.2) & (np.abs(yy - 108) < 2)] = c[4]
        on |= shaft | ((np.abs(u) < 1.4) & (np.abs(yy - 99) < 5))
        self.wall_on, self.wall = on, img
        rail = (yy >= fy) & (yy < fy + 8) | (yy >= fy + 46) & (yy < fy + 53)
        q = (xx + 4) % 17 - 8.5                       # turned stone posts
        w = (yy - fy - 8) / 38
        half = 2.1 + 3.0 * np.abs(np.sin(np.pi * np.clip(w * 1.35 - 0.28, 0, 1))) ** 1.5 + (np.abs(w - 0.5) > 0.44) * 2.2
        post = (np.abs(q) < half) & (w >= 0) & (w < 1)
        rc = c[np.clip((0.5 + q * d / 16 + (b - 0.5) * 0.3 + 0.12) * 5, 0, 4).astype(int)]
        low = np.zeros((H, W, 3), np.float32)
        low[post] = rc[post]
        slab = masonry(rng, H, cols, np.full((H, W), 0.62), 48, 60)
        low[rail] = slab[rail]
        low[(yy >= fy) & (yy < fy + 2)] = rgb("#8a9cc8")
        low[(yy >= fy + 7) & (yy < fy + 8) | (yy >= fy + 52) & (yy < fy + 53)] = c[0]
        fl, onf = flags(rng, H, fy + 53, cols, np.clip(light + 0.05, 0, 1))
        low[onf] = fl[onf]
        self.low, self.low_on = low, rail | post | onf

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        e = t - self.star
        if 0 <= e < 1.0:
            for q in range(30):
                _px(f, W / 2 - d * (50 - 120 * e) - d * q * 1.4, 196 + 30 * e - q * 0.36, rgb("#fffcec"), (1 - q / 30) * min(1, (1.0 - e) * 4, e * 8))
        for t0, g in self.out:                          # one by one they go to bed
            a = _ease((t - t0) / 0.6)
            for x, y in g:
                f[y, x] = f[y, x] * (1 - a) + rgb("#161c34") * a
                if a < 0.9:
                    self.bg._glow(f, x, y, 4, WARM, 0.10 * (1 - a))
        a = 0.30 + 0.35 * _ease((t - 0.62 * self.t_hold) / 4)
        self.bg._glow(f, self.lx, self.ly, 9 + 7 * a, WARM, a)
        f *= np.array([0.86, 0.88, 0.96], np.float32)
        f[self.wall_on], f[self.low_on] = self.wall[self.wall_on], self.low[self.low_on]
        f = self.cam.view(f, cam)

        def cat(i):
            c = _Cat(i, 0, 0, self.fur, 1.0, -d)
            up = _ease((t - self.star - 0.4) / 0.5) * (1 - _ease((t - self.star - 3.0) / 0.8))
            c.curl(t, up, 1.0 if up > 0.3 else 0.0)
        loose(f, [((self.x + d * 47) * z + ox, (fy + 1) * z + oy, k.K * z, cat)], rim=k.rim, pad=20)
        k.draw(f, t, cam=cam, shadow=False)
        hx, hy = k.screen(t, k.joints(t)[0]["hN"])
        keep = _ease((t - self.t_hold) / 0.8)
        self._shade(f, cam, (0.78, 0.80, 0.90), [(W / 2 + d * 70, 220, 170, rgb("#b8ccff"), 0.45), (hx, hy, 44, WARM, 0.8 * keep)])
        if keep > 0:                                      # it comes to him, a little
            X, Y = (hx + d * 3.5) * z + ox, (hy - 1) * z + oy
            self.bg._glow(f, X, Y, 11 * z, WARM, 0.6 * keep)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== butterfly
def butterfly(i, flap, col, edge, s=1.0, tilt=0.0):
    """Seen a little from the side; flap 1 wings wide, 0 wings together."""
    c, q = math.cos(tilt), math.sin(tilt)
    P = lambda a, b: (s * (a * c - b * q), s * (a * q + b * c))  # noqa: E731
    for m, tone, off in ((0.8, 0.74, 1.6), (1.0, 1.0, 0.0)):           # the far wing, then the near one
        w = (0.30 + 0.70 * flap) * m
        for body, k in ((edge, 1.0), (col * tone, 0.80)):
            up = [(0.3, 0.4), (1.6, 5.2), (4.4, 8.6), (6.0, 8.4), (5.6, 5.4), (3.2, 2.0), (1.0, 0.3)]        # fore wing
            lo = [(0.3, 0.4), (-0.4, 4.6), (-2.6, 6.2), (-4.8, 4.8), (-4.6, 2.4), (-2.6, 0.7)]                # hind wing
            for pts, (cx, cy) in ((lo, (-2.2, 3.0)), (up, (3.2, 4.8))):
                i.poly([P(off + cx + (a - cx) * k, (cy + (b - cy) * k) * w) for a, b in pts], np.minimum(body * (1.0 if pts is up else 0.9), 255))
        i.disc(P(off + 4.4, 6.8 * w), 0.5 * s, np.minimum(col * tone * 1.3 + 60, 255))
    i.path([P(-2.8, -0.2), P(2.4, 0.6)], 1.1 * s, rgb("#3a2618"))
    i.path([P(2.2, 0.8), P(4.4, 2.6)], 0.4 * s, rgb("#3a2618"))


class Butterfly(_Vision):
    level = 0.83

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d = _side(seed)
        mood = mood if mood in ("golden", "dawn", "autumn", "sunset") else "golden"
        _, T = self._begin(seed, height, "summer" if season in ("winter", "monsoon") else season, dur, "rest", mood, d=d)
        self._perch(W / 2 + d * 46)
        fy, rng = self.fy, self.rng
        x = self.x = W / 2 - d * 52
        self._tower()
        self.gold, self.brown = rgb("#ffc23a"), rgb("#8a4a18")
        k = self.k = self._knight(x, d, sword=False, crouch=31.5, hipx=-3.0, lean=-0.46, fw=1.0, fN=(20.0, 0.0), fF=(28.0, 0.0), head=0.62,
                                  hand=(15.0, -16.5), off=(-1.0, -17.0), eye=0.0, puff=0.45)
        k.rim, k.light = rgb("#ffe6b0"), (0.75 * d, -0.66)
        k.wounds += [(-60.0, (3.0, 12.0), 0.5)]
        self.t_land, self.t_wake, self.t_off = T(4.4), T(6.0), T(10.0)
        k.to(self.t_land + 0.1, self.t_land + 0.35, "o", hand=(15.0, -17.0))
        k.to(self.t_wake, self.t_wake + 0.5, "s", eye=1.0, puff=1.0)
        k.to(self.t_wake + 0.3, T(7.4), "s", head=0.30)
        k.to(T(7.2), T(8.8), "s", hand=(15.5, -2.5), lean=-0.38, head=0.12)                    # it comes up with his hand
        k.to(self.t_off, self.t_off + 1.4, "s", hand=(20.0, 9.0), head=-0.36, lean=-0.26)       # after it
        self.t_grip = T(12.7)
        k.to(T(11.7), self.t_grip, "s", hand=(20.0, -14.5), lean=0.30, head=0.36, off=(9.0, -18.0), puff=1.8, sang=-0.02)
        k.sword_from, k.sword_until = self.t_grip, 1e9
        k.to(self.t_grip + 0.1, T(14.2), "s", crouch=19.5, hipx=0.0, lean=0.24, fN=(9.0, 0.0), fF=(-15.0, 1.5), hand=(14.0, -3.0), sang=-1.50, head=0.24)
        k.to(T(14.5), T(16.0), "s", crouch=3.0, lean=0.03, fN=(6.0, 0.0), fF=(-6.0, 0.0), hand=(8.0, -20.0), sang=-1.05, off=(2.0, -22.0), head=-0.26, puff=1.3)
        k.bake(dur)
        r = np.random.default_rng(seed + 21)
        self.way = [r.uniform(0, 6.3) for _ in range(4)]
        self.motes = [(rng.uniform(0, W), rng.uniform(0, fy), rng.uniform(0, 6.3), rng.uniform(1.5, 5)) for _ in range(170)]
        self.cam.to(T(2.2), T(4.8), 1.5, x + d * 18, fy - 24)
        self.cam.to(self.t_off - 0.2, T(12.0), 1.0)
        self.cam.to(T(16.0), T(17.8), 1.12, x + d * 24, fy - 40)
        self.events += [(T(1.0), "bird"), (T(3.0), "bird"), (self.t_wake, "gasp"), (self.t_wake + 0.6, "breathslow", T(4)), (T(7.4), "plate"), (self.t_land, "chime"), (self.t_off + 0.5, "sigh"),
                        (self.t_grip, "stick"), (T(13.3), "effort"), (T(14.1), "thud"), (T(15.0), "plate"), (T(8.0), "heart", T(2.0)), (T(16.2), "peace", "golden"), (0.0, "hush"), self.nature, (None, "wind")]
        self.events += [(tt, "step") for tt, _ in k.steps]
        self.focus = (int(x + d * 20), fy - 30)

    def _tower(self):
        """Half a tower: what is left of a wall, and the day coming in where the rest has fallen."""
        H, rng, d, fy = self.H, self.rng, self.d, self.fy
        yy, xx = grid(H)
        bx = float(self.beacon[0])
        self.gap = bx
        u = (xx - W / 2) * d                                    # grows toward the breach
        near = np.clip(1 - np.hypot((xx - (self.x + d * 10)) / 120, (yy - fy + 20) / 150), 0, 1)     # where the sun lands
        light = np.clip(0.16 + near * 0.75 - np.maximum(u, 0) / 420, 0, 1)
        cols = ["#1c2036", "#30304a", "#544a56", "#86705e", "#bc9c70", "#e8cc92"]
        bw, bh = 13, 8
        img = masonry(rng, H, cols, light, bw, bh)
        row = np.floor(yy / bh)
        half = 13 + np.maximum(fy - 44 - row * bh, 0) * 0.40                 # it widens toward the top, stone by stone
        jag = np.random.default_rng(self.seed + 4).uniform(-7, 7, (80, 2))
        r = np.clip(row.astype(int), 0, 79)
        left, right = bx - half + jag[r, 0], bx + half + jag[r, 1]
        self.open = (xx > left) & (xx < right) & (row * bh < fy - 40)
        rim = ~self.open & (np.roll(self.open, 2, 1) | np.roll(self.open, -2, 1) | np.roll(self.open, 1, 0))
        img[rim] = np.minimum(img[rim] * 1.25 + np.array([44, 34, 16]), 255)
        img[~self.open & np.roll(self.open, 1, 0)] = rgb("#f4dca4") * np.maximum(self.tint, 0.8)
        fl, on = flags(rng, H, fy - 8, cols, np.clip(0.18 + near * 0.8, 0, 1))
        img[on] = fl[on]
        for _ in range(15):                                              # fallen stones under the breach
            cx, w = bx + rng.normal(0, 26), rng.uniform(4, 11)
            h, base = w * rng.uniform(0.5, 0.8), fy + rng.uniform(-9, 9) - 1
            if abs(cx - self.x) < 40:
                continue
            m = (np.abs(xx - cx) < w * (0.72 + 0.28 * (base - yy < h * 0.7))) & (yy <= base) & (yy > base - h)
            img[m] = rgb("#5e5458") * 1.0
            img[m & (yy < base - h + 2)] = rgb("#c8ac7e")
            img[m & ((xx - cx) * d < -w * 0.4)] *= 1.2
            self.open &= ~m
        ivy = np.random.default_rng(self.seed + 6)
        for q in range(9):                                               # ivy down the broken edge
            s, y = ivy.choice([-1, 1]), ivy.uniform(40, fy - 70)
            i = int(np.clip(y // bh, 0, 79))
            x0 = bx + s * (13 + max(fy - 44 - i * bh, 0) * 0.40) + jag[i, 0 if s < 0 else 1]
            for v in range(int(ivy.uniform(14, 44))):
                X, Y = int(x0 + s * 2 + math.sin(v * 0.5 + q) * 2), int(y + v)
                if 0 <= X < W - 2 and Y < fy - 12:
                    g = rgb("#4c7a3c" if (v + q) % 3 else "#86ac4c") * np.maximum(self.tint, 0.7)
                    img[Y, X:X + 2] = g
                    self.open[Y, X:X + 2] = False
        self.wall = img
        a, b = np.array([bx, 30.0]), np.array([self.x + d * 8, fy - 8.0])     # the sunbeam
        n = (b - a) / np.hypot(*(b - a))
        along = (xx - a[0]) * n[0] + (yy - a[1]) * n[1]
        off = np.abs((xx - a[0]) * -n[1] + (yy - a[1]) * n[0]) / (24 + along * 0.05)
        self.beam = np.clip(1.2 - off, 0, 1) * np.clip((fy + 8 - yy) / 12, 0, 1) * (0.7 + 0.3 * np.sin(off * 11))

    def _where(self, t):
        """The butterfly's place on the picture, and how fast it beats its wings."""
        d, a, w = self.d, self.t_land, self.way
        h = self.k.joints(t)[0]["hN"]
        hx, hy = self.k.screen(t, (h[0] + 1.0, h[1] + 2.6))
        fl = lambda s: (math.sin(s * 2.3 + w[0]) * 9 + math.sin(s * 4.1 + w[1]) * 4, math.sin(s * 3.1 + w[2]) * 6 + math.sin(s * 6.3 + w[3]) * 2.5)  # noqa: E731
        if t < a:
            u = _ease(t / a)
            k = min((a - t) / 1.4, 1)
            q = fl(t)
            return self.gap * (1 - u) + hx * u + q[0] * k, 196 * (1 - u) + hy * u + q[1] * k - 14 * math.sin(math.pi * u), 1.0
        if t > self.t_off:
            v = t - self.t_off
            q, k = fl(t), min(v / 1.2, 1)
            u = _ease(v / 6.5)
            x0, y0 = self._where(self.t_off)[:2]
            return x0 * (1 - u) + (self.gap + d * 6) * u + q[0] * k, y0 * (1 - u) + 176 * u + q[1] * k - 12 * k, 1.0
        return hx, hy, 0.0

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        f = self.wall.copy()
        g = self.bg.render(t).astype(np.float32)
        self._burn(g, t)
        f[self.open] = np.minimum(g[self.open] * 1.12, 255)
        ell(f, self.x - d * 6, fy + 3, 34, 4, 0.35)
        f = self.cam.view(f, cam)
        if t < self.t_grip:
            hx, _ = k.screen(self.t_grip, k.joints(self.t_grip)[0]["hN"])
            a = 0.0 if d > 0 else math.pi
            loose(f, [(hx * z + ox, (fy - 0.5) * z + oy, k.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c))], rim=k.rim)
        yy, xx, by = blocks(f)
        b = self.beam[np.clip((yy - oy) / z, 0, self.H - 1).astype(int), np.clip((xx - ox) / z, 0, W - 1).astype(int)]
        b = np.floor(b * 7 * (0.94 + 0.06 * math.sin(t * 0.7)) + by) / 7
        f *= 1 + b[..., None] * np.array([0.34, 0.26, 0.12], np.float32)
        f += b[..., None] * np.array([28, 19, 5], np.float32)
        k.draw(f, t, cam=cam)
        f += b[..., None] * np.array([12, 8, 2], np.float32)           # a little of it hangs in front of him too
        mo = np.array([((x + math.sin(t * 0.4 + p) * 9) % W, (y - t * sp) % fy, 0.35 + 0.45 * math.sin(t * 1.3 + p)) for x, y, p, sp in self.motes])
        w = self.beam[mo[:, 1].astype(int), mo[:, 0].astype(int)]
        for i, j in ((0, 0), (1, 0), (0, 1), (1, 1)):
            dots(f, mo[:, 0] * z + ox + i, mo[:, 1] * z + oy + j, rgb("#ffeab0"), np.clip(mo[:, 2] * w * 1.5, 0, 0.9))
        x, y, fly = self._where(t)
        flap = 0.5 + 0.5 * math.sin(t * 21) if fly else 0.66 + 0.34 * math.cos((t - self.t_land) * 1.9)
        X, Y = x * z + ox, y * z + oy
        self.bg._glow(f, X, Y - 3 * z, 15 * z, rgb("#ffd060"), 0.34)
        s = -1 if (t < self.t_land) == (d > 0) else 1          # it faces the way it goes
        loose(f, [(X, Y, z, lambda i: butterfly(_Flip(i, s), flap, self.gold, self.brown, 1.1, 0.35 if fly else 0.12))], pad=14)
        for q in range(12):                                    # a little gold dust behind it
            tt = t - 0.10 * q - 0.05
            if tt > 0 and (tt < self.t_land or tt > self.t_off):
                a, c, _ = self._where(tt)
                _px(f, (a + math.sin(q * 2.4) * 2) * z + ox, (c + q * 0.9) * z + oy, rgb("#ffe27a"), 0.75 * (1 - q / 12))
        return np.clip(f, 0, 255).astype(np.uint8)


class _Flip:
    """An ink that draws mirrored when s is -1."""

    def __init__(self, ink, s):
        self.i, self.s = ink, s

    def poly(self, pts, c):
        self.i.poly([(a * self.s, b) for a, b in pts], c)

    def path(self, pts, w, c):
        self.i.path([(a * self.s, b) for a, b in pts], w, c)

    def disc(self, q, r, c):
        self.i.disc((q[0] * self.s, q[1]), r, c)


# =========================================================================== oak
class _Land(Night):
    """The same hills in any season: only the light and the colours change."""
    milky = True

    def __init__(self, seed, height, season, mood):
        self.plan = seed
        super().__init__(seed, height, "none", season, None, mood)
        self.birds = []

    def _canopy(self, cols):
        keep, self.rng = self.rng, np.random.default_rng(self.plan + 2)
        out = super()._canopy(cols)
        self.rng = keep
        return out

    def _land(self):
        self.rng = np.random.default_rng(self.plan + 1)
        super()._land()


class Oak(_Vision):
    level = 0.83
    # season, light, what falls on the tree and on him, the leaves' three tones
    YEAR = [("summer", "night", (0.58, 0.62, 0.86), ("#5c3424", "#7c4a2c", "#a06a3c")), ("autumn", "dawn", (1.02, 0.88, 0.76), ("#a8481e", "#d8742a", "#f0a848")),
            ("winter", "overcast", (0.86, 0.92, 1.04), ("#a8481e", "#d8742a", "#f0a848")), ("spring", "dawn", (1.02, 0.94, 0.88), ("#6a9a3c", "#8cc04c", "#c0e078")),
            ("summer", "golden", (1.10, 1.02, 0.84), ("#3c7a34", "#5a9c40", "#94c858"))]

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d = _side(seed)
        for q in range(24):
            first = _Land(seed + q * 101, height, *self.YEAR[0][:2])
            if first.shore is None and not first.water:
                break
        self._stage(seed, height, "night", "summer", dur, "vista", first)
        self.d, self.gale, self.fx = d, -d * 0.5, []
        T = lambda u: u * dur / 18.0  # noqa: E731
        self.lands = [first] + [_Land(first.plan, height, s, m) for s, m, _, _ in self.YEAR[1:]]
        self.sky_on = first.fg[..., 3] == 0
        self.turns = [(T(4.6), T(6.1)), (T(7.1), T(8.5)), (T(10.0), T(11.4)), (T(12.7), T(14.2))]
        self.greens = [rgb(b.m["ground"][2]) * 0.95 for b in self.lands]
        fy, rng = self.fy, self.rng
        self.cx = W / 2 - d * 42
        x = self.x = self.cx + d * 31
        self._oak(self.cx)
        self.tint = np.ones(3, np.float32)
        k = self.k = self._knight(x, d, sword=False, crouch=31.5, hipx=-3.0, lean=-0.34, fw=1.0, fN=(18.0, 0.0), fF=(28.0, 0.0), head=0.05,
                                  hand=(17.0, -5.0), off=(8.0, -15.0), puff=2.2)
        k.rim = None
        k.wounds += [(-60.0, (4.4, 12.0), 0.7)]
        k.to(T(1.0), T(2.0), "s", head=-0.40)                                               # all those stars
        self.t_die = T(3.2)
        k.to(self.t_die - 0.5, self.t_die, "s", eye=0.0)
        k.to(self.t_die, self.t_die + 1.0, "i", head=0.62, hand=(15.0, -17.0), off=(4.0, -17.5), puff=0.0, lean=-0.30)
        k.bake(dur)
        k.hold = self._blade
        H = height
        self.grow = noise(rng, W * 2, H * 2, 9, 9, 3)                   # where the moss comes first
        g = np.random.default_rng(seed + 31)
        self.pole = (W / 2 + d * 36, 150.0)
        self.stars = (g.uniform(8, 250, 300), g.uniform(0, math.tau, 300), g.uniform(0.35, 1, 300))
        self.air = [(g.uniform(0, W), g.uniform(0, 250), g.uniform(0.7, 1.3), g.uniform(0, 6.3)) for _ in range(120)]
        self.wild = [Blooms(g, 34, 0, W, fy + 5, H - 8, "#f4f0ff", "#ffd84a", rgb("#5a8a3c")), Blooms(g, 30, 0, W, fy + 4, H - 8, "#ffcc3a", "#fff0b0", rgb("#5a8a3c")),
                     Blooms(g, 16, min(x - d * 20, x + d * 44), max(x - d * 20, x + d * 44), fy + 2, fy + 8, "#e85a78", "#ffe8a0", rgb("#4a7a34"), h=(6, 13))]
        self.t_come, self.t_rest = T(14.4), T(16.2)
        self.gold, self.brown = rgb("#ffc23a"), rgb("#8a4a18")
        self.cam.to(0, 0.02, 1.4, x + d * 6, fy - 30)
        self.cam.to(self.t_die + 0.2, T(5.4), 1.0)
        self.cam.to(T(14.0), T(17.2), 1.34, x + d * 10, fy - 32)
        self.events += [(0.2, "breath", T(2.4)), (T(0.5), "pain"), (T(1.2), "heart", T(2.4)), (self.t_die, "sigh"), (self.t_die + 0.9, "plate"), (self.t_die + 0.6, "hush"),
                        (None, "wind"), (T(5.0), "hoot"), (T(10.6), "bird"), (T(11.8), "bird"), (T(13.4), "bird"), (T(14.2), "chime"), (T(15.4), "bird"), (T(13.0), "peace", "golden")]
        self.focus = (int(x), fy - 30)

    # ------------------------------------------------------------ the tree
    def _oak(self, cx):
        H, rng, d, fy = self.H, np.random.default_rng(self.seed + 12), self.d, self.fy
        im = Image.new("L", (W * 3, H * 3), 0)
        g = ImageDraw.Draw(im)
        tips = []

        def limb(x, y, a, w, n):
            """One bough: it wanders, thins and forks."""
            for _ in range(n):
                L = rng.uniform(9, 14)
                a += rng.normal(0, 0.16)
                a += 0.05 * math.copysign(1, math.cos(a)) * (abs(math.sin(a)) < 0.25)
                x1, y1, w1 = x + math.cos(a) * L, y - math.sin(a) * L, w * 0.90
                g.line([(x * 3, y * 3), (x1 * 3, y1 * 3)], fill=255, width=max(int(w * 3), 1))
                g.ellipse((x1 * 3 - w1 * 1.5, y1 * 3 - w1 * 1.5, x1 * 3 + w1 * 1.5, y1 * 3 + w1 * 1.5), fill=255)
                x, y, w = x1, y1, w1
                if w < 5:
                    tips.append((x, y))
                if w > 1.6 and rng.random() < 0.55:
                    limb(x, y, a + rng.choice([-1, 1]) * rng.uniform(0.5, 0.95), w * 0.62, max(n - 2, 2))
        trunk = [(cx - 25, fy + 6), (cx - 14, fy - 5), (cx - 11, fy - 26), (cx - 10, fy - 66), (cx - 15, fy - 100), (cx + 15, fy - 100), (cx + 10, fy - 66), (cx + 11, fy - 26), (cx + 15, fy - 5), (cx + 27, fy + 6)]
        g.polygon([(a * 3, b * 3) for a, b in trunk], fill=255)
        r = math.pi / 2
        limb(cx + d * 8, fy - 92, r - d * 1.18, 9.5, 9)       # the great bough over him
        limb(cx + d * 5, fy - 98, r - d * 0.55, 11, 10)
        limb(cx - d * 2, fy - 98, r + d * 0.12, 11, 10)
        limb(cx - d * 8, fy - 94, r + d * 0.85, 9, 7)
        yy, xx = grid(H)
        self.wood_on = np.asarray(im.resize((W, H), Image.BOX)) > 110
        b, tex = bayer(H, W), noise(rng, W, H, 4, 24, 3)
        v = 0.42 + (xx - cx) * d / 46 * (yy > fy - 100) + (tex - 0.5) * 1.3 + (b - 0.5) * 0.3 + 0.12 * (yy < fy - 100)
        self.wood = np.stack([rgb(c) for c in ("#2e221e", "#4a382c", "#6a523c", "#8a6e50")])[np.clip((v * 4).astype(int), 0, 3)]
        self.wood[self.wood_on & ~np.roll(self.wood_on, d, 1)] *= 0.72
        self.wood_top = self.wood_on & ~np.roll(self.wood_on, 2, 0)
        self.leaf_at = np.full((H, W), 9.0, np.float32)      # when each leaf comes out (small numbers first) and its tone
        self.leaf_v = np.zeros((H, W), int)
        for x, y in sorted(((x + rng.normal(0, 9), y + rng.normal(0, 7)) for x, y in tips for _ in range(5)), key=lambda p: p[1] * rng.uniform(0.8, 1.2)):
            r, when = rng.uniform(4, 8), rng.uniform(0.03, 0.72)
            x0, x1, y0, y1 = max(int(x - r - 2), 0), min(int(x + r + 3), W), max(int(y - r - 2), 0), min(int(y + r + 3), H)
            if x1 <= x0 or y1 <= y0:
                continue
            X, Y = (xx[y0:y1, x0:x1] - x) / r, (yy[y0:y1, x0:x1] - y) / (r * 0.78)
            speck = rng.random(X.shape)
            m = np.hypot(X, Y) + (speck - 0.5) * 0.55 < 0.95
            tone = np.clip((0.52 - Y * 0.42 + X * d * 0.30 + (speck - 0.5) * 0.75) * 3, 0, 2).astype(int)
            self.leaf_at[y0:y1, x0:x1][m] = (when + speck * 0.27)[m]
            self.leaf_v[y0:y1, x0:x1][m] = tone[m]
        self.leaf_on = self.leaf_at < 1.0

    def _blade(self, ink, j, t):
        """The sword that ended it, and later what climbs up it."""
        T = lambda a, b: (j["hip"][0] + j["fw"][0] * a + j["up"][0] * b, j["hip"][1] + j["fw"][1] * a + j["up"][1] * b)  # noqa: E731
        p, a = T(4.2, 12.5), 0.88
        P = lambda u, v=0.0: (p[0] + math.cos(a) * u - math.sin(a) * v, p[1] + math.sin(a) * u + math.cos(a) * v)  # noqa: E731
        age = _ease((t - self.turns[1][0]) / 5)
        c = {**self.k.c, "blade": rgb("#e6eaf4") * (1 - age) + rgb("#a88a72") * age}
        sword(ink, P(19.0), a + math.pi, 1.0, c, buried=19.5, blood=0.26 * (1 - age))
        self.hilt = P(27.5)
        u = _ease((t - self.turns[2][0] - 0.6) / (self.turns[3][1] - self.turns[2][0]))
        if u > 0:
            n = max(int(26 * u), 2)
            ink.path([P(q, math.sin(q * 0.55) * 2.3) for q in range(-3, n - 2)], 0.9, rgb("#4c7a34"))
            for q in range(0, n - 2, 4):
                s = 1 if (q // 4) % 2 else -1
                ink.disc(P(q, math.sin(q * 0.55) * 2.3 + 1.6 * s), 1.25, rgb("#7ab04a" if s > 0 else "#5c9440"))
            for q, on in ((9, 0.72), (18, 0.9)):
                if u > on:
                    e = P(q, -3.4)
                    for w in range(5):
                        ink.disc((e[0] + math.cos(w * 1.257) * 1.3, e[1] + math.sin(w * 1.257) * 1.3), 1.0, rgb("#f4f0ff"))
                    ink.disc(e, 0.8, rgb("#ffd84a"))

    # ------------------------------------------------------------ the year
    def _when(self, t):
        """Which two parts of the year it is between, and how far."""
        for i, (a, b) in enumerate(self.turns):
            if t < a:
                return i, i, 0.0
            if t < b:
                return i, i + 1, _ease((t - a) / (b - a))
        return 4, 4, 0.0

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        i, j, u = self._when(t)
        mix = lambda a, b: np.asarray(a, np.float32) * (1 - u) + np.asarray(b, np.float32) * u  # noqa: E731
        (t0, t1), (s0, s1), (m0, m1) = self.turns[0], self.turns[1], self.turns[2]
        f = self.lands[i].render(t).astype(np.float32)
        if i == 0:                                        # the sky wheels round, faster and faster
            r, a, br = self.stars
            v = max(t - self.t_die + 0.3, 0)
            turn, tail = 0.004 * t + 0.10 * v ** 2, min(0.012 + 0.15 * v, 0.42)
            g = f.copy()
            for q in range(14):
                w = a + d * (turn - tail * q / 14)
                dots(g, self.pole[0] + np.cos(w) * r, self.pole[1] + np.sin(w) * r, np.array([236, 240, 255], np.float32), br * (1 - q / 14) * 0.85)
            f[self.sky_on] = g[self.sky_on]
        if j != i:
            f = f * (1 - u) + self.lands[j].render(t).astype(np.float32) * u
        tint, col = mix(self.YEAR[i][2], self.YEAR[j][2]), mix([rgb(c) for c in self.YEAR[i][3]], [rgb(c) for c in self.YEAR[j][3]])
        green = mix(self.greens[i], self.greens[j])
        snow = _ease((t - s0 - 0.5) / 1.6) * (1 - _ease((t - m0) / 1.3))
        moss = _ease((t - m0 - 0.4) / 5.5)
        f[self.wood_on] = (self.wood * tint)[self.wood_on]
        top = self.wood_top & (bayer(self.H, W) < snow * 1.1)
        f[top] = rgb("#f2f6fc") * tint
        leaves = 0.40 - 0.33 * _ease((t - t0 - 0.9) / (s0 + 0.4 - t0 - 0.9))     # late in the year: half bare already
        if t > m0:
            leaves = 1.02 * _ease((t - m0 - 0.5) / (self.turns[3][1] - m0 - 0.8))
        on = self.leaf_on & (self.leaf_at < leaves)
        f[on] = (col * tint)[self.leaf_v[on]]
        ell(f, self.x - d * 10, fy + 3, 46, 5, 0.30)
        f = self.cam.view(f, cam)
        # he is still there
        g = np.full_like(f, -1.0)
        k.draw(g, t, cam=cam, shadow=False)
        lo = g.min(-1)
        body = lo >= 0
        f[(lo > -0.99) & ~body] *= 0.4
        g[body] *= np.maximum(tint * 0.5 + float(tint.mean()) * 0.5, 0.56)
        if moss > 0:
            h, w = f.shape[:2]
            way = np.clip(((np.arange(h) - oy) / z * 2), 0, self.H * 2 - 1).astype(int)[:, None], np.clip(((np.arange(w) - ox) / z * 2), 0, W * 2 - 1).astype(int)[None, :]
            n = self.grow[way] + 0.16 * (np.arange(h)[:, None] - oy < (fy - 14) * z)       # it starts low down
            m = body & (n < 0.20 + 0.40 * moss)
            tone = np.where(n < 0.26 + 0.26 * moss, 1.0, 0.76)[..., None]
            g[m] = (g * 0.30 + rgb("#5f8a3a") * tint * tone * 0.80)[m]
        if snow > 0.05:
            n = int(round(5 * snow))
            m = body & ~np.roll(body, n, 0)
            g[m] = rgb("#f4f8fe") * tint
        f[body] = g[body]
        up = _ease((t - m0 - 0.9) / 3.6)
        for q, b in enumerate(self.wild):
            b.draw(f, t, cam, lambda x, t, q=q: _ease((t - m0 - 0.8 - 0.7 * q - abs(x - self.x) / 90) / 2.0), tint)
        _grass(f, 0, W, fy * z + oy + 8, green, np.random.default_rng(self.seed + 5), t, int(120 + 150 * up), h=(3, 8 + 8 * up))
        self._air(f, t, cam, col, tint, snow)
        if t > self.t_come:                              # somebody has come to see
            hx, hy = k.screen(t, (self.hilt[0] + 0.5, self.hilt[1] + 1.4))
            v = _ease((t - self.t_come) / (self.t_rest - self.t_come))
            far = 1 - v
            x, y = hx + d * 96 * far + math.sin(t * 2.6) * 9 * min(far * 4, 1), hy - 34 * math.sin(math.pi * v) + math.sin(t * 5.1) * 5 * min(far * 4, 1)
            flap = 0.5 + 0.5 * math.sin(t * 21) if far > 0.01 else 0.66 + 0.34 * math.cos((t - self.t_rest) * 1.9)
            loose(f, [(x * z + ox, y * z + oy, z, lambda q: butterfly(_Flip(q, -d), flap, self.gold, self.brown, 0.9, 0.3 * (far > 0.01) + 0.1))], pad=12)
        return np.clip(f, 0, 255).astype(np.uint8)

    def _air(self, f, t, cam, col, tint, snow):
        """What comes down: leaves, then snow, then blossom."""
        z, ox, oy = cam
        (t0, _), (s0, _), (m0, _) = self.turns[:3]
        for n, (x, y, sp, ph) in enumerate(self.air):
            for a, b, few, speed, shade, big in ((t0 + 0.4, s0 + 1.0, 2, 34, col[n % 3] * tint, 2), (s0 + 0.2, m0 + 0.2, 1, 26, rgb("#f6faff"), 1), (m0 + 1.2, self.turns[3][1], 4, 15, rgb("#ffd8e4") * tint, 1)):
                if a < t < b and n % few == 0:
                    al = min((t - a) / 0.8, (b - t) / 0.8, 1) * 0.95
                    X = (x + self.gale * speed * 0.6 * (t - a) + math.sin(t * 1.7 + ph) * 6) % (W + 10) - 5
                    Y = (y + (t - a) * speed * sp) % 262 + self.fy - 254
                    for q in range(big):
                        _px(f, (X + q) * z + ox, Y * z + oy, shade, al)


__all__ = ["Flower", "FarLight", "Valley", "Butterfly", "Oak"]
