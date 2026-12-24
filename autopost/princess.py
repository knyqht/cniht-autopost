"""The knight and the princess: he loves her, and he is sworn to something higher, so he never stays.
The beacon burning on a far mountain is that oath; it is in every one of these scenes, and it always calls him.

  Parting   hand in hand on a hill; the beacon flares, their hands slip apart, he looks back once and goes.
  Balcony   she stands above him at night and lets her ribbon fall; he catches it, holds it to his visor, and leaves.
  Memory    alone at his fire he sees her in the sparks; when his hand reaches hers she is only embers.

Same interface as art.Scene: render(t) -> uint8 frame.
"""
from __future__ import annotations

import math

import numpy as np

from .knight import HZ, Ink, Track, _ik, ell, loose, sword
from .knight_scenes import RIM, _grass
from .knight_tales import Campfire, _Tale
from .pixels import W, bayer, noise, rgb
from .realms import _ease, _px

GOWN, TRIM, SASH = rgb("#f2e8d8"), rgb("#e0b050"), rgb("#b02c3c")
HAIR, SKIN = rgb("#8a3c1a"), rgb("#f4ceb2")
ROBES = ["#8a2444", "#1f5c70", "#5c3a86", "#2c6248"]      # velvet over the ivory gown: wine, sea, violet, forest
CHEST = 18.5
POSE = dict(x=0.0, lean=0.0, head=0.0, hand=(3.0, -17.0), off=(4.5, -16.0), eye=1.0, puff=1.0, hips=33.0)


class Lady:
    """The princess, seen from the side: long hair and a gown that follow her and the wind. Plan with to(), then bake()."""

    def __init__(self, ground, facing=1, scale=1.0, tint=(1, 1, 1), rim=None, wind=0.0, seed=0.0, robe=ROBES[0], **pose):
        self.ground, self.d, self.K, self.wind, self.seed = float(ground), facing, scale, wind, seed
        tint = np.maximum(np.asarray(tint, np.float32), 0.55)
        self.c = {k: v * tint for k, v in dict(gown=GOWN, robe=rgb(robe), trim=TRIM, sash=SASH, hair=HAIR, skin=SKIN).items()}
        self.rim = None if rim is None else rgb(rim)
        self.tr = {k: Track(pose.get(k, v)) for k, v in POSE.items()}
        self.ribbon_until = 1e9  # the ribbon in her hair, until she gives it away

    def to(self, t0, t1, kind="s", **pose):
        for k, v in pose.items():
            self.tr[k].to(t0, t1, v, kind)

    def bake(self, dur):
        n, dt, d, K = int((dur + 0.5) * HZ) + 2, 1 / HZ, self.d, self.K
        xs = np.array([float(self.tr["x"].at(i * dt)) for i in range(n)])
        self.frames = []
        hem = vh = 0.0
        links = 9
        chain = vel = None
        walked = 0.0
        for i in range(n):
            t = i * dt
            v = (xs[min(i + 1, n - 1)] - xs[i]) / dt / K * d
            walked += abs(v) * dt
            gust = self.wind * d * (0.8 + 0.35 * math.sin(t * 1.3 + self.seed) + 0.2 * math.sin(t * 3.1))
            vh += ((-v * 0.34 + gust * 7.0 - hem) * 34 - vh * 6.5) * dt
            hem += vh * dt
            j = self._solve(t, walked)
            A = np.array([j["hc"][0] - 3.2 + xs[i] / K * d, j["hc"][1] + 1.0])
            if chain is None:
                chain = A + np.array([[-0.5 * q, -3.5 * q] for q in range(links)])
                vel = np.zeros_like(chain)
            for q in range(1, links):
                fl = math.sin(t * 5 - q * 0.7) * (0.4 + abs(gust)) * q
                vel[q] = vel[q] * (1 - 5.0 * dt) + np.array([gust * 110 + fl * 7, -210]) * dt
            old = chain.copy()
            chain[1:] += vel[1:] * dt
            chain[0] = A
            for _ in range(10):          # each link pulls on the one above as well, so the ends have weight and never whip
                for q in range(1, links):
                    w = chain[q] - chain[q - 1]
                    w *= 1 - 3.5 / (np.hypot(*w) + 1e-6)
                    if q > 1:
                        chain[q - 1] += w * 0.5
                    chain[q] -= w * (0.5 if q > 1 else 1.0)
                    chain[q][0] = min(chain[q][0], A[0] + (0.6 if gust <= 0 else 9.0) - q * 0.15)  # it falls down her back
                    chain[q][1] = max(chain[q][1], 0.8)
            vel[1:] = (chain[1:] - old[1:]) / dt
            j["hair"], j["hem"], j["pace"] = chain - [xs[i] / K * d, 0], hem, min(abs(v) / 14, 1)
            self.frames.append(j)
        self.xs = xs
        return self

    def _solve(self, t, walked):
        g = lambda k: float(self.tr[k].at(t))  # noqa: E731
        br = math.sin(t * 1.7 + self.seed) * g("puff")
        lean, step = g("lean") + 0.01 * math.sin(t * 0.9 + self.seed), math.sin(walked * 0.33)
        up, fw = (math.sin(lean), math.cos(lean)), (math.cos(lean), -math.sin(lean))
        hip = (0.4 * math.sin(t * 0.8 + self.seed), g("hips") + abs(step) * 0.5)
        T = lambda a, b: (hip[0] + fw[0] * a + up[0] * b, hip[1] + fw[1] * a + up[1] * b)  # noqa: E731
        sh = T(0.4, CHEST + 0.3 * br)
        hand, off = self.tr["hand"].at(t), self.tr["off"].at(t)
        eN, hN = _ik(sh, (sh[0] + hand[0], sh[1] + hand[1] + 0.3 * br), 9.6, 9.6, -1)
        sf = T(1.6, CHEST + 0.3 * br)
        eF, hF = _ik(sf, (sf[0] + off[0], sf[1] + off[1] + 0.3 * br), 9.6, 9.6, -1)
        ha = g("head") + lean * 0.5 + 0.012 * math.sin(t * 1.1)
        neck = T(0.6, CHEST + 2.2 + 0.3 * br)
        hc = (neck[0] + math.sin(ha) * 6.2 + 0.7, neck[1] + math.cos(ha) * 6.2)
        return dict(hip=hip, up=up, fw=fw, sh=sh, sf=sf, eN=eN, hN=hN, eF=eF, hF=hF, neck=neck, hc=hc, ha=ha, br=br, step=step, eye=g("eye"))

    def at(self, t):
        i = min(max(int(round(t * HZ)), 0), len(self.frames) - 1)
        return self.frames[i], self.xs[i]

    def screen(self, t, p):
        _, x = self.at(t)
        return x + self.d * p[0] * self.K, self.ground - p[1] * self.K

    def reach(self, t, x, y):
        """The hand value (relative to the shoulder) that puts her hand on a point of the picture, at her pose of time t."""
        lean = float(self.tr["lean"].at(t))
        px, py = (x - float(self.tr["x"].at(t))) * self.d / self.K, (self.ground - y) / self.K
        return px - 0.4 * math.cos(lean) - math.sin(lean) * CHEST, py - float(self.tr["hips"].at(t)) - math.cos(lean) * CHEST

    def draw(self, f, t, cam=(1.0, 0.0, 0.0), unit=255.0, shadow=True, arm=False):
        j, x = self.at(t)
        z, ox, oy = cam
        K, d = self.K * z, self.d
        X, Y = x * z + ox, self.ground * z + oy
        if shadow and not arm:
            ell(f, X, Y + 0.5, 13 * K, 2.4 * K, 0.38)
        R, top = int(52 * K), int(84 * K)
        x0, y0 = int(X) - R, int(Y) - top
        from .knight import SS
        ink = Ink(2 * R, top + int(6 * K), lambda p: ((X + d * p[0] * K - x0) * SS, (Y - p[1] * K - y0) * SS), K * SS, d=d)
        if arm:
            self._arm(ink, j)
        else:
            self._paint(ink, j, t)
        ink.stamp(f, x0, y0, self.rim, unit)

    def _drape(self, j, T):
        """The front and back edge of her gown, waist to hem."""
        m, s, q = j["hem"], j["step"] * j["pace"], 1.2
        sway = lambda u: m * u * u  # noqa: E731
        front = [T(4.0, 0), (6.4 + sway(0.4), 22), (8.6 + sway(0.7) + s * 1.6, 11), (11.2 + sway(1) + s * 2.6, q)]
        back = [T(-4.6, 0), (-7.2 + sway(0.4) * 1.1, 22), (-10.6 + sway(0.7) * 1.2 - s * 0.8, 11), (-15.5 + sway(1) * 1.35 - s * 1.4, q)]
        return front, back

    def _paint(self, k, j, t):
        c = self.c
        gown, robe, gold, hair, skin = c["gown"], c["robe"], c["trim"], c["hair"], c["skin"]
        up = lambda q, m: np.minimum(q * m, 255)  # noqa: E731
        T = lambda a, b: (j["hip"][0] + j["fw"][0] * a + j["up"][0] * b, j["hip"][1] + j["fw"][1] * a + j["up"][1] * b)  # noqa: E731
        ha, o = j["ha"], j["hc"]
        ca, sa = math.cos(ha), math.sin(ha)
        H = lambda a, b: (o[0] + ca * a + sa * b, o[1] - sa * a + ca * b)  # noqa: E731
        # hair down her back, in soft waves
        ch = [tuple(p) for p in j["hair"]]
        wave = lambda off, w: [H(-1.6 + off * 0.3, 2.4)] + [(p[0] + off + w * math.sin(q * 1.15 + off + t * 0.9), p[1]) for q, p in enumerate(ch)]  # noqa: E731
        k.taper(wave(0.0, 0.5), 7.2, 0.8, hair * 0.7)
        k.taper(wave(0.9, 0.7)[:-1], 4.4, 1.3, hair * 0.92)
        for off, w, m, thick in ((-1.7, 0.6, 0.84, 0.9), (0.2, 0.8, 1.34, 0.8), (1.7, 0.6, 1.16, 0.9), (1.0, 0.9, 0.66, 0.6)):
            k.path(wave(off, w)[1:-1], thick, up(hair, m))
        # far arm
        k.limb(j["sf"], j["eF"], 2.1, 1.7, robe * 0.62)
        e, h, m = j["eF"], j["hF"], j["hem"] * 0.12
        k.poly([(e[0] - 0.6, e[1] + 0.6), (e[0] * 0.35 + h[0] * 0.65, e[1] * 0.35 + h[1] * 0.65), (e[0] * 0.45 + h[0] * 0.55 + m, e[1] * 0.45 + h[1] * 0.55 - 5.0),
                (e[0] * 0.75 + h[0] * 0.25 + m * 1.5, e[1] * 0.75 + h[1] * 0.25 - 8.0), (e[0] - 1.0 + m, e[1] - 4.0)], robe * 0.5)
        k.limb(e, h, 1.6, 1.2, gown * 0.74)
        k.disc(j["hF"], 1.35, skin * 0.86)
        # the skirt: velvet that opens at the front on an ivory gown, gold along every edge
        front, back = self._drape(j, T)
        at = lambda u: [(a[0] * (1 - u) + b[0] * u, a[1] * (1 - u) + b[1] * u) for a, b in zip(front, back)]  # noqa: E731
        if j["pace"] > 0.2:
            k.disc((8.0 + j["step"] * j["pace"] * 4 + j["hem"], 1.2), 1.4, gold * 0.8)
        cuts, tones = (0.26, 0.38, 0.50, 0.60, 0.72, 0.84, 1.0), (1.22, 0.92, 1.12, 0.74, 0.98, 0.62)
        for a, b, m in zip(cuts, cuts[1:], tones):
            k.poly(at(a) + at(b)[::-1], up(robe, m))
        k.poly(at(0.0) + at(0.27)[::-1], gown * 0.94)
        k.path(at(0.05)[1:], 1.0, up(gown, 1.1))
        k.path(at(0.14)[1:], 0.9, gown * 0.76)
        k.path(at(0.22)[1:], 0.8, gown * 0.66)
        k.path(at(0.27), 1.0, gold)                      # the border of the velvet, and a row of small stitches on it
        for a, b in zip(at(0.33), at(0.33)[1:]):
            for q in (0.25, 0.75):
                k.disc((a[0] * (1 - q) + b[0] * q, a[1] * (1 - q) + b[1] * q), 0.42, up(gold, 1.12))
        hem = lambda u, y: (front[-1][0] * (1 - u) + back[-1][0] * u, front[-1][1] * (1 - u) + back[-1][1] * u + y + 0.45 * math.sin(u * 9 + t))  # noqa: E731
        k.path([hem(u, 0.5) for u in np.linspace(0, 1, 10)], 1.1, gold)
        k.path([hem(u, 2.6) for u in np.linspace(0.3, 0.98, 8)], 0.5, gold * 0.86)
        # bodice, close to the waist, laced with gold over an ivory front
        b = j["br"] * 0.12
        k.poly([T(-3.7, 0), T(-3.9, 5), T(-4.3, 12), T(-3.4, 18.0), T(-0.6, 19.6), T(2.2, 18.9), T(4.5 + b, 13.4), T(3.4, 5.6), T(3.7, 0)], robe * 0.9)
        k.poly([T(-2.2, 1), T(-2.6, 12), T(-1.4, 17.6), T(1.2, 17.6), T(1.6, 10), T(0.8, 1)], up(robe, 1.16))
        k.poly([T(1.7, 1), T(1.9, 8), T(2.4, 14.8), T(3.6 + b, 15.2), T(4.4 + b, 13.2), T(3.3, 5.6), T(3.6, 1)], gown * 0.97)
        k.path([T(1.6, 0.6), T(1.8, 8), T(2.3, 15.2)], 0.7, gold)
        for q in (3.4, 6.2, 9.0, 11.8):
            k.path([T(1.9, q), T(3.5 + 0.07 * q, q + 0.7)], 0.5, gold * 0.9)
        k.poly([T(-2.6, 18.7), T(0.0, 19.8), T(2.4, 18.5), T(3.5 + b, 15.2), T(1.2, 16.0)], skin * 0.96)
        k.path([T(-2.6, 18.3), T(0.8, 16.0), T(3.7 + b, 15.0)], 0.75, gold)
        k.path([T(-3.9, 0.7), T(0, -0.5), T(3.9, 0.7)], 1.5, gold)      # a girdle with a red stone, its end hanging down
        k.disc(T(2.7, 0.2), 1.0, c["sash"])
        k.path([T(2.7, -0.6)] + [(p[0] + 0.5, p[1]) for p in at(0.30)[1:3]], 0.7, gold)
        # neck, and a fine chain
        k.path([T(0.4, 17.6), (o[0] - 0.7, o[1] - 3.2)], 2.3, skin * 0.84)
        k.path([T(1.0, 17.8), (o[0] + 0.1, o[1] - 3.4)], 1.1, skin * 0.97)
        k.path([T(-0.8, 18.8), T(1.6, 17.4), T(2.5, 16.6)], 0.45, gold)
        k.disc(T(2.5, 16.4), 0.6, c["sash"])
        self._face(k, H, t, j["eye"])
        # hair over the crown of her head, a plait round it like a circlet, a loose lock at the cheek
        k.poly([H(3.9, 3.0), H(3.3, 4.6), H(1.2, 5.9), H(-1.8, 6.0), H(-4.6, 4.2), H(-5.7, 0.9), H(-5.2, -2.6), H(-3.4, -4.8), H(-2.0, -3.4),
                H(-1.3, -0.6), H(-0.1, 1.5), H(1.9, 2.9)], hair * 0.9)
        for pts, m, w in (([(3.4, 3.6), (1.0, 4.5), (-1.6, 3.6), (-3.2, 0.4), (-3.4, -3.4)], 1.3, 0.8), ([(2.6, 4.7), (-0.4, 5.3), (-3.4, 3.9), (-4.7, 0.6)], 1.12, 0.8),
                          ([(2.4, 3.2), (0.2, 2.8), (-1.9, 0.4), (-2.6, -3.0)], 0.66, 0.6), ([(0.4, 4.0), (-2.6, 2.4), (-4.2, -1.8)], 0.7, 0.55)):
            k.path([H(*p) for p in pts], w, up(hair, m))
        for q in range(9):
            u = q / 8
            a, b = 3.7 - 9.2 * u, 3.5 + 2.6 * math.sin(math.pi * (0.16 + 0.62 * u)) - 1.0 - 2.4 * u * u
            k.disc(H(a, b), 1.05, up(hair, 1.42 if q % 2 else 0.98))
        for q in (0.10, 0.36, 0.62):                    # pearls in it
            a, b = 3.7 - 9.2 * q, 3.5 + 2.6 * math.sin(math.pi * (0.16 + 0.62 * q)) - 1.0 - 2.4 * q * q
            k.disc(H(a, b + 0.3), 0.55, up(gown, 1.08))
        k.disc(H(3.9, 3.1), 0.75, gold)
        k.disc(H(4.0, 3.0), 0.42, c["sash"])
        sw = 0.4 * math.sin(t * 1.7 + self.seed)
        k.taper([H(1.5, 3.0), H(0.5, 1.2), H(0.3, -1.4), H(0.9 + sw, -4.2), H(0.4 + sw * 2, -7.2)], 1.3, 0.45, up(hair, 1.12))
        k.disc(H(-0.7, -2.6), 0.55, gold)
        if t < self.ribbon_until:
            q = ch[3]
            k.path([(q[0] - 1.8, q[1] + 0.8), (q[0] + 1.6, q[1] - 0.4)], 1.5, c["sash"])
            k.path([(q[0] - 0.6, q[1]), (q[0] - 1.8, q[1] - 3.4)], 0.9, c["sash"] * 0.9)
        self._arm(k, j)

    def _face(self, k, H, t, eye):
        """A fine profile: high forehead, a small straight nose, full lips, long lashes."""
        skin = self.c["skin"]
        P = lambda pts: [H(*p) for p in pts]  # noqa: E731
        k.poly(P([(3.4, 3.8), (3.95, 2.6), (4.12, 1.6), (4.0, 0.85), (4.5, 0.1), (5.05, -0.72), (4.85, -1.1), (4.35, -1.3), (4.72, -1.82), (4.36, -2.2), (4.6, -2.66),
                  (4.1, -3.1), (4.12, -3.75), (3.5, -4.4), (2.5, -4.35), (0.4, -3.2), (-1.4, -1.4), (-1.2, 2.8), (1.4, 4.2)]), skin)
        k.poly(P([(2.6, -4.3), (0.4, -3.2), (-1.4, -1.4), (-1.0, 0.4), (0.4, -1.9), (2.0, -3.3)]), skin * 0.89)            # under the cheek
        k.poly(P([(1.6, 3.4), (3.3, 3.3), (3.6, 1.9), (1.8, 2.2)]), np.minimum(skin * 1.05, 255))
        k.disc(H(2.2, -1.25), 0.95, skin * np.array([1.0, 0.94, 0.925], np.float32))                                   # a little colour
        lip = skin * np.array([0.84, 0.56, 0.56], np.float32)
        k.poly(P([(3.75, -2.1), (4.7, -1.78), (4.4, -2.2)]), lip)
        k.poly(P([(3.8, -2.2), (4.42, -2.2), (4.56, -2.55), (4.1, -2.72)]), np.minimum(lip * 1.16, 255))
        dark = rgb("#33201c")
        k.path(P([(1.9, 1.75), (2.8, 2.1), (3.7, 1.8)]), 0.42, self.c["hair"] * 0.72)
        if eye > 0.4 and (t + self.seed) % 4.1 > 0.14:
            k.poly(P([(2.05, 0.42), (2.8, 1.12), (3.7, 0.9), (3.55, -0.08), (2.7, -0.16)]), np.minimum(rgb("#fffaf4") * np.maximum(skin / SKIN, 0.7), 255))
            k.disc(H(3.12, 0.46), 0.62, rgb("#3f7f6c") * np.maximum(skin / SKIN, 0.7))
            k.disc(H(3.22, 0.44), 0.32, dark)
            k.disc(H(2.95, 0.74), 0.17, rgb("#ffffff"))
            k.path(P([(1.7, 0.75), (2.75, 1.26), (3.95, 1.02)]), 0.48, dark)
        else:
            k.path(P([(1.95, 0.55), (2.75, 0.08), (3.6, 0.28)]), 0.48, dark)
            for a, b in ((2.2, 0.1), (2.85, -0.25), (3.5, 0.0)):
                k.path(P([(a, b + 0.25), (a + 0.12, b - 0.2)]), 0.3, dark)

    def _arm(self, k, j):
        """Her near arm: a velvet sleeve that falls open from the elbow, ivory beneath, gold at the edge."""
        gown, robe, gold, skin = self.c["gown"], self.c["robe"], self.c["trim"], self.c["skin"]
        s, e, h = j["sh"], j["eN"], j["hN"]
        L = lambda u: (e[0] * (1 - u) + h[0] * u, e[1] * (1 - u) + h[1] * u)  # noqa: E731
        far, mid, m = L(0.74), L(0.36), j["hem"] * 0.12
        fall = [(e[0] - 0.8, e[1] + 0.8), L(0.42), far, (far[0] - 0.6 + m, far[1] - 5.4), (mid[0] - 1.0 + m * 1.6, mid[1] - 9.4), (e[0] - 1.5 + m, e[1] - 4.6)]
        k.poly(fall, robe * 0.72)
        k.poly([fall[0], L(0.42), far, (far[0] - 1.2 + m, far[1] - 3.0), (mid[0] - 0.8 + m, mid[1] - 5.0), (e[0] - 1.2, e[1] - 3.0)], np.minimum(robe * 1.04, 255))
        k.path(fall[2:5], 0.8, gold)
        k.path([(mid[0] + 0.6, mid[1] - 1.4), (mid[0] - 0.2 + m, mid[1] - 7.4)], 0.8, robe * 0.55)
        k.limb(e, h, 1.7, 1.15, gown)
        k.disc(s, 2.9, np.minimum(robe * 1.05, 255))
        k.limb(s, e, 2.45, 1.95, np.minimum(robe * 1.08, 255))
        k.path([(e[0] - 1.6, e[1] + 1.0), (e[0] + 1.5, e[1] + 1.6)], 0.7, gold)
        k.path([L(0.93), L(0.98)], 2.3, gold)
        dx, dy = h[0] - e[0], h[1] - e[1]
        n = math.hypot(dx, dy) or 1
        ux, uy = dx / n, dy / n
        k.disc((h[0] + ux * 0.4, h[1] + uy * 0.4), 1.25, skin)             # a slender hand
        k.path([(h[0] + ux * 0.6 - uy * 0.3, h[1] + uy * 0.6 + ux * 0.3), (h[0] + ux * 2.7, h[1] + uy * 2.7)], 1.0, skin)
        k.path([(h[0] + ux * 0.4, h[1] + uy * 0.4 + 0.5), (h[0] + ux * 1.5 - uy * 1.0, h[1] + uy * 1.5 + abs(ux) * 1.2)], 0.7, skin * 0.94)


def ribbon(ink, pts, col):
    """A narrow length of red silk through the points."""
    ink.path(pts, 1.7, col)
    ink.path(pts[1:], 0.7, np.minimum(col * 1.4, 255))


class _Story(_Tale):
    """What the three share: the beacon, a knight who can turn round, and time that stretches with the quote."""
    K = 1.0

    def _oath(self, d):
        """The beacon: a small tower with a fire, on the skyline toward d."""
        sky = self.bg.fg[..., 3] > 0
        xs = [x for x in range(16, W - 16) if (x - W / 2) * d > 30]
        tops = {x: int(np.argmax(sky[:, x])) for x in xs}
        x = min(tops, key=lambda q: tops[q] + abs(q - (W / 2 + d * 70)) * 0.25)
        self.beacon, self.flare = (x, tops[x] + 1), 1e9

    def _burn(self, f, t):
        x, y = self.beacon
        k = 0.5 + 1.0 * _ease((t - self.flare) / 1.2)
        stone = rgb("#34303c") * np.maximum(self.tint, 0.6)
        self.bg._glow(f, x, y - 11, 13 + 24 * k, rgb("#ff9a3c"), 0.26 + 0.24 * k + 0.04 * math.sin(t * 6))
        for q in range(9):
            for o in range(-4 if q > 6 else -3, 5 if q > 6 else 4):
                _px(f, x + o, y - q, stone * (1.35 if o > 1 else 1.0))
        for col, w, h in (("#e8501c", 3.4, 6.0), ("#fc9a30", 2.5, 4.2), ("#fff0b0", 1.4, 2.4)):
            hh = h * (0.7 + 0.8 * k) * (1 + 0.12 * math.sin(t * 11))
            for q in range(int(hh) + 1):
                half = w * (1 - q / (hh + 1)) ** 0.7
                for o in range(int(round(-half)), int(round(half)) + 1):
                    _px(f, x + o + math.sin(t * 7 + q * 0.7) * 0.11 * q, y - 9 - q, rgb(col))

    def _cast(self, turns, sword_on=True, **kw):
        """The same knight facing one way and then the other: turns is a list of (from when, facing)."""
        self.acts = []
        for i, (t0, d) in enumerate(turns):
            k = self._knight(kw.get("x", W / 2), d, sword=False, **{q: v for q, v in kw.items() if q != "x"})
            self.acts.append((t0, k))
        return [k for _, k in self.acts]

    def _him(self, t):
        return [k for t0, k in self.acts if t >= t0 - 1e-6][-1]

    def _finish_cast(self, dur):
        for i, (t0, k) in enumerate(self.acts):
            k.bake(dur)
            end = self.acts[i + 1][0] if i + 1 < len(self.acts) else dur
            self.events += [(tt, "step") for tt, _ in k.steps if t0 <= tt < end]

    def _sheath(self, f, t, cam):
        """His sword hangs at his side: he came in peace, and he is going to where he will need it."""
        k = self._him(t)
        j, x = k.joints(t)
        z, ox, oy = cam
        X, Y = k.screen(t, (j["hip"][0] - 1.0, j["hip"][1] + 0.5))
        tilt = 0.55 + min(max(float(k.get("crouch", t)) - 6, 0) / 14, 1) * 0.72    # when he kneels it lies back along his leg
        a = -math.pi / 2 - tilt * k.d
        loose(f, [(X * z + ox, Y * z + oy, k.K * z, lambda i: sword(i, (0, 0), a, 1.0, {**k.c, "blade": rgb("#3a2a22") * 1.2}))], rim=k.rim)

    def _petals(self, f, t, cam, col, n=22):
        z, ox, oy = cam
        r = np.random.default_rng(self.seed + 77)
        for _ in range(n):
            x, y, sp, ph = r.uniform(0, W + 60), r.uniform(-150, 20), r.uniform(9, 20), r.uniform(0, 6.3)
            px = (x + self.gale * t * sp * 1.4) % (W + 60) - 30
            py = self.fy + (y + 150 + t * sp * 0.6) % 170 - 150 + math.sin(t * 1.6 + ph) * 5
            for q in range(2):
                _px(f, px * z + ox + q, py * z + oy, col * (1 - 0.15 * q), 0.95)


# =========================================================================== parting
class Parting(_Story):
    level = 0.81

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood, season, dur, "vista")
        d = self.d = int(self.rng.choice([-1, 1]))
        self.gale = -d * 0.9                        # the wind is against him all the way
        self._oath(d)
        s = dur / 18.0
        T = self.T = lambda u: u * s  # noqa: E731
        fx = W / 2
        self.flare = T(4.0)
        self.t_slip, t_turn, t_back, t_go = T(7.0), T(8.1), T(12.0), T(13.9)
        near, out, gone = fx + d * 15, fx + d * 34, fx + d * (W / 2 + 40)
        stop = fx + d * 72
        w = self._cast([(0, -d), (t_turn, d), (t_back, -d), (t_go, d)], x=near, stance=4.0, crouch=1.0)
        a, b, c, e = w
        her = self.her = Lady(self.fy + 1, d, self.K * 0.97, tint=self.tint, rim=RIM.get(self.mood), wind=-0.5 * d, seed=1.0, robe=ROBES[seed % 4], x=fx - d * 12)
        mid = (fx + d * 2, self.fy - 43 * self.K)   # where their hands meet

        def hold(k, t, key, p):  # his hand on a point of the picture
            sx, sy = k.shoulder(t)
            return {key: ((p[0] - float(k.get("x", t))) * k.d / k.K - sx, (self.fy - p[1]) / k.K - sy)}
        a.to(0, 0.01, "l", **hold(a, 0, "hand", mid), **hold(a, 0, "off", (mid[0], mid[1] + 2)), head=0.30, lean=0.10)
        her.to(0, 0.01, "l", hand=her.reach(0, *mid), off=her.reach(0, mid[0], mid[1] + 1), head=-0.12, lean=0.03)
        her.to(T(1.4), T(2.6), "s", lean=0.10, head=0.30, eye=0.0)               # she rests her forehead against his helmet
        a.to(T(1.4), T(2.6), "s", lean=0.14, head=0.42)
        a.to(self.flare + 0.2, self.flare + 0.9, "s", head=-0.05, lean=0.02)       # he feels the light behind him
        her.to(self.flare + 0.4, self.flare + 1.1, "s", head=-0.18, eye=1.0, lean=0.04)
        # he steps back; their hands slide along each other and part
        a.to(T(5.2), T(7.6), "s", x=out)
        for q in np.linspace(T(5.2), self.t_slip, 7)[1:]:
            u = (q - T(5.2)) / (self.t_slip - T(5.2))
            p = (mid[0] + d * 9 * u, mid[1] - 1.5 * u)
            a.to(q - 0.3 * s, q, "l", **hold(a, q, "hand", p))
            her.to(q - 0.3 * s, q, "l", hand=her.reach(q, *p))
        a.to(T(5.3), T(6.0), "s", off=(-1.0, -22.0), lean=0.04)
        her.to(T(5.3), T(6.2), "s", off=(5.0, -8.0))
        her.to(self.t_slip, self.t_slip + 0.9, "s", hand=(17.0, -3.0), lean=0.13)    # still held out
        a.to(self.t_slip, self.t_slip + 0.9, "s", hand=(9.0, -14.0), head=0.34)
        # he turns, and his fist closes
        for k in (b,):
            k.to(0, 0.01, "l", x=out, hand=(3.0, -21.0), off=(2.0, -22.0), head=0.40, lean=0.06)
            k.to(t_turn + 0.5, t_turn + 1.1, "s", hand=(7.0, -12.0), shake=0.5)
            k.to(t_turn + 1.3, t_turn + 1.9, "s", hand=(2.0, -22.0), shake=0.0, head=0.12)
            k.to(t_turn + 1.4, t_back - 0.2, "l", x=stop)
        her.to(T(9.4), T(11.0), "s", x=fx + d * 6)                                 # two steps after him, no more
        her.to(T(10.6), T(11.6), "s", hand=(6.0, -7.0), lean=0.02, head=0.05)
        # he looks back, once
        c.to(0, 0.01, "l", x=stop, hand=(3.0, -20.0), off=(2.0, -22.0), head=0.02)
        c.to(t_back + 0.4, t_back + 1.1, "s", hand=(6.5, -6.0), head=0.20)            # a hand over his heart
        her.to(t_back + 0.5, t_back + 1.3, "s", hand=(13.0, 7.0), head=-0.06)
        e.to(0, 0.01, "l", x=stop, hand=(3.0, -21.0), off=(1.0, -22.0), head=0.10)
        e.to(t_go + 0.3, t_go + 0.3 + abs(gone - stop) / 25, "l", x=gone)
        her.to(t_go + 1.0, t_go + 2.0, "s", hand=(4.0, -8.0), off=(5.0, -9.0), head=0.32, eye=0.0)
        her.to(dur - 1.3, dur - 0.5, "s", head=-0.10, eye=1.0)
        self._finish_cast(dur)
        her.bake(dur)
        self.cam.to(0, 0.02, 1.62, fx, self.fy - 42)
        self.cam.to(T(3.6), T(5.4), 1.25, fx + d * 10, self.fy - 40)
        self.cam.to(t_turn + 0.6, t_turn + 2.6, 1.0)
        self.events += [(T(0.5), "breathslow", T(5)), (T(2.4), "heart", T(4.4)), (T(5.3), "cloth"), (self.t_slip, "sigh"), (t_back + 0.6, "plate"), (None, "wind"), self.nature]
        self.focus = (int(fx), self.fy - 30)
        self.fx = []

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = self.cam.at(t)
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        f = self.cam.view(f, cam)
        him = self._him(t)
        if t < self.t_slip + 1.0:
            self.her.draw(f, t, cam=cam)
            self._sheath(f, t, cam)
            him.draw(f, t, cam=cam)
        else:
            self._sheath(f, t, cam)
            him.draw(f, t, cam=cam)
            self.her.draw(f, t, cam=cam)
        self._petals(f, t, cam, rgb(self.bg.hx("#f4b8c8" if self.season == "spring" else "#e8a04c" if self.season == "autumn" else "#f6f0dc")))
        _grass(f, 0, W, self.fy * cam[0] + cam[2] + 6, self.gcol, np.random.default_rng(self.seed + 5), t, 110)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== balcony
class Balcony(_Story):
    level = 0.875       # low in the picture, so she stands clear of the quote

    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        self._stage(seed, height, mood if mood in ("night", "dusk", "sunset") else "night", season, dur, "vista")
        d = self.d = int(self.rng.choice([-1, 1]))   # toward the beacon; the tower stands on the other side
        self.gale = -d * 0.5
        self._oath(d)
        self._tower(-d)
        s = dur / 18.0
        T = lambda u: u * s  # noqa: E731
        self.flare = T(11.4)
        here = self.edge + d * 47
        far, gone = W / 2 + d * (W / 2 + 24), W / 2 + d * (W / 2 + 40)
        t_turn = T(12.4)
        a, b = self._cast([(0, -d), (t_turn, d)], x=far, stance=4.0, crouch=1.0)
        her = self.her = Lady(self.by, d, self.K * 0.95, tint=np.maximum(self.tint, 0.74), rim="#ffc890", wind=-0.35 * d, seed=2.0, robe=ROBES[seed % 4],
                              x=self.edge + d * 13, hand=(9.5, -16.5), off=(10.5, -16.5), lean=0.06, head=-0.16)
        a.to(0.1, T(3.4), "l", x=here)
        a.to(T(3.3), T(4.2), "s", head=-0.52, lean=-0.08)                                           # he looks up
        her.to(T(3.4), T(4.2), "s", head=0.42, lean=0.16, hand=(6.0, -6.0))                            # and she has seen him
        a.to(T(4.8), T(5.8), "s", crouch=17.0, stance=9.5, hand=(6.0, -7.0), head=0.30, lean=0.10)       # on one knee
        a.to(T(6.4), T(7.2), "s", head=-0.50, lean=-0.06)
        # the ribbon from her hair
        self.t_fall, self.t_catch = T(7.7), T(10.1)
        her.to(T(6.1), T(6.8), "s", hand=(-3.0, 4.0), head=0.25)
        her.to(T(7.0), T(7.6), "s", hand=(16.0, -6.0), head=0.46, lean=0.20)
        her.ribbon_until = T(6.7)
        a.to(T(8.0), T(9.0), "s", crouch=1.0, stance=4.0, lean=-0.06)
        a.to(T(8.8), self.t_catch, "s", hand=(12.0, 10.0), head=-0.46)
        a.to(self.t_catch + 0.4, self.t_catch + 1.3, "s", hand=(9.6, 2.0), head=0.30, lean=0.06)      # to his visor
        # the beacon calls
        her.to(self.flare + 0.4, self.flare + 1.2, "s", head=-0.10, hand=(4.0, -7.0), lean=0.05)
        a.to(self.flare + 0.4, t_turn, "s", head=0.02, hand=(6.0, -7.0))
        b.to(0, 0.01, "l", x=here, hand=(5.0, -9.0), head=0.05)
        b.to(t_turn + 0.9, t_turn + 1.6, "s", head=0.26, hand=(6.0, -7.0))
        b.to(t_turn + 1.7, t_turn + 1.7 + abs(gone - here) / 24, "l", x=gone)
        b.to(t_turn + 1.7, t_turn + 2.5, "s", head=0.12, hand=(4.0, -17.0))
        her.to(t_turn + 1.8, t_turn + 2.8, "s", hand=(17.5, 1.0), lean=0.22, head=0.12)              # reaches after him
        her.to(dur - 1.7, dur - 0.7, "s", hand=(9.0, -10.0), lean=0.12, head=0.44, eye=0.0)
        self._finish_cast(dur)
        her.bake(dur)
        for k in (a, b):
            k.hold = self._keep
        self.cam.to(T(3.4), T(5.0), 1.22, self.edge + d * 34, self.fy - 70)
        self.cam.to(t_turn + 0.8, t_turn + 2.8, 1.0)
        self.events += [(T(4.9), "plate"), (T(6.2), "cloth"), (T(3.6), "breathslow", T(8)), (self.t_catch - 0.6, "heart", 4.2), (self.t_catch + 1.0, "sigh"),
                        (None, "wind"), self.nature]
        self.focus = (int(self.edge), self.fy - 60)
        self.fx = ["sparkles"] if self.mood in ("night", "dusk") else []

    def _tower(self, side):
        """Her tower: old stone, a lit door behind the balcony, roses climbing the wall."""
        rng, H = self.rng, self.H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        e = xx if side < 0 else W - 1 - xx         # distance from the edge of the picture
        wide, self.by = 50, self.fy - int(62 * self.K)
        self.edge = wide if side < 0 else W - 1 - wide
        top = self.by - 86
        b, n = bayer(H, W), noise(rng, W, H, 9, 7, 3)
        tint = np.maximum(self.bg._light, 0.36)
        tones = np.stack([rgb(c) * tint for c in ("#4c4852", "#6a6670", "#87828a", "#a5a0a4")])
        row = np.floor((yy - top) / 8)
        col = np.floor((e + 6 * (row % 2)) / 13)
        seam = ((yy - top) % 8 < 1) | ((e + 6 * (row % 2)) % 13 < 1)
        v = 1.5 + (((row * 7919 + col * 104729) % 97) / 97 - 0.5) * 1.5 + (n - 0.5) * 1.2 - np.clip((14 - (wide - e)) / 14, 0, 1) * -0.7 + (b - 0.5) * 0.5
        img = tones[np.clip(v.astype(int), 0, 3)] * np.where(seam, 0.66, 1)[..., None]
        merlon = (yy > top - 9) & (yy <= top) & (((e + 3) // 9) % 2 == 0)
        wall = (e < wide) & ((yy > top) | merlon) & (yy < self.fy + 2)
        lip = (e < wide + 4) & (yy > top) & (yy <= top + 5)
        base = (e < wide + 3) & (yy > self.fy - 9) & (yy < self.fy + 3)
        img[lip | base] = np.minimum(img[lip | base] * 1.14, 255)
        mask = wall | lip | base
        # the balcony she stands on
        by = self.by
        slab = (e < wide + 26) & (yy >= by) & (yy < by + 6)
        corbel = (e >= wide - 2) & (e < wide + 20 - (yy - by - 6) * 1.3) & (yy >= by + 6) & (yy < by + 20)
        img[slab], img[corbel] = tones[3], tones[1]
        img[slab & (yy >= by + 4)] = tones[1]
        mask |= slab | corbel
        self.rail = (e >= wide) & (e < wide + 26) & (((yy >= by - 30) & (yy < by - 27)) | ((yy >= by - 27) & (yy < by) & (((e - wide) % 6) < 2.4)))
        self.rail_col = np.where((yy < by - 29)[..., None], tones[3] * 1.1, np.where((((e - wide) % 6) < 1.2)[..., None], tones[3], tones[1]))
        # doorway and window, full of warm light
        dx = wide - 15
        door = (np.abs(e - dx) < 10) & (yy >= by - 34) & (yy < by) | (np.hypot(e - dx, yy - by + 34) < 10) & (yy < by - 33)
        frame = ((np.abs(e - dx) < 12.4) & (yy >= by - 34) & (yy < by) | (np.hypot(e - dx, yy - by + 34) < 12.4) & (yy < by - 33)) & ~door
        img[frame] = tones[3]
        warm = np.stack([rgb("#d87828"), rgb("#f4a848"), rgb("#ffd98a")])
        lum = np.clip((1.4 + (yy - by + 30) / 24 + (b - 0.5) * 0.8).astype(int), 0, 2)
        img[door] = warm[lum][door]
        img[door & (np.abs(np.abs(e - dx) - 7.5) < 1.6)] = rgb("#8e2c34")   # curtains
        for wy in (by + 40,):
            win = (np.abs(e - 24) < 4) & (np.abs(yy - wy) < 8)
            img[(np.abs(e - 24) < 5.6) & (np.abs(yy - wy) < 9.6)] = tones[3]
            img[win] = rgb("#e8983c")
            img[win & (np.abs(e - 24) < 0.7)] = tones[0]
        self.wall, self.stone = mask, img
        self.warm = np.clip(1 - np.hypot(e - dx - 8, (yy - by + 20)) / 78, 0, 1) ** 1.9
        leaf = [rgb(self.bg.hx(c)) for c in (("#2f5a2a", "#447a38", "#5e9848") if self.season != "autumn" else ("#7a4a22", "#a0642c", "#c4843a"))]
        rose = [rgb("#d8344c") * np.maximum(tint, 0.6), rgb("#f07088") * np.maximum(tint, 0.6)]
        for k in range(5):  # stems wander up from the ground
            x, y = wide - 4 - k * 9 + rng.uniform(-3, 3), float(self.fy)
            while y > by + rng.uniform(-10, 40):
                y -= 1
                x = np.clip(x + rng.uniform(-0.9, 0.9), 2, wide - 1)
                for _ in range(2):
                    ex, ey = x + rng.normal(0, 2.4), y + rng.normal(0, 1.6)
                    px = int(ex if side < 0 else W - 1 - ex)
                    if 0 <= px < W and ex < wide and 0 <= ey < H:
                        self.stone[int(ey), px] = leaf[int(rng.integers(0, 3))]
                if rng.random() < 0.07:
                    px = int(x if side < 0 else W - 1 - x)
                    for qx, qy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                        if 0 <= px + qx < W:
                            self.stone[int(y) + qy, px + qx] = rose[(qx + qy) % 2]

    def _keep(self, ink, j, t):
        """The ribbon in his hand, stirring in the wind."""
        if t < self.t_catch:
            return
        x, y = j["hN"]
        g = self.gale * self._him(t).d
        ribbon(ink, [(x + g * 2.6 * q + math.sin(t * 5 - q) * 0.5 * q * 0.5, y - q * (2.4 - abs(g)) + math.sin(t * 6 - q * 1.1) * 0.5) for q in range(6)], SASH)

    def render(self, t: float = 0.0) -> np.ndarray:
        d = self.d
        cam = z, ox, oy = self.cam.at(t)
        f = self.bg.render(t).astype(np.float32)
        self._burn(f, t)
        f[self.wall] = self.stone[self.wall]
        g = self.warm[..., None] * (0.9 + 0.04 * math.sin(t * 7) + 0.03 * math.sin(t * 17))
        f = f * (1 + g * np.array([1.3, 0.75, 0.3], np.float32)) + g * np.array([34, 17, 4], np.float32)
        behind = f.copy()
        behind[self.rail] = self.rail_col[self.rail]
        rail = self.rail
        f = self.cam.view(f, cam)
        self.her.draw(f, t, cam=cam, shadow=False)
        # the balustrade stands in front of her
        m = self.cam.view(np.where(rail[..., None], 255.0, 0.0).repeat(3, 2), cam)[..., :1] > 110
        f = np.where(m, self.cam.view(behind, cam), f)
        him = self._him(t)
        self._sheath(f, t, cam)
        him.draw(f, t, cam=cam)
        if self.t_fall <= t < self.t_catch:  # it comes down slowly, turning in the air
            u = (t - self.t_fall) / (self.t_catch - self.t_fall)
            x0, y0 = self.her.screen(self.t_fall, self.her.at(self.t_fall)[0]["hN"])
            k = self.acts[0][1]
            x1, y1 = k.screen(self.t_catch, k.joints(self.t_catch)[0]["hN"])
            x = x0 + (x1 - x0) * _ease(u) + math.sin(u * 9.5) * 9 * (1 - u) * d
            y = y0 + (y1 - y0) * (u ** 1.15)
            a = math.cos(u * 9.5) * 0.8
            loose(f, [(x * z + ox, y * z + oy, self.K * z, lambda i: ribbon(i, [((q - 2.5) * 2.6 * math.cos(a) + math.sin(q * 1.3 + t * 6) * 0.6,
                                                                                 (q - 2.5) * 2.6 * math.sin(a) + math.cos(q * 1.5 + t * 5) * 1.3) for q in range(6)], SASH))])
        self._petals(f, t, cam, SASH * np.maximum(self.tint, 0.7), 9)
        _grass(f, 0, W, self.fy * z + oy + 6, self.gcol, np.random.default_rng(self.seed + 5), t, 90)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== memory
class Memory(Campfire, _Story):
    """The campfire again, but he has her ribbon in his hand."""
    K = 1.1

    def _act(self, k, warm, dur):
        d = self.d
        self._oath(d)
        s = dur / 18.0
        T = lambda u: u * s  # noqa: E731
        self.t_come, self.t_touch = T(3.4), T(11.4)
        k.to(0, 0.01, "l", hand=(13.0, -13.0), off=(12.0, -15.0), lean=0.22, head=0.40)          # looking at what he holds
        k.to(T(3.6), T(4.6), "s", head=0.0, lean=0.10)                                         # the sparks have a shape
        her = self.her = Lady(self.fy + 1, -d, self.K * 0.95, tint=(1.12, 0.92, 0.66), rim="#fff0c0", wind=0.25 * d, seed=0.4, robe="#c89a6a",
                              x=self.fire + d * 40, hand=(4.0, -16.0), off=(5.0, -15.0), head=0.10)
        her.to(T(4.8), T(8.2), "s", x=self.fire + d * 4)
        her.to(T(5.0), T(6.4), "s", hand=(9.0, 2.0), off=(-4.0, -12.0), lean=-0.06, head=-0.14)     # a step of a dance
        her.to(T(6.6), T(8.0), "s", hand=(5.0, -14.0), off=(6.0, -13.0), lean=0.05, head=0.24)
        m = (self.x + d * 33, self.fy - 34 * self.K)
        her.to(T(8.6), T(10.4), "s", hand=her.reach(T(8.6), *m), lean=0.10, head=0.34)
        sx, sy = k.shoulder(T(9.0), lean=0.16)
        k.to(T(9.0), self.t_touch, "s", lean=0.16, hand=((m[0] - self.x) * d / k.K - sx, (self.fy - m[1]) / k.K - sy), head=0.02)  # so does he
        k.to(self.t_touch + 0.1, self.t_touch + 0.3, "o", shake=0.7)
        k.to(self.t_touch + 1.6, self.t_touch + 3.0, "s", hand=(12.0, -13.0), shake=0.0, lean=0.24, head=0.50)
        k.to(dur - 2.0, dur - 0.9, "s", head=-0.22, lean=0.04)                                    # up, to the beacon
        self.flare = dur - 2.8
        her.bake(dur)
        r = self.rng
        self.sparks = [(r.uniform(-10, 10) * (1.25 - y / 70), y, r.uniform(0, 6.3), r.uniform(0.5, 1.5)) for y in r.uniform(0, 68, 230)]
        self.sips, self.star = [], 1e9
        self.cam.to(T(3.0), T(5.0), 1.35, (self.x + self.fire) / 2 + d * 6, self.fy - 34)
        self.cam.to(self.t_touch + 1.8, self.t_touch + 4.0, 1.0)
        self.events += [(T(0.4), "sigh"), (T(4.0), "chime"), (T(8.4), "heart", T(3.6)), (self.t_touch, "gasp"), (self.t_touch + 2.4, "sigh"), (dur - 3.4, "cloth")]

    def _mug(self, ink, j, t):  # not a mug tonight
        x, y = j["hN"]
        ribbon(ink, [(x + math.sin(t * 2.2 - q) * 0.35 * q, y - q * 2.3) for q in range(6)], SASH)

    def _back(self, f, t):
        self._burn(f, t)

    def _over(self, f, t, cam):
        t0, t1 = self.t_come, self.t_touch
        a = min(_ease((t - t0) / 1.8), 1 - _ease((t - t1) / 1.5)) * 0.80
        z, ox, oy = cam
        if a > 0.01:
            g = f.copy()
            self.her.draw(g, t, cam=cam, shadow=False)
            m = np.abs(g - f).sum(-1) > 1
            hx, hy = self.her.screen(t, (0, 34))
            self.bg._glow(f, hx * z + ox, hy * z + oy, 62 * z, rgb("#ffb050"), 0.26 * a)
            f[m] = f[m] * (1 - a) + np.minimum(g[m] * 1.12 + np.array([26, 10, 0]), 255) * a
        for sx, sy, ph, sp in self.sparks:  # she gathers out of the fire's sparks, and goes back into them
            if t0 - 0.8 < t < t0 + 1.9:
                u = _ease((t - t0 + 0.8) / 2.4)
                x0, y0 = self.her.screen(t, (sx, sy))
                x = (self.fire + math.sin(ph) * 6) * (1 - u) + x0 * u + math.sin(t * 4 + ph) * 3 * (1 - u)
                y = (self.fy - 10 - 20 * sp * (t - t0 + 0.8)) * (1 - u) + y0 * u
                al = min(1.0, (t0 + 1.9 - t) * 2.5) * min(1.0, (t - t0 + 0.8) * 3)
            elif t1 < t < t1 + 4.5:
                v = t - t1
                x0, y0 = self.her.screen(t1, (sx, sy))
                x, y = x0 + math.sin(v * 1.7 + ph) * 5 * v - self.d * 2 * v, y0 - sp * (9 * v + 5 * v * v)
                al = max(0.0, 1 - v / (2.4 + 2 * (sp - 0.5))) * min(1.0, v * 3)
            else:
                break
            if al > 0:
                hot = 0.5 + 0.5 * math.sin(t * 9 + ph)
                _px(f, x * z + ox, y * z + oy, np.array([255, 170 + 70 * hot, 70 + 110 * hot], np.float32), al)


__all__ = ["Parting", "Balcony", "Memory", "Lady"]
