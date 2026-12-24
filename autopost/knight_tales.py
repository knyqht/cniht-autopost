"""The knight on his own, away from the fighting (same interface as art.Scene: render(t) -> uint8 frame).

  Stream     wounded, his blade still dripping, he wades into a stream, falls back into it and sinks.
  Farewell   he slides down against a tree and his cat climbs into his lap; he strokes it until his hand stops.
  LapCat     the same tree and the same cat on a good day: nobody is hurt.
  Fishing    he sits on the bank with a rod, legs over the water; the fish wins.
  Campfire   he warms his hands at a fire under the stars and drinks from his mug.
"""
from __future__ import annotations

import math

import numpy as np

from .art import W, bayer, noise, rgb
from .knight import BLOOD, LOOKS, Knight, ell, loose, sword
from .knight_scenes import GRIM, PAIN, RIM, _field, _grass
from .realms import World, _line, _px
from .stagecraft import Blood, Camera

FURS = [("#d08a44", "#9a5c2a"), ("#9a9aa4", "#666670"), ("#d8c8b0", "#a89478")]  # ones that show against black armour


# =========================================================================== the cat
class _Cat:
    """Draws a cat into somebody else's ink. (x, y) is the ground under its middle, face = -1 or 1."""

    def __init__(self, ink, x, y, col, s=1.0, face=1):
        self.k, self.s, self.c, self.d = ink, s, col[0], col[1]
        self.p = lambda q: (x + q[0] * s * face, y + q[1] * s)

    def limb(self, a, b, ra, rb, dark=False):
        self.k.limb(self.p(a), self.p(b), ra * self.s, rb * self.s, self.d if dark else self.c)

    def tail(self, pts):
        self.k.taper([self.p(q) for q in pts], 2.6 * self.s, 1.5 * self.s, self.d)

    def head(self, x, y, eye=1.0, tilt=0.0):
        k, p, s = self.k, self.p, self.s
        for e in (-2.0, 1.7):
            k.poly([p((x + e - 1.5, y + 1.8)), p((x + e - 0.3 - tilt, y + 6.0)), p((x + e + 1.5, y + 2.2))], self.c * 0.86)
        k.disc(p((x, y)), 3.9 * s, self.c * 0.9)
        k.disc(p((x + 0.3, y + 0.4)), 3.2 * s, self.c)
        k.disc(p((x + 2.7, y - 1.1)), 1.7 * s, np.minimum(self.c * 1.25 + 14, 255))
        k.disc(p((x + 4.1, y - 0.6)), 0.6 * s, rgb("#c87878"))
        if eye > 0.4:
            k.disc(p((x + 1.7, y + 0.8)), 0.95 * s, rgb("#d8e070"))
            k.disc(p((x + 2.0, y + 0.8)), 0.5 * s, rgb("#16141a"))
        else:
            k.path([p((x + 0.8, y + 0.7)), p((x + 1.8, y + 0.3)), p((x + 2.8, y + 0.8))], 0.6 * s, self.d * 0.5)

    def walk(self, ph, lift=0.0):
        self.tail([(-8, 9), (-12, 12 + math.sin(ph) * 0.8), (-14, 17), (-12.5, 21)])
        for i, (hx, a) in enumerate(((-6, 0), (5, math.pi), (-5, math.pi), (6, 0))):
            sw = math.sin(ph + a) * 3.0 * (1 - lift)
            self.limb((hx, 7), (hx + sw + lift * (6 if hx > 0 else -6), max(0.8, math.cos(ph + a) * 1.6) + lift * 1.5), 1.9, 1.2, dark=i < 2)
        self.limb((-6, 8.8), (6, 9.2), 3.9, 3.7)
        self.head(10.5, 13.2)

    def sit(self, t, look=0.0):
        self.tail([(-3, 1.5), (-8, 1.2), (-11, 2.4 + math.sin(t * 2) * 0.8)])
        self.limb((-2.5, 4.2), (1.8, 10), 4.6, 3.1)
        self.limb((2.6, 9), (3.4, 1.0), 1.7, 1.2)
        self.head(3.6, 14.4 + look, tilt=look * 0.3)

    def curl(self, t, up=0.0, eye=0.0, br=1.0):
        b, k, p, s = 0.35 * math.sin(t * 2.0) * br, self.k, self.p, self.s
        for q, r in ((-4.6, 4.9), (-1.0, 5.3 + b), (2.6, 4.6 + b)):  # a round back
            k.disc(p((q, 4.6)), r * s, self.d)
        for q, r in ((-4.6, 4.2), (-1.0, 4.6 + b), (2.6, 3.9 + b)):
            k.disc(p((q, 5.0)), r * s, self.c)
        for q in (-3.4, -0.6, 2.2):
            k.path([p((q, 9.0 + b)), p((q - 0.7, 6.8))], 0.9 * s, self.d)
        k.disc(p((-5.4, 4.0)), 3.0 * s, np.minimum(self.c * 1.08, 255))
        self.tail([(-8, 3.4), (-8.6, 1.2), (-4, 0.4), (1.5, 0.6 + math.sin(t * 1.3) * 0.3)])
        self.head(6.6 + up * 1.2, 5.6 + up * 6.4, eye=eye, tilt=up * 0.6)


# =========================================================================== water you can see into
class _Water:
    """A stream cut open like an aquarium: a bank on the left, the bed below, the surface at y = top."""

    def __init__(self, rng, H, fy, edge, slope, depth, tint, shelf=999.0):
        # the bank slopes down as far as the shelf, then drops away
        self.H, self.fy, self.top, self.edge, self.slope, self.depth, self.shelf = H, fy, fy + 5, edge, slope, depth, shelf
        self.tex = noise(rng, W, H, 26, 40, 3)
        t = np.asarray(tint, np.float32)
        self.soil, self.deep, self.pale = rgb("#6a4e36") * t, rgb("#143c50") * t, rgb("#4e9aa4") * t
        self.lip = rgb("#cfeef0") * np.maximum(t, 0.6)
        self.weeds = [(rng.uniform(edge + slope * min(depth, shelf) + 10, W - 4), rng.uniform(9, 24), rng.uniform(0, 6)) for _ in range(9)]

    def _grid(self, f, cam):
        z, ox, oy = cam
        yy, xx = np.mgrid[0:self.H, 0:W].astype(np.float32)
        x, y = (xx - ox) / z, (yy - oy) / z
        k = self.tex[np.clip(y.astype(int), 0, self.H - 1), np.clip(x.astype(int), 0, W - 1)]
        edge = self.edge + np.clip(y - self.fy, 0, self.shelf) * self.slope + np.clip(y - self.fy - self.shelf, 0, None) * 0.12 + (k - 0.5) * 7
        bed = self.fy + self.depth + (k - 0.5) * 8
        return x, y, k, (y >= self.fy) & ((x < edge) | (y > bed)), (x >= edge) & (y <= bed)

    def ground(self, f, cam, t):
        """The bank and the bed, and the water's own colour, behind him."""
        x, y, k, soil, open_ = self._grid(f, cam)
        b = bayer(self.H, W)
        wet = open_ & (y >= self.top)
        u = np.clip((y - self.top) / self.depth + (b - 0.5) * 0.14, 0, 1)[..., None]
        f[wet] = (self.pale * (1 - u) + self.deep * u)[wet]
        gap = open_ & (y >= self.fy) & (y < self.top)
        f[gap] = f[gap] * 0.55
        deep = soil & (y > self.fy + 5 + (k - 0.5) * 6)
        f[deep] = (self.soil * (0.62 + 0.75 * np.floor(k * 4 + b) / 4)[..., None])[deep]
        z, ox, oy = cam
        for wx, h, ph in self.weeds:
            for q in range(int(h * z)):
                _px(f, (wx + math.sin(t * 1.1 + ph + q / z * 0.16) * q / z * 0.16) * z + ox, (self.fy + self.depth - q / z) * z + oy, rgb("#2e6a4a") * 0.8, 0.8)
        self._g = (x, y, wet)

    def over(self, f, cam, t, stir=0.0, sx=0.0):
        """The water in front of him: it dims and colours what is under, light plays in it, the surface moves."""
        x, y, wet = self._g
        z, ox, oy = cam
        u = np.clip((y - self.top) / self.depth, 0, 1)
        ray = np.clip(np.sin(x * 0.075 + y * 0.045 + t * 0.35) * np.sin(x * 0.031 - t * 0.22 + 1), 0, 1) * (1 - u)
        a = (0.26 + 0.34 * u)[..., None]
        tinted = f * (1 - a) + (self.pale * 0.45 + self.deep * 0.55) * a + (ray * 26)[..., None]
        f[wet] = tinted[wet]
        for q in range(int((self.edge + 2) * z + ox), W):
            if q < 0:
                continue
            wx = (q - ox) / z
            y0 = self.top + math.sin(wx * 0.16 + t * 1.7) * 0.8 + math.sin(wx * 0.05 - t * 1.1) + stir * math.sin(abs(wx - sx) * 0.4 - t * 9) * math.exp(-abs(wx - sx) / 34) * 3
            for r in range(max(int(round(z)), 1)):
                _px(f, q, y0 * z + oy + r, self.lip, 0.85)
            if (int(wx * 0.7 + t * 5) % 11) < 4:
                _px(f, q, (y0 + 3) * z + oy, self.lip, 0.45)


def _bubble(f, x, y, s, cam, a=0.8):
    z, ox, oy = cam
    x, y, r, c = x * z + ox, y * z + oy, max(s * z, 1.0), np.array([222, 244, 246], np.float32)
    for q in range(8):
        _px(f, x + math.cos(q * math.pi / 4) * r, y + math.sin(q * math.pi / 4) * r, c, a)


class _Tale(World):
    """What these scenes share: an open landscape, one knight, a camera, blood if there is any."""
    K, level = 1.25, 0.80

    def _stage(self, seed, height, mood, season, dur, sound="rest"):
        World.__init__(self, seed, height, mood)
        self.season, self.sound, self.dur = season, sound, dur
        self.bg = _field(seed, height, mood, str(self.rng.choice(["castle", "none", "none"])), season)
        self.tint = np.maximum(self.bg.tint, 0.55)
        self.horizon, self.ground_y = self.bg.horizon, self.bg.ground_y
        self.fy = int(height * self.level)
        self.look = int(self.rng.integers(0, len(LOOKS)))
        self.cam, self.blood = Camera(height, 0.70), Blood(self.fy, seed)
        self.gcol = rgb(self.bg.m["ground"][2]) * 0.9
        self.nature = (None, "crickets") if mood in ("night", "dusk") else (None, "birdsong") if season != "winter" else (None, "wind")
        self.fx = ["sparkles"] if mood in ("night", "dusk") else ["motes"]

    def _knight(self, x, d=1, **kw):
        return Knight(self.fy, d, self.look, self.K, tint=self.tint, rim=RIM.get(self.mood), x=x, wind=-0.3 * d, seed=2.2, **kw)


# =========================================================================== stream
class Stream(_Tale):
    level = 0.755

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood, season, dur, "vista")
        fy, K = self.fy, self.K
        self.depth = height - 14 - fy
        self.w = _Water(self.rng, height, fy, 58, 1.3, self.depth, self.tint, shelf=36.0)
        k = self.k = self._knight(-14.0, lean=0.26, head=0.3, crouch=5.0, hand=(4.0, -22.0), sang=-0.95, off=(5.0, -8.0), puff=2.6, **GRIM)
        k.wounds += [(-5.0, (3.6, 13.5), 1.2), (-5.0, (-1.0, 6.0), 0.8)]
        x, t = -14.0, 0.1
        for i, step in enumerate((17, 14, 16, 13)):  # a bad leg: a step, a catch of breath, a step
            k.to(t, t + 0.55, "s", x=x + step, lean=0.34, crouch=7.0)
            k.to(t + 0.55, t + 0.8, "s", lean=0.22, crouch=4.0)
            x, t = x + step, t + 0.8
        self.t_drop = t + 0.7
        k.to(t, t + 0.6, "s", head=0.5, lean=0.12, crouch=3.0)                       # the water, at his feet
        k.to(self.t_drop - 0.2, self.t_drop + 0.1, "o", hand=(8.0, -20.0), sang=-1.45)
        k.sword_until = self.t_drop
        k.to(t + 0.9, t + 1.3, "s", eye=1.0)
        t += 1.6
        for step in (19, 18, 18):  # in he goes
            x += step
            dep = max(0.0, (x - 60) / 1.3)
            k.to(t, t + 0.75, "s", x=x, dy=-dep / K, lean=0.16, head=0.15, hand=(12.0, -10.0), off=(10.0, -8.0))
            self.events += [(t + 0.35, "splash")]
            t += 0.8
        k.to(t, t + 0.9, "s", head=-0.45, lean=-0.10, hand=(10.0, -14.0), off=(9.0, -15.0))  # the sky
        t += 1.15
        self.t_in = t + 0.55
        k.to(t, t + 0.7, "i", lean=-1.44, crouch=31.5, hipx=-3.0, head=-0.95, hand=(4.0, 14.0), off=(-6.0, 12.0), fw=1.0,
             fN=(20.0, 1.0), fF=(24.0, -2.0), dy=(-9.0 / K) - 5.5)
        k.to(t, t + 1.0, "s", x=x + 44)   # one step past the shelf, and there is nothing under him
        x += 44
        self.events += [(self.t_in, "splash"), (self.t_in + 0.02, "splash"), (self.t_in - 0.4, "gasp")]
        k.to(t + 0.8, t + 1.9, "s", hand=(1.0, 8.0), off=(-15.0, 2.0))
        t += 1.7
        self.t_sink = t
        self.t_end = min(dur - 0.8, t + 7.5)
        k.to(t, self.t_end, "s", dy=-(self.depth - 6) / K, x=x + 24)                # and it takes him
        k.to(t + 0.4, t + 1.6, "s", hand=(9.0, 22.0), off=(-2.0, 17.0), fN=(19.0, 7.0), fF=(24.0, 2.0))  # a hand to the light
        k.to(t + 2.2, t + 3.4, "s", puff=0.8)
        k.to(t + 2.8, t + 3.6, "s", eye=0.0)
        k.to(t + 3.2, self.t_end + 0.3, "s", hand=(5.0, 15.0), off=(-10.0, 9.0), puff=0.0)
        k.bake(dur)
        self.cam.to(3.0, 5.0, 1.15, 84, fy - 30)
        self.cam.to(self.t_in - 1.2, self.t_in + 0.8, 1.3, x - 12, fy - 8)
        self.cam.to(self.t_sink + 0.3, self.t_end, 1.6, x + 4, fy + self.depth * 0.62)
        self.blood.blade(k, 0.0, dur, slow=0.03)
        self.blood.drip(0.1, t - 2.5, lambda u: k.body_point(u, (3.6, 8)), 0.3, 0.02)
        self.sx = k.screen(self.t_drop, (float(k.get("hand", self.t_drop)[0]) + 2, 0))[0]
        r = self.rng
        self.bub = [(r.uniform(self.t_in, self.t_in + 0.8) if i < 18 else self.t_sink + 0.4 + (self.t_end - self.t_sink) * r.random() ** 1.5,
                     r.uniform(-7, 7), r.uniform(0.6, 1.9), r.uniform(0, 6)) for i in range(60)]
        self.red = [(self.t_in + i * 0.13, r.uniform(-1, 1), r.uniform(0.6, 1.2), r.uniform(0, 6)) for i in range(int((dur - self.t_in) / 0.13))]
        self.events += [(tt, "step") for tt, _ in k.steps if tt < self.t_drop + 0.8] + \
            [(0.2, "breath", 5.2), (self.t_drop + 0.3, "stick"), (None, "stream"), (self.t_in + 0.25, "under"),
             (self.t_in + 0.4, "bubbles", self.t_end - self.t_in), (self.t_sink, "heart", self.t_end - self.t_sink - 0.5), (self.t_in, "hush")]
        self.focus = (int(x), fy)

    def render(self, t: float = 0.0) -> np.ndarray:
        k, fy = self.k, self.fy
        cam = z, ox, oy = self.cam.at(t)
        f = self.cam.view(self.bg.render(t).astype(np.float32), cam)
        self.w.ground(f, cam, t)
        self.blood.draw(f, t, cam)
        if t >= self.t_drop:  # his sword stays behind, standing in the bank
            u = min((t - self.t_drop) / 0.25, 1)
            a = -math.pi / 2 + 0.12 + 0.08 * math.exp(-(t - self.t_drop) * 4) * math.sin(t * 34)
            loose(f, [(self.sx * z + ox, (fy - (22 + 10 * (1 - u)) * self.K) * z + oy, self.K * z,
                       lambda i: sword(i, (0, 0), a, 1.0, k.c, buried=13.0 * u, blood=0.8))], rim=k.rim)
        k.draw(f, t, cam=cam, shadow=t < self.t_drop + 1.4)
        near = max(0.0, 1 - abs(t - self.t_in - 0.4) / 1.6) if t > self.t_in - 0.1 else 0.25 * (t > self.t_drop + 1.2)
        self.w.over(f, cam, t, near, k.screen(t, (0, 0))[0])
        for t0, dx, s, ph in self.red:  # blood turning to smoke in the water
            u = (t - t0) / 5.0
            if 0 <= u < 1:
                x, y = k.body_point(t0, (3.6, 13.5))
                x, y = x + dx * 9 * u + math.sin(ph + t * 0.8) * 5 * u + 9 * u, max(y - 16 * u, self.w.top + 2)
                n = max(int((1 + 4 * u) * s * z), 1)
                for q in range(n * n):
                    px, py = q % n - n / 2, q // n - n / 2
                    if px * px + py * py < n * n / 3.4:
                        _px(f, x * z + ox + px, y * z + oy + py, BLOOD, 0.30 * (1 - u))
        for t0, dx, s, ph in self.bub:
            if t >= t0:
                x, y = k.screen(t0, (0, 0))[0] - 20 * self.K + dx, k.body_point(t0, (4, 24))[1]
                y -= (t - t0) * (16 + 7 * s)
                if y > self.w.top + 1:
                    _bubble(f, x + math.sin((t - t0) * 4 + ph) * 2.4, y, s, cam)
        if self.t_in <= t < self.t_in + 1.1:  # the splash
            r = np.random.default_rng(self.seed + 3)
            x0 = k.body_point(self.t_in, (0, 12))[0]
            for _ in range(70):
                vx, vy, u = r.normal(0, 34), r.uniform(-105, -20), t - self.t_in - r.uniform(0, 0.12)
                y = self.w.top + vy * u + 125 * u * u
                if u > 0 and y < self.w.top:
                    _px(f, (x0 + r.uniform(-24, 24) + vx * u) * z + ox, y * z + oy, self.w.lip, 0.9)
        if t > self.t_sink:  # the light goes
            f *= 1 - 0.32 * min((t - self.t_sink) / max(self.t_end - self.t_sink, 1), 1)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== the tree and the cat
class Farewell(_Tale):
    level, dying = 0.825, True

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood, season, dur)
        d = self.d = int(self.rng.choice([-1, 1]))
        self.x = x = W / 2 - d * 16
        self._tree(x - d * 25)
        self.fur = [rgb(c) * self.tint for c in FURS[int(self.rng.integers(0, len(FURS)))]]
        bad = self.dying
        up = dict(lean=-0.10, crouch=4.0, head=0.35, off=(5.0, -8.0), hand=(5.0, -22.0), sang=-1.0, puff=2.8, stance=5.0)
        k = self.k = self._knight(x, d, sword=bad, **(up if bad else {**up, "off": (2.0, -23.0), "head": 0.0, "puff": 1.0}))
        k.to(0.5, 2.1, "s", crouch=31.5, hipx=-4.0, lean=-0.20, fw=1.0, fN=(28.0, 0.0), fF=(26.0, 0.0), head=0.25)  # slides down the trunk
        k.to(1.6, 2.3, "s", hand=(12.0, -16.0), sang=0.0)
        if bad:
            k.wounds += [(-6.0, (3.6, 12.5), 1.3)]
            k.sword_until = 2.35
            k.to(2.6, 3.0, "s", **PAIN)
            k.to(3.4, 4.4, "s", head=-0.25, **GRIM)
            self.events += [(0.1, "breath", 5.5), (2.1, "pain")]
        else:
            k.to(3.0, 4.2, "s", head=-0.3, off=(-8.0, -17.0))
            self.events += [(2.6, "sigh"), (3.2, "breathslow", dur - 4)]
        self.events += [(2.05, "thud"), (1.2, "cloth"), (2.3, "plate")]
        # the cat has found him
        self.t_sit, self.t_jump, self.t_lap = 5.6, 6.7, 7.2
        k.to(4.8, 5.5, "s", head=0.22, off=(21.0, -11.0), lean=-0.08)  # a hand held out
        self.events += [(5.0, "meow"), (self.t_lap, "cloth"), (self.t_lap + 0.8, "purr", dur - self.t_lap - (3.2 if bad else 1.4))]
        k.to(6.5, 7.1, "s", off=(-6.0, -17.0) if not bad else (6.0, -9.0), hand=(2.0, -14.0), lean=-0.20)
        t, stop = 7.7, dur - (5.6 if bad else 2.4)
        n = 0
        k.to(7.4, 8.0, "s", head=0.42, eye=0.8)
        while t + 1.2 < stop:  # strokes it, slower and slower
            s = 1.15 + (0.16 * n if bad else 0.05 * n)
            k.to(t, t + s * 0.4, "s", hand=(8.0, -5.5))
            k.to(t + s * 0.4, t + s, "s", hand=(17.0, -7.5))
            t, n = t + s, n + 1
        k.to(t, t + 0.6, "s", hand=(12.0, -8.0))
        self.t_still = stop
        if bad:
            k.to(stop - 0.6, stop + 0.4, "s", head=-0.30, puff=1.6)     # one look at the sky
            k.to(stop + 0.9, stop + 1.4, "s", eye=0.0)
            k.to(stop + 1.4, stop + 2.2, "i", head=0.72, puff=0.0, lean=-0.14)               # and his head sinks
            k.to(stop + 1.5, stop + 2.3, "i", off=(-4.0, -17.0), hand=(13.0, -10.5))
            self.events += [(stop - 2.6, "heart", 4.0), (stop + 1.0, "sigh"), (stop + 2.2, "plate"), (stop + 3.2, "meow"), (stop - 1.0, "hush")]
        else:
            k.to(stop - 0.3, stop + 0.9, "s", head=-0.35, eye=0.0, puff=1.4)
            self.events.append((stop + 0.6, "sigh"))
        k.bake(dur)
        k.hold = self._lap
        self.events += [self.nature]
        self.cam.to(5.6, 8.4, 1.45, x + d * 10, self.fy - 34)
        self.cam.to(max(stop - 1.5, 8.6), stop + 1.8, 1.95, x + d * 4, self.fy - 36)
        if bad:
            self.blood.blade(k, 0.0, 2.2, slow=0.0)
            self.blood.pools.append((3.0, x - d * 2, self.fy + 3, 21))
            self.blood.drip(0.1, 2.0, lambda u: k.body_point(u, (3.6, 8)), 0.3, 0.0)
        self.focus = (int(x), self.fy - 30)

    def _tree(self, cx):
        rng, H = self.rng, self.H
        self.leaf = [self.bg.hx(c) for c in (("#d8803a", "#b05e26", "#f0a050") if self.dying or self.season == "autumn" else ("#4e8a3e", "#386a30", "#7ab452"))]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        b, tex = bayer(H, W), noise(rng, W, H, 60, 16, 3)
        up = np.clip((self.fy - yy) / 150, 0, 1)
        half = 12 - 4 * up + 9 * np.exp(-(self.fy + 3 - yy) / 7.0) + (tex - 0.5) * 3
        off = (xx - cx - np.sin(yy * 0.02) * 4) / half
        self.trunk = (np.abs(off) < 1) & (yy < self.fy + 4) & (yy > self.fy - 190)
        bark = np.stack([rgb(c) for c in ("#3a2a22", "#54402f", "#725a40")]) * self.tint
        q = np.clip((0.5 - off * 0.45 * self.d * -1 + (tex - 0.5) * 1.6 + (b - 0.5) * 0.5) * 3, 0, 2).astype(int)
        self.bark = bark[q]
        n = noise(rng, W, H, 22, 34, 3)
        cy = self.fy - 176
        r = np.hypot((xx - cx) / 104, (yy - cy) / 56) + (n - 0.5) * 0.75
        self.crown = r < 0.92
        v = np.clip(((n - 0.32) * 2.2 + (cy - yy) / 120 + (b - 0.5) * 0.5) * 3, 0, 2).astype(int)
        self.leaves = np.stack([rgb(self.leaf[i]) for i in (1, 0, 2)])[v]
        self.fall = [(rng.uniform(0, W), rng.uniform(0, 210), rng.uniform(9, 17), rng.uniform(0, 6)) for _ in range(16)]

    def _lap(self, ink, j, t):
        if t < self.t_lap:
            return
        c = _Cat(ink, j["hip"][0] + 19, 8.6, self.fur, 1.12, -1)
        u = min((t - self.t_lap) / 0.7, 1)
        if u < 1:
            c.sit(t)
            return
        s = self.t_still
        if not self.dying:
            c.curl(t)
            return
        look = max(0.0, min((t - s - 2.5) / 0.5, 1, (s + 4.6 - t) / 0.6))  # it looks up at him, waits, lies down again
        c.curl(t, look, 1.0 if look > 0.3 else 0.0)

    def render(self, t: float = 0.0) -> np.ndarray:
        k, d, fy = self.k, self.d, self.fy
        cam = z, ox, oy = self.cam.at(t)
        f = self.bg.render(t).astype(np.float32)
        f[self.trunk] = self.bark[self.trunk]
        f[self.crown] = self.leaves[self.crown]
        ell(f, self.x - d * 20, fy + 3, 40, 5, 0.3)
        f = self.cam.view(f, cam)
        self.blood.draw(f, t, cam)
        if self.dying and t >= 2.35:  # his sword, let go, lying in the grass
            a = 0.03 if d > 0 else math.pi - 0.03
            loose(f, [((self.x + d * 34) * z + ox, (fy + 5) * z + oy, self.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c, blood=0.8))], rim=k.rim)
        elif not self.dying:
            a = -math.pi / 2 - 0.1 * d
            loose(f, [((self.x - d * 58) * z + ox, (fy - 26 * self.K) * z + oy, self.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c, buried=11.0))], rim=k.rim)
        k.draw(f, t, cam=cam)
        if 2.6 < t < self.t_lap:  # it comes across the grass, sits, thinks, jumps
            u = min(max((t - 2.6) / (self.t_sit - 2.6), 0), 1)
            far, near = self.x + d * 104, self.x + d * 56
            x, y, jump = far + (near - far) * u, fy + 3.0, 0.0
            if t > self.t_jump:
                jump = (t - self.t_jump) / (self.t_lap - self.t_jump)
                x, y = near + (self.x + d * 12 - near) * jump, y - 13 * jump - 60 * jump * (1 - jump)
            ell(f, x * z + ox, (fy + 3.5) * z + oy, 11 * z, 1.8 * z, 0.35)

            def cat(i):
                c = _Cat(i, 0, 0, self.fur, 1.0, -d)
                if t > self.t_jump:
                    c.walk(0.0, lift=1.0)
                elif u >= 1:
                    c.sit(t, 1.0)
                else:
                    c.walk(x * d * 0.42)
            loose(f, [(x * z + ox, y * z + oy, self.K * z, cat)], rim=k.rim, pad=20)
        if self.dying or self.season == "autumn":
            for i, (x, y, sp, ph) in enumerate(self.fall):
                yy = fy - 200 + (y + t * sp) % 214
                _px(f, (x + math.sin(t * 1.3 + ph) * 8) * z + ox, yy * z + oy, rgb(self.leaf[i % 3]), 0.95)
                _px(f, (x + math.sin(t * 1.3 + ph) * 8) * z + ox + 1, yy * z + oy, rgb(self.leaf[i % 3]), 0.95)
        if self.dying and t > self.t_still:
            f *= 1 - 0.22 * min((t - self.t_still) / 4, 1)
        return np.clip(f, 0, 255).astype(np.uint8)


class LapCat(Farewell):
    dying = False


# =========================================================================== fishing
class Fishing(_Tale):
    level = 0.765

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood, season, dur)
        r, fy = self.rng, self.fy
        self.depth = height - 12 - fy
        self.x = 74.0
        self.w = _Water(r, height, fy, self.x + 11, 0.10, self.depth, self.tint)
        rod = dict(hand=(13.0, -13.0), off=(-9.0, -18.0), lean=-0.12, head=0.12)
        k = self.k = self._knight(self.x, 1, sword=False, crouch=31.5, fw=1.0, fN=(17.0, -13.0), fF=(14.0, -15.0), puff=0.9, **rod)
        for q in np.arange(1.0, dur, 2.6):  # legs swinging over the water
            k.to(q, q + 1.2, "s", fN=(19.0, -12.0), fF=(12.0, -15.0))
            k.to(q + 1.3, q + 2.5, "s", fN=(14.0, -15.0), fF=(17.0, -13.0))
        k.to(1.6, 2.6, "s", head=-0.28)
        k.to(2.8, 3.3, "s", eye=1.0)
        k.to(5.0, 5.8, "s", head=0.12)
        self.bite = b = max(7.5, dur - 8.0)
        k.to(b, b + 0.25, "o", head=0.3, lean=0.05, hand=(17.0, -12.0), off=(12.0, -15.0))
        for i in range(4):  # a tug of war
            k.to(b + 0.4 + i * 0.4, b + 0.6 + i * 0.4, "s", lean=-0.18, hand=(14.0, -7.0))
            k.to(b + 0.6 + i * 0.4, b + 0.8 + i * 0.4, "s", lean=0.10, hand=(19.0, -11.0))
        self.leap = l = b + 2.1
        k.to(l - 0.1, l + 0.3, "o", lean=-0.45, hand=(8.0, 4.0), off=(5.0, 0.0), head=-0.3)  # out it comes, and off the hook
        k.to(l + 1.3, l + 1.8, "s", lean=-0.10, head=0.15)
        k.to(l + 1.9, l + 2.4, "s", eye=0.0, head=-0.2)  # he has to laugh
        for q in range(5):
            k.to(l + 2.4 + q * 0.18, l + 2.49 + q * 0.18, "s", lean=-0.04)
            k.to(l + 2.49 + q * 0.18, l + 2.58 + q * 0.18, "s", lean=-0.12)
        k.to(l + 3.5, l + 4.5, "s", eye=1.0, lean=-0.30, head=-0.3, **{q: rod[q] for q in ("hand", "off")})
        k.bake(dur)
        k.hold = self._rod
        self.float_x = 160.0
        self.fish = [(r.uniform(0, 200), r.uniform(0.3, 0.85), r.choice([-1, 1]) * r.uniform(7, 15), r.uniform(0, 6), str(r.choice(["#e0843c", "#8aa0b0", "#c8b45a"]))) for _ in range(5)]
        self.cam.to(b - 0.5, b + 0.6, 1.3, 116, fy - 14)
        self.cam.to(l + 1.4, l + 2.8, 1.55, self.x + 14, fy - 26)
        self.events += [self.nature, (None, "stream"), (1.4, "sigh"), (b, "splash"), (l, "splash"), (l + 0.95, "splash"), (b + 0.2, "effort")]
        self.focus = (int(self.x), fy)

    def _angle(self, t):
        b, l = self.bite, self.leap
        if t < b:
            return 0.62 + 0.02 * math.sin(t * 1.4)
        if t < l:
            return 0.80 + 0.10 * math.sin((t - b) * 15.7)
        return 0.62 + 0.75 * max(0.0, 1 - max(t - l - 0.7, 0) / 0.9) * min((t - l) / 0.2, 1)

    def _rod(self, ink, j, t):
        x, y = j["hN"]
        a = self._angle(t)
        bend = 0.35 if self.bite < t < self.leap else 0.10
        pts = [(x - 7 * math.cos(a), y - 7 * math.sin(a))]
        for q in range(1, 9):
            an = a - bend * (q / 8) ** 2 * 1.6
            pts.append((pts[-1][0] + 7.2 * math.cos(an), pts[-1][1] + 7.2 * math.sin(an)))
        ink.taper(pts, 1.5, 0.7, rgb("#7a5430"))
        self.tip = pts[-1]

    def render(self, t: float = 0.0) -> np.ndarray:
        k, fy, w = self.k, self.fy, self.w
        cam = z, ox, oy = self.cam.at(t)
        f = self.cam.view(self.bg.render(t).astype(np.float32), cam)
        w.ground(f, cam, t)
        a = -math.pi / 2 + 0.12
        loose(f, [(24 * z + ox, (fy - 26 * self.K) * z + oy, self.K * z, lambda i: sword(i, (0, 0), a, 1.0, k.c, buried=11.0))], rim=k.rim)

        def fish(x, y, ang, col, s=1.0, d=1):
            c = rgb(col) * self.tint

            def go(i):
                P = lambda u, v: (d * (u * math.cos(ang) - v * math.sin(ang)) * s, (u * math.sin(ang) + v * math.cos(ang)) * s)  # noqa: E731
                wag = math.sin(t * 9 + x) * 1.4
                i.poly([P(-5, 0), P(-9.5, 3 + wag), P(-8, wag), P(-9.5, -3 + wag)], c * 0.8)
                i.poly([P(-6, 0), P(-1, 3.1), P(4, 2.4), P(7, 0), P(4, -2.2), P(-1, -2.8)], c)
                i.poly([P(-1, 3), P(1, 4.8), P(2.5, 2.8)], c * 0.8)
                i.disc(P(4.4, 0.7), 0.7, rgb("#16141a"))
            loose(f, [(x * z + ox, y * z + oy, z, go)], pad=0)
        for x, u, sp, ph, col in self.fish:
            lo, hi = w.edge + 18, W + 16
            fish(lo + (x + sp * t) % (hi - lo), w.top + 12 + (self.depth - 24) * u + math.sin(t * 0.8 + ph) * 3, 0.0, col, 1.0, 1 if sp > 0 else -1)
        k.draw(f, t, cam=cam, shadow=False)
        b, l = self.bite, self.leap
        hooked = b - 0.4 < t < l
        fx, fy2 = self.float_x, w.top + math.sin(t * 1.8) * 0.8
        if t > b:
            fx, fy2 = fx + math.sin((t - b) * 7) * 6, w.top + 5
        if hooked:
            fish(fx + 5, w.top + 16 + math.sin(t * 13) * 3, 0.9, "#e0843c", 1.5, -1)
        w.over(f, cam, t, 0.5 if t > b and t < l + 1.4 else 0.0, fx)
        tx, ty = k.screen(t, self.tip)
        if t >= l:  # the line swings free
            u = min((t - l) / 1.6, 1)
            fx, fy2 = fx + (tx + 6 - fx) * min(u * 2, 1), w.top - 34 * math.sin(math.pi * min(u, 0.5)) + 6 * (u - 0.5) * (u > 0.5)
        n = 26
        for q in range(n + 1):  # the line, sagging a little
            u = q / n
            _line(f, *[((tx + (fx - tx) * v) * z + ox if e == 0 else (ty + (fy2 - ty) * v + (0 if hooked else 9) * math.sin(math.pi * v)) * z + oy)
                       for v in (u, min(u + 1 / n, 1)) for e in (0, 1)], np.array([232, 232, 224], np.float32), 0.35)
        for q in range(max(int(3 * z), 2)):
            for g in range(max(int(2 * z), 2)):
                _px(f, fx * z + ox + g, fy2 * z + oy - q, rgb("#d83a30") if q > z else rgb("#f4f0e8"))
        if l <= t < l + 0.95:  # it leaps, looks at him, and is gone
            u = (t - l) / 0.95
            fish(self.float_x + 4 - 26 * u, w.top - 58 * 4 * u * (1 - u) * 0.9, 1.2 - 2.4 * u, "#e0843c", 1.7, -1)
        for t0, x0 in ((l, self.float_x), (l + 0.95, self.float_x - 22)):
            if t0 <= t < t0 + 0.8:
                r = np.random.default_rng(int(t0 * 50))
                for _ in range(36):
                    vx, vy, u = r.normal(0, 22), r.uniform(-75, -15), t - t0
                    y = w.top + vy * u + 125 * u * u
                    if y < w.top:
                        _px(f, (x0 + vx * u) * z + ox, y * z + oy, w.lip, 0.9)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== campfire
class Campfire(_Tale):
    level = 0.82

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood if mood in ("night", "dusk") else "night", season, dur)
        d = self.d = int(self.rng.choice([-1, 1]))
        self.x, self.fire = W / 2 - d * 26, W / 2 + d * 28
        warm = dict(hand=(20.0, -10.0), off=(18.0, -13.0), lean=0.24, head=0.16)
        self.tint = np.maximum(self.tint, 0.62)
        k = self.k = Knight(self.fy, d, self.look, self.K, sword=False, tint=self.tint * np.array([1.12, 0.96, 0.84], np.float32), rim="#ffb060",
                            light=(0.85 * d, -0.35), x=self.x, wind=-0.15 * d, seed=2.2, crouch=20.0, fw=1.0, fN=(17.0, 0.0), fF=(12.0, 0.0),
                            puff=0.9, **warm)
        self._act(k, warm, dur)
        k.bake(dur)
        k.hold = self._mug
        self.fx = ["embers"]
        self.events += [(None, "crackle"), self.nature, (3.0, "breathslow", dur - 4)]
        self.focus = (int(self.fire), self.fy - 6)
        yy, xx = np.mgrid[0:height, 0:W].astype(np.float32)
        self.glow = np.clip(1 - np.hypot(xx - self.fire, (yy - self.fy + 10) * 1.15) / 120, 0, 1) ** 1.7

    def _act(self, k, warm, dur):
        """What he does there: warms his hands, drinks, and looks up in time for a shooting star."""
        for q in np.arange(0.6, 5.4, 0.8):  # rubs his hands at the heat
            k.to(q, q + 0.4, "s", hand=(19.0, -11.5), off=(19.0, -12.0))
            k.to(q + 0.4, q + 0.8, "s", hand=(20.0, -10.0), off=(18.0, -13.0))
        self.sips = []
        for s in ([5.8, 11.6] if dur > 20 else [5.8]):
            k.to(s, s + 0.7, "s", hand=(14.0, -20.0), off=(8.0, -17.0), lean=0.2)
            self.sips.append((s + 0.7, s + 5.0))
            k.to(s + 0.9, s + 1.8, "s", hand=(11.5, 3.0), lean=-0.02, head=-0.05, visor=1.0)
            k.to(s + 1.9, s + 2.3, "s", hand=(11.0, 4.6), head=-0.30, eye=0.0)
            k.to(s + 2.8, s + 3.3, "s", hand=(13.0, -8.0), head=0.1, eye=1.0, visor=0.0)
            k.to(s + 4.4, s + 5.0, "s", hand=(14.0, -20.0), lean=0.2)
            k.to(s + 5.1, s + 5.7, "s", **warm)
            self.events += [(s + 1.9, "sip"), (s + 4.9, "clink"), (s + 3.0, "sigh")]
        self.star = e = dur - 5.0
        k.to(e - 0.4, e + 0.6, "s", lean=-0.16, head=-0.45, hand=(9.0, -20.0), off=(8.0, -20.0), eye=1.0)
        self.cam.to(5.0, 7.4, 1.4, (self.x + self.fire) / 2, self.fy - 30)
        self.cam.to(e - 1.0, e + 0.8, 1.0)

    def _back(self, f, t):
        """Anything more in the distance (Memory adds the beacon)."""

    def _over(self, f, t, cam):
        """Anything more in front."""

    def _mug(self, ink, j, t):
        if any(a <= t < b for a, b in self.sips):
            x, y = j["hN"]
            a = max(0.0, -j["ha"] - 0.05) * 1.8
            ca, sa = math.cos(a), math.sin(a)
            P = lambda u, v: (x + 1.8 + ca * u - sa * v, y + sa * u + ca * v)  # noqa: E731
            ink.poly([P(-2.8, -3.2), P(2.8, -3.2), P(2.8, 3.6), P(-2.8, 3.6)], rgb("#b8a890"))
            ink.poly([P(1.2, -3.2), P(2.8, -3.2), P(2.8, 3.6), P(1.2, 3.6)], rgb("#857660"))

    def render(self, t: float = 0.0) -> np.ndarray:
        k, d, fy = self.k, self.d, self.fy
        cam = z, ox, oy = self.cam.at(t)
        f = self.bg.render(t).astype(np.float32)
        self._back(f, t)
        e = t - self.star - 0.9
        if 0 <= e < 0.9:  # a shooting star, as he looks up
            for q in range(26):
                _px(f, 40 + 130 * e - q * 1.3, 40 + 62 * e - q * 0.62, np.array([255, 252, 235], np.float32), (1 - q / 26) * min(1, (0.9 - e) * 4))
        fl = 0.86 + 0.09 * math.sin(t * 11) + 0.05 * math.sin(t * 27 + 1)
        f = f * (1 + self.glow[..., None] * np.array([1.9, 1.0, 0.3], np.float32) * fl) + self.glow[..., None] * np.array([54, 24, 4], np.float32) * fl
        f = self.cam.view(f, cam)

        def log(i):  # his seat
            i.limb((-13, 6.0), (11, 6.0), 6.4, 6.0, rgb("#6a4a32") * 0.8)
            i.disc((11 * 1.0, 6.0), 5.2, rgb("#a07a52") * 0.8)
            i.disc((11 * 1.0, 6.0), 2.6, rgb("#7c5a3a") * 0.8)
        loose(f, [((self.x - d * 3) * z + ox, fy * z + oy, self.K * z, log),
                  ((self.x - d * 40) * z + ox, (fy - 26 * self.K) * z + oy, self.K * z,
                   lambda i: sword(i, (0, 0), -math.pi / 2 - 0.12 * d, 1.0, k.c, buried=11.0))], rim=k.rim)
        k.draw(f, t, cam=cam)

        def wood(i):
            i.limb((-11, 1.5), (9, 4.5), 2.4, 2.0, rgb("#4a3224"))
            i.limb((11, 1.5), (-8, 5.0), 2.4, 2.0, rgb("#5a3c2a"))
            for q in range(7):
                i.disc((-14 + q * 4.7, 0.2), 2.4, rgb("#5c5a62") * (0.7 + 0.1 * (q % 3)))
        X, Y = self.fire * z + ox, fy * z + oy
        loose(f, [(X, Y + 2, z, wood)])
        for col, wd, ht, a in (("#d8401c", 10, 30, 0.85), ("#f8902c", 7.4, 23, 0.95), ("#ffe07a", 4.2, 14, 1.0)):
            c = rgb(col)
            for q in range(int(-wd * z), int(wd * z) + 1):
                u = q / (wd * z)
                n = 0.62 + 0.38 * math.sin(t * 9 + q / z * 0.9) * math.sin(t * 5.3 - q / z * 0.5 + wd)
                h = ht * z * (1 - u * u) * n
                for v in range(int(h)):
                    _px(f, X + q + math.sin(t * 7 + v / z * 0.32) * v / z * 0.14, Y - 3 * z - v, c, a)
        self._over(f, t, cam)
        _grass(f, 0, W, fy * z + oy + 9, self.gcol * (0.8 + 0.4 * fl), np.random.default_rng(self.seed + 5), t, 90)
        return np.clip(f, 0, 255).astype(np.uint8)


__all__ = ["Stream", "Farewell", "LapCat", "Fishing", "Campfire"]
