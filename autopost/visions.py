"""Nights when she comes to him, made of light, and one evening when she is really there. He loves her, he is sworn
to the beacon on the mountain, and none of it can be kept (see princess.py; same interface: render(t) -> uint8 frame).

  Embrace   he holds her across his lap in the dark; she goes up in sparks and his arms close on nothing.
  Mist      she sits with him above a sleeping valley, walks on, turns to mist, and runs through his fingers.
  Shield    a mother and child of light, the life he gave up; the little hand leaves its print on his shield.
  Tomb      he lays his head on a cold stone, and in the moonbeam she is there, for as long as the beam lasts.
  Solace    he comes to her door worn out and falls to his knees; she holds his head until the beacon calls.
"""
from __future__ import annotations

import math

import numpy as np

from .art import Scene
from .knight import SS, Ink, Track, loose, sword
from .knight_scenes import _grass
from .pixels import W, bayer, noise, rgb, shift
from .princess import ROBES, SASH, Lady, _Story
from .realms import _ease, _px
from .stagecraft import Glow, blocks, dots, grid, lamps

WARM, COLD, PALE = rgb("#ffc27c"), rgb("#9adcf0"), rgb("#ffe6c0")


# ------------------------------------------------------------------ what the scenes are built from
class Night(Scene):
    """A night landscape with a large moon where the scene wants it (moon = x, y, radius)."""

    def __init__(self, seed, height, subject="none", season="summer", moon=None, mood="night"):
        self.moon = moon
        super().__init__(seed, height, mood=mood, subject=subject, season=season)

    def _sun_moon(self):
        if self.moon is None:
            return super()._sun_moon()
        x, y, r = self.moon
        self.sun_x = int(x)
        yy, xx = grid(self.H)
        b, n = bayer(self.H, W), noise(self.rng, W, self.H, 9, 9, 3)
        dist = np.hypot(xx - x, yy - y)
        g = np.clip(1 - (dist - r) / (r * 4.2), 0, 1) ** 2.2
        g = (np.floor(g * 7 + b) / 7)[..., None] * 0.55
        self.sky = self.sky * (1 - g) + rgb("#7c9ad8") * g
        q = np.clip((n * 1.5 + ((xx - x) + (yy - y)) / r * 0.35 + (b - 0.5) * 0.35) * 2, 0, 2).astype(int)
        disc = dist <= r
        self.sky[disc] = np.stack([rgb("#fffbe8"), rgb("#ece6cc"), rgb("#cfc9b4")])[q][disc]


def night(seed, height, subject="none", season="summer", moon=None, lake=False, mood="night"):
    best, seen = None, -1.0
    for k in range(24):
        sc = Night(seed + k * 101, height, subject, season, moon, mood)
        if (sc.shore is not None) != lake:
            continue
        if moon is None:
            return sc
        yy, xx = grid(height)       # little or nothing should stand in front of the moon
        clear = float((sc.fg[..., 3] == 0)[np.hypot(xx - moon[0], yy - moon[1]) <= moon[2]].mean())
        if clear > seen:
            best, seen = sc, clear
        if clear > 0.8:
            break
    return best or sc


def masonry(rng, H, cols, light, bw=13, bh=8):
    """A wall of dressed stone; light (0..1 for every pixel) picks among the tones."""
    yy, xx = grid(H)
    row = np.floor(yy / bh)
    x = xx + (row % 2) * bw * 0.5 + (row * 37 % 5)
    col = np.floor(x / bw)
    v = light * (len(cols) - 0.2) + (((row * 7919 + col * 104729) % 97) / 97 - 0.5) * 0.9 + (noise(rng, W, H, 9, 7, 3) - 0.5) * 1.3 + (bayer(H, W) - 0.5) * 0.7
    img = np.stack([rgb(c) for c in cols])[np.clip(v.astype(int), 0, len(cols) - 1)]
    seam = (yy % bh < 1) | (x % bw < 1)
    return img * np.where(seam, 0.62, 1.0)[..., None]


def flags(rng, H, y0, cols, light):
    """A stone floor running away from us, from y0 down."""
    yy, xx = grid(H)
    u = np.clip((yy - y0) / (H - y0), 0.0, 1)
    row = np.floor(np.sqrt(u) * 6.99)
    x = (xx - W / 2) / (0.45 + u) + row % 2 * 14
    v = light * (len(cols) - 0.2) + (((row * 31 + np.floor(x / 28) * 17) % 11) / 11 - 0.5) * 0.8 + (noise(rng, W, H, 16, 5, 3) - 0.5) + (bayer(H, W) - 0.5) * 0.7
    img = np.stack([rgb(c) for c in cols])[np.clip(v.astype(int), 0, len(cols) - 1)]
    seam = (np.abs(np.sqrt(u) * 6.99 - row) < 0.10) | (x % 28 < 1.2)
    return img * np.where(seam, 0.6, 1.0)[..., None], yy >= y0


def arch(H, x, top, half, base, tall=1.25):
    """The inside of a pointed arch."""
    yy, xx = grid(H)
    u = np.clip((yy - top) / (half * tall * 1.1), 0, 1)
    return (np.abs(xx - x) < half * u ** 0.55) & (yy >= top) & (yy < base)


def boulder(rng, H, cx, base, rx, ry, cols, side=-1):
    """A weathered rock: its colours, and where it is."""
    yy, xx = grid(H)
    n, b = noise(rng, W, H, 13, 11, 4), bayer(H, W)
    X, Y = (xx - cx) / rx, (yy - base) / ry
    m = (np.abs(X) ** 2.4 + np.abs(np.minimum(Y, 0)) ** 2.2 + (n - 0.5) * 0.42 < 0.92) & (yy < base + 3 + (n - 0.5) * 4)
    v = 0.42 - Y * 0.34 + side * X * 0.30 + (n - 0.5) * 1.25 + (b - 0.5) * 0.22
    v[m & ~np.roll(m, 2, 0)] += 0.3
    return np.stack([rgb(c) for c in cols])[np.clip((v * len(cols)).astype(int), 0, len(cols) - 1)], m


class Blooms:
    """Small flowers on thin stems that lean with the wind."""

    def __init__(self, rng, n, x0, x1, y0, y1, petal, eye, stem, h=(4, 10)):
        self.petal, self.eye, self.stem = rgb(petal), rgb(eye), stem
        self.f = sorted([(rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(*h), rng.uniform(0, 6.3), rng.uniform(0.75, 1.1)) for _ in range(n)], key=lambda p: p[1])

    def draw(self, f, t, cam, up=None, tint=1.0):
        """up(x, t): how far a flower at x has opened, 0 to 1."""
        z, ox, oy = cam
        for x, y, h, ph, tone in self.f:
            u = 1.0 if up is None else up(x, t)
            if u <= 0.02:
                continue
            lean = (math.sin(t * 1.5 + ph + x * 0.05) + 0.4 * math.sin(t * 3.4 + ph)) * 1.5
            s = f.shape[1] // W
            n = max(int(h * z * u / s), 1)
            X, Y = x * z + ox, y * z + oy
            for q in range(n):
                _px(f, X + lean * s * (q / n) ** 2, Y - q * s, self.stem * tone)
            X, Y, p = round(X + lean * s), round(Y - n * s), self.petal * tint * tone
            r = (1 if z / s < 1.7 else 2) if u > 0.6 else 0
            for q in range(1, r + 1):
                for dx, dy, k in ((-q, 0, .92), (q, 0, 1), (0, -q, 1.05), (0, q, .78)):
                    _px(f, X + dx * s, Y + dy * s, np.minimum(p * k, 255))
            _px(f, X, Y, self.eye * tint if r else p)


class Light(Lady):
    """The princess in more ways than standing. form 0..1 moves the gown between the two shapes she was made with."""
    SHAPES = {   # front and back edge of the gown from waist to hem; h is the height of her hips, m the wind in the hem
        "stand": lambda T, h, m: ([T(4, 0), (5.6 + m * .05, 27), (6.9 + m * .2, 21), (8.2 + m * .45, 13), (9.8 + m * .75, 6), (11.2 + m, 1.2)],
                                  [T(-4.6, 0), (-6.2 + m * .06, 27), (-7.8 + m * .25, 21), (-10.2 + m * .6, 13), (-12.9 + m, 6), (-15.5 + m * 1.35, 1.2)]),
        "seat": lambda T, h, m: ([T(4, 0), (10, h + 3.5), (16, h + 2), (18.5, h * .6), (20 + m * .3, h * .25), (25 + m * .6, 1.2)],
                                 [T(-4.6, 0), (-6.5, h - 2), (-3, h - 6), (3, h * .4), (3, h * .2), (0, 1.0)]),
        "kneel": lambda T, h, m: ([T(4, 0), (9, 12.5), (12.5, 10), (14, 6), (15, 3), (16, 1.2)],
                                  [T(-4.6, 0), (-8, 11), (-12, 7.5), (-16, 5), (-20.5 + m * .5, 3), (-25 + m, 1.0)]),
        "lie": lambda T, h, m: ([T(4, 0), (9, h + 5), (16, h + 5.5), (23, h - 2), (29, h - 12), (48 - m, 1.4)],
                                [T(-4.6, 0), (4, h - 6), (12, h - 7), (17, h - 11), (20, 3.2), (29 - m, 0.6)]),
    }

    def __init__(self, ground, facing=1, scale=1.0, forms=("stand", "stand"), form=0.0, **kw):
        super().__init__(ground, facing, scale, robe="#cbb9a4", **kw)
        self.forms, self.tr["form"] = forms, Track(form)
        self.ribbon_until = -1.0

    def _solve(self, t, walked):
        j = super()._solve(t, walked)
        j["form"] = float(self.tr["form"].at(t))
        return j

    def _drape(self, j, T):
        h, u = j["hip"][1], j["form"]
        a, b = (self.SHAPES[s](T, h, j["hem"]) for s in self.forms)
        return tuple([(p[0] * (1 - u) + q[0] * u, p[1] * (1 - u) + q[1] * u) for p, q in zip(x, y)] for x, y in zip(a, b))

    def x_now(self, t):
        return float(self.tr["x"].at(t))


class Child:
    """A very small one, still unsure on its feet."""

    def __init__(self, ground, facing, scale, x):
        self.ground, self.d, self.K = ground, facing, scale
        self.tr = {"x": Track(x), "hand": Track((4.0, -5.0)), "head": Track(0.0)}

    def to(self, t0, t1, kind="s", **pose):
        for k, v in pose.items():
            self.tr[k].to(t0, t1, v, kind)

    def palm(self, t):
        h = self.tr["hand"].at(t)
        return float(self.tr["x"].at(t)) + self.d * (1.0 + h[0]) * self.K, self.ground - (15.0 + h[1]) * self.K

    def draw(self, f, t, cam):
        z, ox, oy = cam
        K, d, x = self.K * z, self.d, float(self.tr["x"].at(t))
        v = abs(float(self.tr["x"].at(t + 0.05)) - float(self.tr["x"].at(t - 0.05))) * 10
        s = math.sin(t * 9) * min(v / 8, 1)
        X, Y, R = x * z + ox, self.ground * z + oy, int(24 * K)
        x0, y0 = int(X) - R, int(Y) - int(36 * K)
        k = Ink(2 * R, int(40 * K), lambda p: ((X + d * (p[0] + s * 0.05 * p[1]) * K - x0) * SS, (Y - p[1] * K - y0) * SS), K * SS, d=d)
        g, sk, hr = rgb("#ece2d0"), rgb("#ecc0a0"), rgb("#c89a5c")
        hand, tilt = self.tr["hand"].at(t), float(self.tr["head"].at(t))
        k.limb((0.6, 15), (6.0 - s * 2, 9.5 + s), 1.7, 1.2, g * 0.72)
        for q in (-1, 1):
            k.disc((q * 2.0 + s * q * 1.6 + 0.8, 1.0), 1.5, sk * 0.85)
        k.poly([(-2.6, 17), (2.4, 17), (4.2, 9), (6.0, 2), (-6.4, 2), (-4.2, 9)], g * 0.9)
        k.path([(0.4, 15), (0.8, 9), (1.6, 2.6)], 1.2, g * 0.7)
        k.path([(-2.0, 13), (-3.6, 3)], 1.0, g * 0.72)
        hx, hy = 0.6 + tilt * 3, 22.0
        P = lambda pts: [(hx + a, hy + b) for a, b in pts]  # noqa: E731
        for a in np.linspace(2.2, 4.3, 5):  # curls at the back of the neck
            k.disc((hx - 0.6 + 3.9 * math.cos(a), hy + 0.6 + 4.2 * math.sin(a)), 1.8, hr * 0.78)
        k.poly(P([(2.6, 3.4), (3.9, 2.0), (4.1, 0.7), (4.75, -0.35), (4.3, -0.9), (4.45, -1.5), (4.05, -2.1), (4.0, -2.8), (2.8, -4.0), (0.6, -4.1), (-2.2, -2.6), (-3, 1), (-1, 3.6)]), sk)
        k.disc((hx + 1.9, hy - 1.9), 1.1, sk * np.array([1.0, 0.91, 0.89], np.float32))
        k.path(P([(3.7, -1.75), (4.3, -1.6)]), 0.5, sk * np.array([0.84, 0.56, 0.56], np.float32))
        k.disc((hx + 2.75, hy - 0.1), 0.72, rgb("#3a2620"))
        k.disc((hx + 2.95, hy + 0.2), 0.26, rgb("#ffffff"))
        k.path(P([(2.0, 1.5), (3.3, 1.6)]), 0.4, hr * 0.8)
        k.poly(P([(3.8, 2.6), (2.6, 4.4), (0, 5.2), (-3, 4.2), (-4.8, 1.4), (-4.7, -1.8), (-3.2, -3.4), (-1.6, -2.6), (-0.8, -0.2), (0.3, 1.8), (2.2, 2.2)]), hr * 0.92)
        for a, b, m in ((2.6, 3.1, 1.12), (0.4, 4.0, 1.2), (-2.2, 3.2, 1.06), (-3.6, 0.8, 1.16), (-3.6, -1.6, 0.98), (-1.4, 1.2, 0.86)):
            k.disc((hx + a, hy + b), 1.15, np.minimum(hr * m, 255))
        k.limb((0.4, 15), (1.0 + hand[0], 15 + hand[1]), 1.8, 1.3, g)
        k.disc((1.0 + hand[0], 15 + hand[1]), 1.4, sk)
        k.stamp(f, x0, y0, None)


class _Vision(_Story):
    """What these share: darkness, the light she gives, and the oath burning far away."""
    K, level = 1.1, 0.82

    def _begin(self, seed, height, season, dur, sound="vista", mood="night", d=None, **bg):
        if season == "autumn" and mood == "night":
            season = "summer"        # red leaves turn black at night
        self._stage(seed, height, mood, season, dur, sound, bg=night(seed, height, season=season, mood=mood, **bg))
        self.d = d or int(self.rng.choice([-1, 1]))
        self.gale = -self.d * 0.5
        s = dur / 18.0
        self.fx = []
        return self.d, (lambda u: u * s)

    def _shade(self, f, cam, dark, lights):
        """lights in the scene's own places: (x, y, radius, colour, strength)."""
        z, ox, oy = cam
        bx, by = getattr(self, "seen", self.beacon)
        lamps(f, dark, [(x * z + ox, y * z + oy, r * z, c, a) for x, y, r, c, a in [*lights, (bx, by - 10, 34, PALE, 0.3 if hasattr(self, "seen") else 1.0)]])

    def _perch(self, x, near=12):
        """The beacon on the highest point of the skyline close to x."""
        sky = self.bg.fg[..., 3] > 0
        xs = range(max(int(x) - near, 4), min(int(x) + near, W - 4))
        x = min(xs, key=lambda q: int(np.argmax(sky[:, q])))
        self.beacon, self.flare = (x, int(np.argmax(sky[:, x])) + 1), 1e9

    def _reach(self, k, t, x, y, key="hand"):
        """His hand on a point of the picture, at his pose of time t (plan the lean first)."""
        sx, sy = k.shoulder(t)
        return {key: ((x - float(k.get("x", t))) * k.d / k.K - sx, (self.fy - y) / k.K - sy)}

    @staticmethod
    def _arm_over(f, who, t, cam):
        """The picture with somebody's near arm on it, and where that arm is: to lay over a figure of light later."""
        g = np.full_like(f, -1.0)
        who.draw(g, t, cam=cam, arm=True)
        lo = g.min(-1)
        edge = (lo > -0.99) & (lo < 0)      # the dark outline around it
        g[lo < 0] = f[lo < 0]
        g[edge] *= 0.45
        return g, lo > -0.99

    def _helm(self, k, t, f=0.0, u=0.0):
        """A point of his helmet on the picture."""
        j, _ = k.joints(t)
        ca, sa = math.cos(j["ha"]), math.sin(j["ha"])
        return k.screen(t, (j["hc"][0] + ca * f + sa * u, j["hc"][1] - sa * f + ca * u))


# =========================================================================== embrace
class Embrace(_Vision):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d, T = self._begin(seed, height, season, dur)
        self._oath(d)
        self.flare = T(6.2)
        x = self.x = W / 2 - d * 14
        k = self.k = self._knight(x, d, sword=False, crouch=31.5, hipx=-3.0, lean=0.16, fw=1.0, fN=(22.0, 0.0), fF=(18.0, 0.0),
                                  head=0.46, hand=(9.0, -14.0), off=(24.0, -7.0))
        k.rim, k.light = PALE, (0.9 * d, -0.3)
        k.to(T(2.6), T(3.8), "s", head=0.66, lean=0.22)                                   # closer
        k.to(self.flare + 0.4, self.flare + 1.2, "s", head=-0.02, lean=0.10)                # the light on the mountain
        k.to(T(7.9), T(8.9), "s", head=0.62, lean=0.22)                                     # not yet
        self.t_go, self.t_gone = T(9.0), T(13.2)
        k.to(self.t_gone - 1.2, self.t_gone + 0.3, "s", hand=(5.0, -9.0), off=(9.0, -11.0), lean=0.34, head=0.74)  # his arms close
        k.to(self.t_gone - 0.4, self.t_gone + 0.4, "s", shake=0.6)
        k.to(self.t_gone + 1.2, self.t_gone + 2.2, "s", hand=(17.0, -3.0), off=(7.0, -16.0), lean=0.12, head=0.34, shake=0.0)  # one spark is left
        self.t_last = self.t_gone + 2.5
        k.to(self.t_last, self.t_last + 1.4, "s", head=-0.36, lean=0.0)
        k.bake(dur)
        her = self.her = Light(self.fy, -d, self.K * 0.95, forms=("lie", "lie"), x=x + d * 4, hips=17.5, lean=-1.22, head=-0.42, wind=-0.35, seed=0.6,
                               hand=(3.0, -13.0), off=(5.0, -12.0), eye=0.0)
        her.to(T(1.4), T(2.0), "s", eye=1.0)
        a = T(2.4)
        her.to(a, T(4.0), "s", hand=her.reach(a, *self._helm(k, T(4.2), 5.0, -4.0)))         # her hand on his helmet
        her.to(self.flare + 0.5, self.flare + 1.3, "s", hand=her.reach(a, *self._helm(k, self.flare + 1.4, 5.5, -5.0)))
        her.to(T(7.9), T(8.9), "s", hand=her.reach(a, *self._helm(k, T(9.0), 5.0, -4.5)))
        her.to(T(8.4), T(9.0), "s", eye=0.0)
        her.bake(dur)
        self.glow = Glow(seed, height, lambda f, t, cam: her.draw(f, t, cam=cam, shadow=False))
        self.glow.turn(self.t_go, self.t_gone, way=(d * 5, -17), first=(-d * 1.0, 0.25), life=3.2)
        self.blooms = Blooms(self.rng, 26, 0, W, self.fy + 6, height - 14, "#d8dcf0", "#e8c860", self.gcol * 0.9)
        self.cam.to(0, 0.02, 1.42, x + d * 14, self.fy - 34)
        self.cam.to(T(5.6), T(7.4), 1.18)
        self.cam.to(T(8.2), T(10.0), 1.42)
        self.cam.to(self.t_last - 0.3, self.t_last + 2.0, 1.0)
        self.events += [(0.4, "breathslow", T(5)), (T(3.6), "heart", T(4.6)), (self.flare, "chime"), (self.t_go + 0.4, "chime"), (self.t_gone, "gasp"), (self.t_gone + 0.3, "plate"),
                        (self.t_last + 0.6, "sigh"), (self.t_go, "hush"), (None, "wind"), self.nature]
        self.focus = (int(x), self.fy - 30)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d = self.k, self.d
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        f = self.cam.view(f, cam)
        k.draw(f, t, cam=cam)
        self.blooms.draw(f, t, cam)
        _grass(f, 0, W, self.fy * z + oy + 7, self.gcol, np.random.default_rng(self.seed + 5), t, 100)
        on = self.glow.there(t)
        hx, hy = k.screen(t, k.joints(t)[0]["hN"])
        u = max(t - self.t_last, 0.0)
        sx, sy = hx + d * (3 + 9 * u) + math.sin(t * 2.2) * 2 * min(u, 1), hy - 7 - 16 * u - 2 * u * u     # the last spark
        left = _ease((t - self.t_gone) / 0.8)
        fl = 1 + 0.04 * math.sin(t * 3.1)
        dark = np.array([0.34, 0.38, 0.54]) + np.array([0.42, 0.42, 0.34]) * _ease((t - self.t_gone) / 3)      # his eyes get used to it
        shade = lambda g: self._shade(g, cam, dark, [(self.x + d * 12, self.fy - 24, 118, WARM, 1.9 * on * fl), (sx, sy, 60, WARM, 0.9 * left)])  # noqa: E731
        arm, m = self._arm_over(f, k, t, cam)
        shade(f)
        shade(arm)
        self.glow.show(f, t, cam)
        f[m] = arm[m]
        if left > 0:
            X, Y = sx * z + ox, sy * z + oy
            self.bg._glow(f, X, Y, 13 * z, WARM, 0.8 * left)
            for q in ((0, 0), (1, 0), (0, 1), (1, 1)):
                _px(f, X + q[0], Y + q[1], rgb("#fffbe8"), left)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== mist
class Mist(_Vision):
    level = 0.80

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        r0 = np.random.default_rng(seed)
        lake = r0.random() < 0.5
        d, T = self._begin(seed, height, season, dur, subject="none" if lake else "village", lake=lake)
        self._oath(d)
        fy, K = self.fy, self.K
        self.gale = -d * 0.9                      # the wind comes up from the valley
        yy, xx = grid(height)
        u = (xx - W / 2) * d
        top = fy + 1 + np.clip(u - 58, 0, None) * 0.75 - np.clip(-u - 40, 0, None) * 0.22 + (noise(self.rng, W, 4, 24, 4)[0] - 0.5) * 4
        self.hill = yy >= top
        lie = np.clip(yy - top + np.asarray(self.bg.ground_y)[None, :] + 1, 0, height - 1).astype(int)   # the meadow, laid over the slope
        self.soil = self.bg.fg[lie, xx.astype(int), :3].astype(np.float32) * 1.1
        g = [rgb(c) for c in self.bg.m["ground"]]
        self.soil[(yy - top) < 2] = g[2] * 1.2
        x = self.x = W / 2 - d * 44
        self.rock = boulder(self.rng, height, x - d * 4, fy + 1, 25, 25, ["#23303c", "#33444f", "#4a5f68", "#6c848a"], d)
        k = self.k = self._knight(x, d, sword=False, crouch=20.0, fw=1.0, fN=(16.0, 0.0), fF=(11.0, 0.0), lean=0.14, head=0.18, hand=(12.0, -17.0), off=(11.0, -18.0))
        k.rim, k.light = rgb("#a8f0f0"), (0.9 * d, -0.3)
        # she sits at his side and looks at the valley, then gets up and goes
        near, out = x + d * 34, x + d * 88
        her = self.her = Light(fy + 1, d, K * 0.97, forms=("seat", "stand"), x=near, hips=15.0, lean=0.0, hand=(9.0, -13.0), off=(10.0, -14.0), wind=self.gale, seed=0.3)
        her.to(T(3.4), T(5.0), "s", form=1.0, hips=33.0, hand=(4.0, -16.0), off=(3.0, -17.0))
        her.to(T(3.4), T(4.2), "s", lean=0.22)
        her.to(T(4.2), T(5.0), "s", lean=0.02)
        her.to(T(5.0), T(7.4), "s", x=out)
        self.t_turn = T(7.9)
        k.to(T(3.8), T(4.8), "s", head=-0.16)
        k.to(T(6.6), T(7.6), "s", lean=0.24, head=-0.06, hand=(18.0, -13.0))
        self.flare = T(7.0)
        back = self.back = Light(fy + 1, -d, K * 0.97, x=out, wind=self.gale, seed=0.3, head=0.12)
        back.to(self.t_turn + 0.3, self.t_turn + 1.5, "s", hand=(17.0, -4.0), lean=0.10, head=0.16)       # come
        k.to(self.t_turn + 1.0, self.t_turn + 2.4, "s", hand=(23.5, 1.0), lean=0.44, head=-0.22)                # he reaches
        self.t_go, self.t_gone = T(10.6), T(14.0)
        for q in np.arange(self.t_go, self.t_gone - 0.4, 0.9):  # his fingers in it
            k.to(q, q + 0.45, "s", hand=(23.0, 2.6))
            k.to(q + 0.45, q + 0.9, "s", hand=(23.8, -0.4))
        k.to(self.t_gone + 0.5, self.t_gone + 1.9, "s", hand=(13.0, -15.0), lean=0.26, head=0.52)
        k.to(dur - 1.9, dur - 0.7, "s", head=-0.12, lean=0.12)
        k.bake(dur)
        her.bake(dur)
        back.bake(dur)
        self.glow = Glow(seed, height, lambda f, t, cam: (her if t < self.t_turn else back).draw(f, t, cam=cam, shadow=False),
                         low="#4fb4c4", high="#f0ffff", halo="#54ccd8", grains=900)
        self.glow.turn(self.t_go, self.t_gone, way=(-d * 21, -5), first=(-d * 0.8, -0.35), life=4.2, stir=9.0)   # it blows back past him
        r = self.rng
        self.fog = noise(r, W * 2, height, 34, 20, 5)
        self.blooms = Blooms(r, 90, 0, W, fy + 5, height - 6, "#e8f4f8", "#f0d870", g[0] * 0.9)
        self.cam.to(T(2.6), T(4.4), 1.28, W / 2 - d * 8, fy - 36)
        self.cam.to(self.t_turn + 0.4, self.t_turn + 2.4, 1.38, W / 2 + d * 4, fy - 38)
        self.cam.to(self.t_gone - 0.2, self.t_gone + 2.4, 1.0)
        self.events += [(0.6, "breathslow", T(6)), (T(3.5), "cloth"), (self.t_turn + 1.2, "heart", T(3.4)), (self.t_turn + 1.4, "plate"), (self.t_go + 0.3, "chime"),
                        (self.t_gone + 0.9, "sigh"), (self.t_go, "hush"), (None, "wind"), self.nature]
        self.focus = (int(x), fy - 30)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        f[self.hill] = self.soil[self.hill]
        f[self.rock[1]] = self.rock[0][self.rock[1]]
        f = self.cam.view(f, cam)
        a = -math.pi / 2 + 0.10 * d
        loose(f, [((self.x - d * 42) * z + ox, (fy - 26 * self.K) * z + oy, self.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c, buried=10.0))], rim=k.rim)
        k.draw(f, t, cam=cam, shadow=False)
        self.blooms.draw(f, t, cam)
        _grass(f, 0, W, fy * z + oy + 8, self.gcol, np.random.default_rng(self.seed + 5), t, 90)
        on = self.glow.there(t)
        hx, hy = (self.her if t < self.t_turn else self.back).screen(t, (0, 26))
        drift = _ease((t - self.t_go) / (self.t_gone - self.t_go))
        rest = _ease((t - self.t_gone) / 3)
        dark = np.array([0.36, 0.50, 0.58]) + 0.22 * rest
        cx = hx - d * 62 * drift
        self._shade(f, cam, dark, [(cx, hy - 6, 126, COLD, max(1.8 * on, 0.7 * (1 - rest) * (t > self.t_go)))])
        self.glow.show(f, t, cam, 0.94)
        if t > self.t_go:  # and the soft body of the mist, around the grains
            v = min((t - self.t_go) / 1.5, 1) * max(0.0, 1 - (t - self.t_gone) / 3.6)
            if v > 0.02:
                yy, xx, by = blocks(f)
                X, Y = (xx - ox) / z, (yy - oy) / z
                off = (X + d * (t - self.t_go) * 15) % (W * 2)
                n = self.fog[np.clip(Y, 0, self.H - 1).astype(int), off.astype(int) % (W * 2)]
                w = np.exp(-((X - cx) / (26 + 42 * drift)) ** 2 - ((Y - hy + 4 + 8 * np.sin(X * 0.05 + t)) / (24 + 5 * drift)) ** 2)
                c = np.clip((n - 0.36) * 1.9, 0, 1) * w * v
                c = (np.floor(c * 7 + by) / 7 * 0.34)[..., None]
                f = f * (1 - c) + rgb("#c4f0f4") * c
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== shield
class Shield(_Vision):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d, T = self._begin(seed, height, season, dur)
        self._oath(-d)
        fy, K = self.fy, self.K
        x = self.x = W / 2 - d * 54
        k = self.k = self._knight(x, d, sword=False, crouch=19.5, fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5), lean=0.20, head=0.52, hand=(17.0, -2.0), off=(15.0, -8.0))
        k.rim, k.light = PALE, (0.9 * d, -0.3)
        k.hold = self._shield
        self.flare = T(11.0)
        self.t_touch = T(7.4)
        k.to(T(2.6), T(3.6), "s", head=0.06, lean=0.12)                                      # a light on the grass
        k.to(T(8.3), T(9.6), "s", head=0.62, lean=0.30, hand=(17.0, -4.0))                       # he bows his head to the little hand
        k.to(self.flare + 0.5, self.flare + 1.3, "s", head=0.0, lean=0.14, hand=(17.0, -2.0))
        her = self.her = Light(fy + 1, -d, K * 0.97, forms=("kneel", "kneel"), x=x + d * 88, hips=16.0, hand=(15.0, -13.0), off=(14.0, -11.0), lean=0.12, head=0.30, wind=-0.3, seed=0.9)
        kid = self.kid = Child(fy + 1, -d, K * 0.97, x + d * 70)
        px, py = x + d * 26.5 * K, fy - 17.5 * K                                             # where the hand will land
        self.print = (26.0, 17.5)
        kid.to(T(4.6), T(6.6), "l", x=px + d * 9 * K)
        her.to(T(5.0), T(5.8), "s", hand=(17.0, -9.0), lean=0.20)
        at = ((px + d * 9 * K - px) * d / kid.K - 1.0, (fy + 1 - py) / kid.K - 15.0)
        kid.to(T(6.6), self.t_touch, "s", hand=at, head=0.25)
        kid.to(self.flare + 0.8, self.flare + 1.4, "s", hand=(4.0, -4.0), head=0.0)
        her.to(self.flare + 0.8, self.flare + 1.8, "s", hand=(18.0, 2.0), lean=0.26, head=0.10)             # and she would hold his face
        self.t_go, self.t_gone = T(12.6), T(15.2)
        k.to(self.t_gone + 0.2, self.t_gone + 1.3, "s", head=0.50, lean=0.26)                              # the print is still there
        k.to(dur - 1.6, dur - 0.7, "s", head=0.30, hand=(17.0, -5.0))
        k.bake(dur)
        her.bake(dur)

        def both(f, t, cam):
            her.draw(f, t, cam=cam, shadow=False)
            kid.draw(f, t, cam)
        self.glow = Glow(seed, height, both, grains=760)
        self.glow.turn(T(1.0), T(3.4), way=(d * 3, -14), gather=True, life=2.4)
        self.glow.turn(self.t_go, self.t_gone, way=(d * 4, -17), first=(d * 0.7, 0.4), life=3.0)
        self.blooms = Blooms(self.rng, 60, 0, W, fy + 5, height - 8, "#f4ecd8", "#e8b84c", self.gcol * 0.95)
        self.cam.to(T(2.4), T(4.4), 1.34, W / 2 + d * 4, fy - 32)
        self.cam.to(T(6.4), T(8.2), 1.45, W / 2 - d * 4, fy - 30)
        self.cam.to(self.flare, self.flare + 1.8, 1.30, W / 2, fy - 32)
        self.cam.to(self.t_gone, self.t_gone + 1.8, 1.55, x + d * 22, fy - 28)
        self.events += [(T(1.2), "chime"), (0.5, "breathslow", T(5)), (T(2.8), "gasp"), (T(6.0), "heart", T(4.6)), (self.t_touch, "chime"), (self.t_touch + 1.2, "plate"),
                        (self.flare + 0.8, "sigh"), (self.t_go + 0.2, "chime"), (self.t_gone + 0.8, "plate"), (None, "wind"), self.nature]
        self.focus = (int(x), fy - 24)

    def _shield(self, ink, j, t):
        """A tall plain shield standing in the grass, turned a little toward us; the hand's print stays lit on it."""
        c = self.k.c
        st = c["steel"] * 1.5
        ox, k = 24.5, ink
        edge = [(-9, 33), (-3, 35.5), (4, 36), (9.5, 34), (9.6, 22), (7.4, 11), (2.2, 0.5), (-2.0, 1.4), (-7.6, 12), (-9.6, 23)]
        k.poly([(ox + a - 1.8, b - 0.6) for a, b in edge], st * 0.45)
        k.poly([(ox + a, b) for a, b in edge], st * 0.72)
        k.poly([(ox + a * 0.84, 18.5 + (b - 18.5) * 0.88) for a, b in edge], st)
        k.poly([(ox + 1.0, 33.6), (ox + 7.6, 31.8), (ox + 7.8, 21), (ox + 5.6, 12), (ox + 1.0, 4)], np.minimum(st * 1.22, 255))
        k.path([(ox + 1.0, 34), (ox + 1.0, 4)], 0.9, st * 1.4)
        for a, b in ((-6.6, 31), (6.8, 31.6), (-6.2, 14), (5.8, 13.6)):
            k.disc((ox + a, b), 0.8, st * 0.6)
        k.poly([(ox + 1, 31.4), (ox + 3.6, 28.0), (ox + 1, 24.6), (ox - 1.6, 28.0)], c["emblem"])
        u = t - self.t_touch
        if u > 0:
            x, y = self.print
            hot = np.array([255, 246, 214], np.float32) * (0.86 + 0.14 * math.sin(t * 2.2))
            if u < 2.6:  # a ring of light runs over the steel
                r = 3 + 13 * _ease(u / 2.6)
                pts = [(x + r * math.cos(q), y + r * math.sin(q)) for q in np.linspace(0, 6.3, 40)]
                pts = [p for p in pts if abs(p[0] - ox) < 8.2 - max(0, 14 - p[1]) * 0.45 and p[1] < 33]
                for p in pts:
                    k.disc(p, 0.75, hot * (1 - u / 3.4))
            k.disc((x, y), 1.6, hot)
            for q in range(5):
                a = 1.35 + (q - 2) * 0.52
                k.path([(x, y), (x + 3.3 * math.cos(a), y + 3.3 * math.sin(a))], 0.85, hot)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        f = self.cam.view(f, cam)
        k.draw(f, t, cam=cam)
        self.blooms.draw(f, t, cam)
        _grass(f, 0, W, fy * z + oy + 7, self.gcol, np.random.default_rng(self.seed + 5), t, 100)
        on = self.glow.there(t)
        kx = float(self.kid.tr["x"].at(t))
        px, py = k.screen(t, self.print)
        lit = _ease((t - self.t_touch) / 0.6)
        dark = np.array([0.30, 0.33, 0.48]) + 0.16 * _ease((t - self.t_gone) / 2.5)
        self._shade(f, cam, dark, [((kx + self.her.x_now(t)) / 2, fy - 26, 126, WARM, 1.9 * on), (px, py, 46, WARM, (0.55 + 0.06 * math.sin(t * 2.2)) * lit)])
        self.glow.show(f, t, cam)
        if lit > 0:
            self.bg._glow(f, px * z + ox, py * z + oy, 11 * z, WARM, 0.42 * lit)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== inside
class _Hall(_Vision):
    """A stone room with a tall window: the mountain and its beacon stand in it."""

    def _room(self, cols, light, win):
        """cols: stone tones, light: 0..1 for every pixel, win: (half width, top, bottom) of the window over the beacon."""
        H, rng = self.H, self.rng
        yy, xx = grid(H)
        self.wx = float(np.clip(self.beacon[0], win[0] + 8, W - win[0] - 9))
        self.wall = masonry(rng, H, cols, light)
        half, top, bot = win
        rim = arch(H, self.wx, top - 7, half + 5, bot + 3)
        self.wall[rim] = np.minimum(self.wall[rim] * 1.25 + 6, 255)
        self.pane = arch(H, self.wx, top, half, bot)
        ledge = (np.abs(xx - self.wx) < half + 7) & (yy >= bot) & (yy < bot + 5)
        self.wall[ledge] = rgb(cols[-1]) * 1.1
        for q in (-1, 1):   # small diamond panes
            self.pane &= ~(((xx - self.wx) * q + (yy - top) * 0.62) % 13 < 1.0)
        self.dy = top + (bot - top) * 0.52 - self.beacon[1]      # the mountain is seen where the window is
        self.seen = (self.wx, self.beacon[1] + self.dy)

    def _outside(self, t, bright=1.5):
        """The wall, with the night in its window."""
        f = self.wall.copy()
        g = self.bg.render(t).astype(np.float32)
        self._burn(g, t)
        g = shift(g, round(self.wx - self.beacon[0]), round(self.dy))
        f[self.pane] = np.minimum(g[self.pane] * bright, 255)
        return f

    def _floor(self, cols, light, floor):
        fl, on = flags(self.rng, self.H, floor, cols, np.clip(light * 0.9 + 0.08, 0, 1))
        self.wall[on] = fl[on]

    def _column(self, x, top, base, cols, half=7):
        """A round pillar, lit from the window's side."""
        yy, xx = grid(self.H)
        side = 1 if self.wx > x else -1
        u = (xx - x) / half
        v = 0.5 + side * u * 0.42 + (bayer(self.H, W) - 0.5) * 0.22
        shaft = (np.abs(u) < 1) & (yy >= top) & (yy < base)
        cap = ((np.abs(u) < 1.45) & ((yy - top < 6) & (yy >= top) | (base - yy < 7) & (yy < base))) | ((np.abs(u) < 1.2) & (np.abs(yy - top - 8) < 2.4))
        c = np.stack([rgb(q) for q in cols])[np.clip((v * len(cols)).astype(int), 0, len(cols) - 1)]
        m = shaft | cap
        self.wall[m] = (c * np.where(cap, 1.18, np.where((yy - top) % 44 < 1, 0.7, 1.0))[..., None])[m]


# =========================================================================== tomb
class Tomb(_Hall):
    level, K = 0.845, 1.06

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d, T = self._begin(seed, height, season, dur)
        self._oath(-d)
        fy, K, rng = self.fy, self.K, self.rng
        self.flare = T(12.6)
        yy, xx = grid(height)
        x = self.x = W / 2 - d * 26
        end = self.end = x + d * 17 * K                       # the end of the stone, where he kneels
        cols = ["#0e1220", "#182034", "#26324c", "#3a4a68", "#566a8a"]
        light = np.clip(0.46 - np.abs(xx - W / 2) / 420 - np.abs(yy - 200) / 900, 0, 1)
        self._room(cols, light, (15, 196, 262))
        self._column(W / 2 + d * 88, 60, fy - 4, cols)
        self._column(end + d * 24, 60, fy - 6, cols, 5)
        self._floor(cols, light, fy - 9)
        # the moonbeam: from high up on his side down to the stone
        a, b = np.array([W / 2 - d * 96, 6.0]), np.array([end + d * 26, fy - 30.0])
        n = (b - a) / np.hypot(*(b - a))
        along = (xx - a[0]) * n[0] + (yy - a[1]) * n[1]
        off = np.abs((xx - a[0]) * -n[1] + (yy - a[1]) * n[0]) / (15 + along * 0.105)
        self.beam = np.clip(1.25 - off, 0, 1) ** 1.1 * np.clip((fy + 6 - yy) / 10, 0, 1) * (0.75 + 0.35 * np.sin(off * 9 + 1) * 0.5)
        self.motes = [(rng.uniform(0, W), rng.uniform(0, fy), rng.uniform(0, 6.3), rng.uniform(2, 5)) for _ in range(150)]
        self._stone(cols, end, d)
        k = self.k = self._knight(x - d * 40, d, sword=True, lean=0.10, head=0.36, hand=(5.0, -21.0), sang=-1.0, off=(6.0, -9.0), stance=5.0)
        k.rim, k.light = rgb("#cfeaff"), (0.7 * d, -0.6)
        k.to(0.2, T(1.9), "s", x=x)
        self.t_lay = T(3.3)
        k.to(T(2.0), T(3.0), "s", crouch=19.5, lean=0.30, fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5), hand=(6.0, -30.0), sang=-0.12)
        k.sword_until = self.t_lay                                                            # he lays it on the floor
        k.to(self.t_lay + 0.1, T(4.6), "s", crouch=22.5, lean=0.60, hipx=-2.0, head=0.62, hand=(12.0, -7.0), off=(17.0, -4.0))
        self.t_come, self.t_here = T(4.4), T(6.8)
        self.t_go, self.t_gone = T(12.8), T(15.4)
        k.to(T(8.0), T(9.2), "s", shake=0.45)
        k.to(T(10.2), T(11.0), "s", shake=0.0)
        k.to(self.t_gone + 0.3, self.t_gone + 1.7, "s", head=0.0, lean=0.30, crouch=19.5, hand=(15.0, -12.0), off=(15.0, -13.0))  # he lifts his head: only stone
        k.bake(dur)
        her = self.her = Light(fy + 1, -d, K * 0.97, forms=("seat", "seat"), x=end + d * 15 * K, hips=28.5, lean=0.10, head=0.34, hand=(9.0, -14.0), off=(11.0, -15.0), wind=-0.25 * d, seed=0.7)
        lo, hi = self._helm(k, T(8.0), 3.0, 7.6), self._helm(k, T(8.0), -4.5, 6.6)
        h = lambda p: her.reach(T(8.0), *p)  # noqa: E731
        her.to(self.t_here, self.t_here + 1.1, "s", hand=h(lo), head=0.46)
        q = self.t_here + 1.2
        while q + 1.7 < self.t_go + 0.4:   # slowly, over and over
            her.to(q, q + 0.95, "s", hand=h(hi))
            her.to(q + 1.05, q + 1.7, "s", hand=h(lo))
            q += 1.75
        her.bake(dur)
        self.glow = Glow(seed, height, lambda f, t, cam: her.draw(f, t, cam=cam, shadow=False), low="#6aa6cc", high="#f4fbff", halo="#8cc8ee", grains=700)
        self.glow.turn(self.t_come, self.t_here, way=(-n[0] * 14, -n[1] * 14), gather=True, first=(0.0, -1.0), life=2.8)
        self.glow.turn(self.t_go, self.t_gone, way=(-n[0] * 17, -n[1] * 17), first=(0.0, 1.0), life=3.4)
        self.petals = [(T(5) + i * 0.55 + rng.uniform(0, 0.3), end + d * rng.uniform(4, 62), rng.uniform(0, 6.3), rng.uniform(13, 18)) for i in range(int((dur - T(5)) / 0.55))]
        self.cam.to(T(2.6), T(4.8), 1.36, end + d * 2, fy - 36)
        self.cam.to(T(7.2), T(9.4), 1.6, end + d * 2, fy - 40)
        self.cam.to(self.t_gone - 0.4, self.t_gone + 2.0, 1.0)
        self.events += [(self.t_lay, "plate"), (self.t_lay + 0.03, "stick"), (T(2.8), "thud"), (T(4.5), "sigh"), (T(4.9), "chime"), (T(7.2), "heart", T(5.0)), (T(6), "breathslow", T(6)),
                        (T(8.4), "gasp"), (self.t_go + 0.3, "chime"), (self.t_gone + 0.9, "sigh"), (self.t_come, "hush"), (None, "wind"), (T(1.1), "drip"), (T(15.8), "drip")]
        self.events += [(tt, "step") for tt, _ in k.steps if tt < T(2.0)]
        self.focus = (int(x), fy - 34)

    def _stone(self, cols, end, d):
        """The tomb: a plain slab on a carved base, roses on it."""
        H, fy, rng = self.H, self.fy, self.rng
        yy, xx = grid(H)
        u, top = (xx - end) * d, fy - 26 * self.K
        img = masonry(rng, H, cols, np.full((H, W), 0.62), 60, 90)
        body = (u > 4) & (u < 92) & (yy >= top + 6) & (yy < fy - 3)
        slab = (u > 0) & (u < 96) & (yy >= top) & (yy < top + 6)
        foot = (u > 0) & (u < 96) & (yy >= fy - 5) & (yy < fy + 2)
        img[slab | foot] = np.minimum(img[slab | foot] * 1.35 + 8, 255)
        img[slab & (yy < top + 1.5)] = rgb("#a8c0dc")
        for c in range(5):   # small blind arches along the side
            w = arch(H, end + d * (14 + c * 17), top + 9, 6, fy - 6)
            img[w] *= 0.5
        self.tomb = body | slab | foot
        self.tomb_img = img
        self.roses = [(end + d * (52 + q * 6.5 + rng.uniform(-1, 1)), top - 1.5 - (q % 2) * 1.6) for q in range(4)]

    def _flower(self, f, cam, lit):
        z, ox, oy = cam
        for i, (x, y) in enumerate(self.roses):
            X, Y = x * z + ox, y * z + oy
            for q in range(int(13 * z)):
                _px(f, X + self.d * q, Y + 1.5 * z + math.sin(q * 0.3 + i) * 0.8, rgb("#2c4a38") * lit)
            r = 2.3 * z
            for dy in range(-int(r) - 1, int(r) + 2):
                for dx in range(-int(r) - 1, int(r) + 2):
                    q = math.hypot(dx, dy)
                    if q <= r:
                        _px(f, X + dx, Y + dy, rgb("#e0304a" if (dx - dy) < 0.4 * z else "#98182e") * (0.72 if 0.42 < q / r < 0.66 else 1.0) * lit)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        k, d, fy = self.k, self.d, self.fy
        f = self._outside(t)
        f[self.tomb] = self.tomb_img[self.tomb]
        f = self.cam.view(f, cam)
        self._flower(f, cam, 1.35)
        if t >= self.t_lay:
            a = 0.02 if d > 0 else math.pi - 0.02
            loose(f, [((self.x - d * 12) * z + ox, (fy + 7) * z + oy, self.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c))], rim=k.rim)
        k.draw(f, t, cam=cam)
        on = self.glow.there(t)
        hx, hy = self.her.screen(t, (0, 40))
        moon = 0.75 + 0.35 * min(_ease((t - self.t_come + 1) / 2), 1 - 0.8 * _ease((t - self.t_gone) / 2.4))
        lights = [(hx, hy + 6, 96, COLD, 1.45 * on), (self.end + d * 24, fy - 30, 74, rgb("#b8d4f4"), 1.0 * moon)]
        him = np.full_like(f, -1.0)
        k.draw(him, t, cam=cam, shadow=False)
        m = him.min(-1) >= 0
        dark = np.array([0.50, 0.56, 0.72])
        raw = f.copy()
        self._shade(f, cam, dark, lights)
        # the beam hangs in the dusty air
        yy, xx, by = blocks(f)
        b = self.beam[np.clip((yy - oy) / z, 0, self.H - 1).astype(int), np.clip((xx - ox) / z, 0, W - 1).astype(int)]
        b = np.floor(b * 8 * moon + by) / 8
        f += b[..., None] * np.array([38, 56, 84], np.float32)
        mo = np.array([((x + math.sin(t * 0.3 + p) * 8) % W, (y + t * sp * 0.8) % fy, 0.3 + 0.4 * math.sin(t * 1.7 + p)) for x, y, p, sp in self.motes])
        w = self.beam[mo[:, 1].astype(int), mo[:, 0].astype(int)]
        dots(f, mo[:, 0] * z + ox, mo[:, 1] * z + oy, np.array([214, 236, 255], np.float32), np.clip(mo[:, 2] * w * 1.4, 0, 0.8))
        for t0, px, ph, sp in self.petals:
            u = t - t0
            y = 150 + u * sp
            if u > 0 and y < fy - 26 * self.K - 1 or u > 0:
                y = min(y, fy - 26 * self.K - 1)
                x = px + math.sin(min(u, (fy - 182) / sp) * 1.5 + ph) * 7
                for q in ((0, 0), (1, 0)):
                    _px(f, x * z + ox + q[0], y * z + oy, rgb("#d83a52"), min(u * 2, 1) * 0.95)
        self.glow.show(f, t, cam, 0.92)
        # his head and arms lie on her lap
        self._shade(raw, cam, dark, lights)
        f[m] = raw[m]
        g, m = self._arm_over(f, self.her, t, cam)
        if on > 0.9:
            v = np.clip((g[m].mean(-1, keepdims=True) / 255 - 0.2) / 0.6, 0, 1)
            f[m] = rgb("#6aa6cc") * (1 - v) + rgb("#f4fbff") * v
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== solace
class Hooded(Lady):
    """The princess in a plain hooded cloak: she has been waiting up, and nobody was to know."""

    def _paint(self, k, j, t):
        super()._paint(k, j, t)
        ck, gold = rgb("#3e5c46") * np.maximum(self.c["sash"] / SASH, 0.6), self.c["trim"]
        up = lambda m: np.minimum(ck * m, 255)  # noqa: E731
        ha, o = j["ha"], j["hc"]
        ca, sa = math.cos(ha), math.sin(ha)
        H = lambda a, b: (o[0] + ca * a + sa * b, o[1] - sa * a + ca * b)  # noqa: E731
        T = lambda a, b: (j["hip"][0] + j["fw"][0] * a + j["up"][0] * b, j["hip"][1] + j["fw"][1] * a + j["up"][1] * b)  # noqa: E731
        m = j["hem"]
        out = [T(1.6, 20.2), T(-4.4, 18.6), T(-6.6, 9), T(-6.8, 0), (-9.8 + m * .3, 18), (-14 + m * .7, 7), (-19 + m, 1.0)]
        inn = [T(3.0, 18.2), T(0.2, 14), T(-1.6, 8), T(-1.8, 0), (-2.4 + m * .2, 18), (-3.6 + m * .5, 7), (-5.2 + m * .8, 1.0)]
        at = lambda u: [(a[0] * (1 - u) + b[0] * u, a[1] * (1 - u) + b[1] * u) for a, b in zip(out, inn)]  # noqa: E731
        for a, b, q in ((0, .2, .74), (.2, .38, 1.1), (.38, .55, .82), (.55, .74, 1.24), (.74, 1, .92)):
            k.poly(at(a) + at(b)[::-1], up(q))
        k.path(at(1.0), 0.8, gold)
        k.path([(at(0)[-1][0] * (1 - u) + at(1)[-1][0] * u, 1.6) for u in (0, 0.5, 1)], 0.8, gold * 0.9)
        # the hood, over her plait and down to the shoulders, with her face and a little hair showing
        k.poly([H(3.6, 5.0), H(1.0, 7.1), H(-3.0, 6.9), H(-6.6, 3.4), H(-7.4, -1.6), H(-6.4, -5.4), T(-4.6, 18.2), T(-0.8, 16.6), T(2.8, 17.8), H(0.0, -5.4), H(-1.5, -2.6),
                H(-1.0, 1.0), H(0.8, 3.4), H(3.3, 3.9)], up(0.92))
        k.poly([H(0.6, 6.5), H(-3.0, 6.3), H(-5.8, 2.8), H(-6.2, -1.6), H(-4.4, -0.8), H(-3.4, 2.6), H(-1.2, 4.9)], up(1.2))
        k.path([H(-2.4, 3.6), H(-4.0, -0.6), H(-4.0, -4.4), T(-3.0, 18.0)], 0.8, up(0.6))
        k.path([H(3.5, 4.5), H(0.9, 3.5), H(-0.9, 1.0), H(-1.4, -2.5), H(0.1, -5.3), T(2.9, 17.6)], 0.75, gold)
        k.disc(T(3.0, 17.4), 1.1, gold)
        k.disc(T(3.0, 17.4), 0.6, self.c["sash"])
        self._arm(k, j)


class Solace(_Hall):
    level, K = 0.845, 1.06

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        d, T = self._begin(seed, height, season, dur, sound="rest")
        self._oath(-d)
        fy, K, rng = self.fy, self.K, self.rng
        self.tint = np.array([0.92, 0.84, 0.76], np.float32)
        self.flare = T(11.0)
        yy, xx = grid(height)
        cols = ["#1a181c", "#302b2f", "#494145", "#675c5a", "#8a7a6a"]
        x = self.x = W / 2 - d * 20
        light = np.clip(0.55 - np.abs(xx - W / 2 - d * 50) / 300 - np.abs(yy - 236) / 420, 0, 1)
        self._room(cols, light, (15, 192, 258))
        self._column(W / 2 + d * 14, 40, fy - 7, cols, 6)
        self._floor(cols, light, fy - 9)
        self.candles = [(W / 2 + d * 88, fy - 50 * K, 1.0), (W / 2 + d * 97, fy - 46 * K, 0.7)]
        self._furnish(d, cols)
        far = W / 2 - d * (W / 2 + 26)
        w = self._cast([(0, d), (T(14.0), -d)], x=far, stance=4.5, lean=0.20, head=0.28, crouch=4.0, hand=(5.0, -20.0), off=(4.0, -9.0), puff=2.2)
        a, b = w
        for k in w:
            k.rim, k.light = rgb("#ffd08c"), (0.7 * (1 if k is a else -1) * d, -0.6)
        a.wounds += [(-6.0, (0.6, 7.0), 0.9)]
        b.wounds += [(-6.0, (0.6, 7.0), 0.9)]
        a.to(0.1, T(3.4), "l", x=x)
        self.t_down = T(3.7)
        a.to(self.t_down, self.t_down + 0.75, "i", crouch=19.5, lean=0.30, fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5), hand=(9.0, -16.0), off=(8.0, -14.0), head=0.40)
        hx = x + d * 28 * K
        her = self.her = Hooded(fy + 1, -d, K * 0.97, tint=self.tint, rim="#ffd8a0", wind=-0.08 * d, robe=ROBES[seed % 3], seed=1.4, x=hx + d * 20, hand=(4.0, -13.0), off=(5.0, -13.0), head=0.06)
        her.ribbon_until = -1.0
        her.to(T(2.2), T(3.6), "s", x=hx, hand=(10.0, -6.0), off=(9.0, -8.0))                         # she comes to meet him
        a.to(self.t_down + 0.9, self.t_down + 2.0, "s", lean=0.52, head=0.55, hand=(22.0, -9.0), off=(23.0, -4.0), crouch=21.5)
        self.t_hold = self.t_down + 2.1
        w[0].bake(dur)
        top, back = self._helm(a, self.t_hold + 1, 0.5, 8.0), self._helm(a, self.t_hold + 1, -6.5, 4.0)
        her.to(self.t_down + 1.1, self.t_hold, "s", lean=0.17, head=0.50)
        h = lambda p: her.reach(self.t_hold, *p)  # noqa: E731
        her.to(self.t_down + 1.0, self.t_hold, "s", hand=h(top), off=h(self._helm(a, self.t_hold + 1, -4.0, -3.0)))
        q = self.t_hold + 0.3
        while q + 2.0 < self.flare + 0.6:   # her hand goes over the helmet, back and again
            her.to(q, q + 1.0, "s", hand=h(back))
            her.to(q + 1.1, q + 1.9, "s", hand=h(top))
            q += 2.0
        a.to(self.t_hold, self.t_hold + 3.5, "s", puff=1.2)
        a.to(self.t_hold + 0.8, self.t_hold + 1.4, "s", shake=0.5)
        a.to(self.t_hold + 2.6, self.t_hold + 3.4, "s", shake=0.0)
        # the beacon, in the window behind him
        her.to(self.flare + 0.4, self.flare + 1.1, "s", head=0.02, lean=0.06)
        a.to(self.flare + 0.7, self.flare + 1.5, "s", head=-0.30, lean=0.22)                             # he looks up at her
        her.to(self.flare + 1.1, self.flare + 1.9, "s", head=0.40, hand=h((hx - d * 15 * K, fy - 45 * K)))
        up = self.flare + 1.9
        a.to(up, up + 0.8, "s", crouch=3.0, lean=0.10, fw=0.0, hand=(12.0, -7.0), off=(4.0, -20.0), head=0.10, stance=4.0)
        her.to(up, up + 0.9, "s", lean=0.0, head=-0.14, hand=(14.0, -5.0), off=(5.0, -12.0))                # their hands, a moment
        b.to(0, 0.01, "l", x=x, lean=0.06, head=0.10, crouch=1.5, hand=(3.0, -21.0), off=(2.0, -22.0), puff=1.2)
        t0 = T(14.0)
        b.to(t0 + 0.35, t0 + 0.35 + (W / 2 + 34) / 27, "l", x=far - d * 14)
        her.to(t0 + 0.2, t0 + 1.2, "s", hand=(19.0, -1.0), lean=0.10)
        her.to(t0 + 1.9, t0 + 3.0, "s", hand=(3.0, -8.0), off=(5.0, -9.0), lean=0.0, head=0.34, eye=0.0)
        for i, (s0, k) in enumerate(self.acts):
            k.bake(dur)
            end = self.acts[i + 1][0] if i + 1 < len(self.acts) else dur
            self.events += [(tt, "step") for tt, _ in k.steps if s0 <= tt < end]
        her.bake(dur)
        self.cam.to(T(3.0), T(5.2), 1.42, x + d * 14, fy - 36)
        self.cam.to(self.t_hold + 0.4, self.t_hold + 2.6, 1.62, x + d * 16, fy - 42)
        self.cam.to(self.flare - 0.2, self.flare + 1.6, 1.30, x + d * 4, fy - 44)
        self.cam.to(T(14.2), T(16.2), 1.0)
        self.events += [(0.3, "breath", 3.4), (self.t_down + 0.65, "thud"), (self.t_down + 1.5, "cloth"), (self.t_hold + 0.5, "sigh"), (self.t_hold + 0.6, "heart", 4.2),
                        (self.t_hold + 1.6, "breathslow", 5.0), (up + 0.2, "plate"), (up + 0.9, "sigh"), (None, "crackle"), (None, "wind")]
        self.focus = (int(x), fy - 36)

    def _furnish(self, d, cols):
        """A bed with books left open on it, a rug, a tall candle stand."""
        H, fy, K, rng = self.H, self.fy, self.K, self.rng
        yy, xx = grid(H)
        b, n = bayer(H, W), noise(rng, W, H, 14, 6, 3)
        u = (xx - W / 2) * d
        img = self.wall
        top = fy - 21 * K
        wood = np.stack([rgb(c) for c in ("#2a1a14", "#44291c", "#62402a")])
        grain = np.clip(((n - 0.5) * 1.6 + 0.5 + (b - 0.5) * 0.3) * 3, 0, 2).astype(int)
        sheet = np.stack([rgb(c) for c in ("#5a5668", "#837c86", "#aca29c", "#cfc4b2")])
        fold = np.clip(((n - 0.5) * 1.1 + 0.66 + 0.16 * np.sin(u * 0.42 + n * 5) - (yy - top) / 50 + (b - 0.5) * 0.3) * 4, 0, 3).astype(int)
        mattress = (u > 40) & (yy >= top + (n - 0.5) * 2.4 - 2) & (yy < fy - 9 + np.sin(u * 0.3) * 1.5)
        throw = mattress & (u < 76 + (n - 0.5) * 5) & (yy < fy - 11 + np.sin(u * 0.3) * 1.5)
        frame = (u > 38) & (yy >= fy - 12) & (yy < fy - 4) & ~mattress
        post = (np.abs(u - 40) < 3.2) & (yy >= top - 16) & (yy < fy)
        knob = np.hypot(u - 40, yy - top + 18) < 4.4
        img[mattress] = sheet[fold][mattress]
        img[throw] = np.stack([rgb(c) for c in ("#26343c", "#38505a", "#4c6a74", "#66868e")])[fold][throw]
        for m in (frame, post, knob):
            img[m] = wood[grain][m]
        img[post & (u < 38.6)] *= 1.35
        pil = (np.hypot((u - 92) / 17, (yy - top + 5) / 7) < 1)
        img[pil] = sheet[np.clip(fold + 1, 0, 3)][pil]
        for bx, by, c in ((54, 3.5, "#7a2c30"), (69, 3.0, "#3c5a4a")):   # books
            for q in range(-8, 9):
                y = top - by - 2.6 * (1 - abs(q) / 9) ** 0.5
                for r in range(4):
                    X, Y = int(W / 2 + d * (bx + q)), int(y + r)
                    if 0 <= X < W:
                        img[Y, X] = rgb(c) if r == 3 else rgb("#e6dcc0") * (0.72 if abs(q) < 1 or r == 1 and q % 2 else 1.0)
        rug = (yy > fy + 3) & (yy < fy + 27) & (np.abs(u - 2) < 74 + (yy - fy) * 0.5)
        v = np.abs(((u - 2) / (1 + np.maximum(yy - fy, 0) / 90)) % 24 - 12) / 12 + np.abs((yy - fy - 15) / 6)
        pat = np.stack([rgb(c) for c in ("#54202a", "#7c3034", "#b06a44")])[np.where(np.abs(v - 0.9) < 0.18, 2, np.where(v < 0.7, 1, 0))]
        img[rug] = (pat * (0.86 + 0.24 * n[..., None]))[rug]
        edge = rug & ((yy < fy + 5.5) | (yy > fy + 24.5) | (np.abs(u - 2) > 71 + (yy - fy) * 0.5))
        img[edge] = rgb("#c08850") * 0.8
        for x, y, s in self.candles:
            for q in range(int(fy - 6 - y)):
                X, Y = int(x), int(y + q)
                w = 2 if q < 9 else 1 if q > 13 else 4 if q == 12 else 1
                for o in range(-w, w + 1):
                    if 0 <= X + o < W and w != 1 or o in (0, 1) and 0 <= X + o < W:
                        img[Y, X + o] = rgb("#e8dcc0") * (1 - 0.1 * abs(o)) if q < 9 else rgb("#4a3a28") * (1.4 if o == 0 else 1)

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        d, fy, her, him = self.d, self.fy, self.her, self._him(t)
        f = self.cam.view(self._outside(t, 1.7), cam)
        self._sheath(f, t, cam)
        held = self.t_down + 0.9 < t < self.flare + 2.2
        if held:
            her.draw(f, t, cam=cam)
            him.draw(f, t, cam=cam)
            her.draw(f, t, cam=cam, arm=True)
        else:
            him.draw(f, t, cam=cam)
            her.draw(f, t, cam=cam)
        fl = 0.92 + 0.05 * math.sin(t * 9) + 0.04 * math.sin(t * 23 + 1)
        call = _ease((t - self.flare) / 1.2) * (1 - 0.5 * _ease((t - self.flare - 4) / 3))
        cx, cy, _ = self.candles[0]
        self._shade(f, cam, (0.52, 0.48, 0.56), [(cx, cy, 200, WARM, 1.5 * fl), (self.wx, self.seen[1] + 40, 105, rgb("#ff9c50"), 0.75 * call), (self.wx, self.seen[1] + 30, 80, rgb("#8fb0f0"), 0.35)])
        for x, y, s in self.candles:
            X, Y = x * z + ox, y * z + oy
            self.bg._glow(f, X, Y - 4 * z, 30 * z * s, rgb("#ffb050"), 0.55 * fl)
            for col, w, h in (("#f08a2c", 1.7, 7), ("#ffe49a", 1.0, 5)):
                hh = h * z * s * (0.9 + 0.14 * math.sin(t * 13 + x))
                for q in range(int(hh)):
                    half = w * z * s * math.sin(math.pi * min((q + 1) / (hh + 1) * 0.8 + 0.2, 1)) ** 0.8
                    for o in range(int(round(-half)), int(round(half)) + 1):
                        _px(f, X + o + math.sin(t * 6 + x) * q / hh, Y - q, rgb(col))
        return np.clip(f, 0, 255).astype(np.uint8)


__all__ = ["Embrace", "Mist", "Shield", "Tomb", "Solace"]
