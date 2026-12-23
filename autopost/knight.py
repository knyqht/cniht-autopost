"""A jointed knight for the 2D scenes: a side-view body with real limbs (hips, knees, elbows, spine, head),
moved by eased keyframes, feet that stay planted and take proper steps, breathing, and a cape and plume
that swing with him. Drawn at 4x and reduced to crisp pixels, so motion stays smooth.

His gear is plain on purpose: no crosses or other religious signs. Sword guards sweep forward in a V,
the emblem is a diamond.

Pose values are in the knight's own space: x forward, y up, 0 at the ground under him; about 76 units tall.
Hands are given relative to the shoulder. Angles: 0 = straight ahead, + = up; leans: + = forward.
"""
from __future__ import annotations

import math
from bisect import bisect_right

import numpy as np
from PIL import Image, ImageDraw

from .art import rgb

SS = 4            # drawn this many times larger, then reduced
HZ = 60           # steps per second of the body simulation
THIGH, SHIN, UPPER, FORE = 18.0, 17.5, 13.0, 12.5
HIP, SPINE, ANKLE = 37.0, 20.0, 2.6
BLADE, GRIP = 36.0, 7.0

# Our knight always wears the blackish suit, helmet on; only his cloth and plume change.
LOOKS = [
    dict(steel="#41434f", cloth="#8e2428", plume="#c8342e", emblem="#d8a848", hair="#2a1e1a"),
    dict(steel="#3e4250", cloth="#28406e", plume="#3f6cc0", emblem="#c8ccd8", hair="#2a1e1a"),
    dict(steel="#434148", cloth="#4c2a5c", plume="#8a4aa8", emblem="#d8a848", hair="#2a1e1a"),
    dict(steel="#40424a", cloth="#2c2c36", plume="#b8242c", emblem="#b8bcc8", hair="#2a1e1a"),
]
# the ones he fights: lighter armour, so the two are easy to tell apart
RIVALS = [
    dict(steel="#a9aebb", cloth="#2e7446", plume="#e8c848", emblem="#f4f0e0", hair="#26201e"),
    dict(steel="#7f8c94", cloth="#7a4a22", plume="#e0a040", emblem="#f0e4c8", hair="#26201e"),
    dict(steel="#8e98a8", cloth="#b8b0a0", plume="#e8e4dc", emblem="#5a6a8a", hair="#26201e"),
]
SKIN, SKIN_D = rgb("#e0ac84"), rgb("#b47c5a")

DEFAULT = dict(x=0.0, dy=0.0, crouch=2.0, hipx=0.0, lean=0.03, twist=0.0, head=0.0, hand=(6.0, -20.0), off=(2.0, -23.0),
               two=0.0, sang=-1.2, fore=1.0, stance=6.0, fN=(6.0, 0.0), fF=(-6.0, 0.0), fw=0.0, toe=0.0,
               eye=1.0, smile=0.0, brow=0.0, puff=1.0, shake=0.0, visor=0.0)


def ease(u, kind="s"):
    u = min(max(u, 0.0), 1.0)
    if kind == "i":
        return u ** 2.3
    if kind == "o":
        return 1 - (1 - u) ** 2.3
    if kind == "l":
        return u
    return u * u * u * (10 - 15 * u + 6 * u * u)  # smooth, like a real reach


class Track:
    def __init__(self, v):
        self.t, self.v, self.k = [0.0], [np.asarray(v, float)], ["s"]

    def at(self, t):
        i = bisect_right(self.t, t)
        if i >= len(self.t):
            return self.v[-1]
        if i == 0:
            return self.v[0]
        a, b = self.t[i - 1], self.t[i]
        return self.v[i - 1] + (self.v[i] - self.v[i - 1]) * ease((t - a) / max(b - a, 1e-6), self.k[i])

    def to(self, t0, t1, v, kind):
        now = self.at(t0)
        n = bisect_right(self.t, t0 - 1e-6)  # a new move interrupts whatever was planned after it
        self.t, self.v, self.k = self.t[:n], self.v[:n], self.k[:n]
        self.t += [t0, max(t1, t0 + 1e-3)]
        self.v += [now, np.asarray(v, float)]
        self.k += ["l", kind]


def _ik(a, b, l1, l2, side):
    """Middle joint of a two-bone limb from a to b, and the end clamped to what the limb can reach."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    dist = math.hypot(dx, dy) or 1e-6
    ux, uy = dx / dist, dy / dist
    r = min(max(dist, abs(l1 - l2) + 0.5, 6.0), l1 + l2 - 0.15)
    k = (l1 * l1 - l2 * l2 + r * r) / (2 * r)
    h = math.sqrt(max(l1 * l1 - k * k, 0.0))
    return (a[0] + ux * k - uy * h * side, a[1] + uy * k + ux * h * side), (a[0] + ux * r, a[1] + uy * r)


class Knight:
    """One knight. Plan his moves with to(), call bake(dur) once, then draw(frame, t)."""

    def __init__(self, ground, facing=1, look=0, scale=1.0, helmet=True, cape=True, sword=True, seed=0, wind=0.0,
                 tint=(1, 1, 1), rim=None, light=(-0.5, -0.8), **pose):
        self.ground, self.d, self.K = float(ground), facing, scale
        self.helmet, self.cape, self.wind, self.seed = helmet, cape, wind, seed
        lk = look if isinstance(look, dict) else LOOKS[look % len(LOOKS)]
        tint = np.maximum(np.asarray(tint, np.float32), 0.42)
        self.c = {k: rgb(v) * tint for k, v in lk.items()}
        self.c.update(skin=SKIN * tint, skin_d=SKIN_D * tint, blade=rgb("#e6eaf4") * np.maximum(tint, 0.7),
                      grip=rgb("#5a3a24") * tint, gold=rgb("#d0a448") * tint, dark=rgb("#17151c"))
        self.rim = None if rim is None else rgb(rim)
        n = math.hypot(*light)
        self.light = (light[0] / n, light[1] / n)
        self.tr = {k: Track(pose.get(k, v)) for k, v in DEFAULT.items()}
        self.sword_until = 1e9 if sword else -1.0   # when the sword leaves his hand
        self.sword_from = -1.0
        self.pierced = False
        self.quiet = []      # moments (blade contacts) where idle sway must be still
        self.steps = []      # (time, screen x) of every footfall, for sound and dust
        self.hold = None     # hold(draw, joints, t): draws something in his hand, under the near arm

    # ------------------------------------------------------------ planning
    def to(self, t0, t1, kind="s", **pose):
        for k, v in pose.items():
            self.tr[k].to(t0, t1, v, kind)

    def get(self, k, t):
        return self.tr[k].at(t)

    def shoulder(self, t, **over):
        """Shoulder point in his own space for the pose at time t (feet planted), used to aim contacts."""
        g = lambda k: over[k] if k in over else float(self.get(k, t))  # noqa: E731
        lean = g("lean")
        return g("hipx") + math.sin(lean) * SPINE, HIP - g("crouch") + math.cos(lean) * SPINE

    # ------------------------------------------------------------ body
    def _solve(self, t, feet, breath):
        g = lambda k: float(self.tr[k].at(t))  # noqa: E731
        q = min([abs(t - c) for c in self.quiet] + [1.0])
        sway = min(q / 0.35, 1.0)
        s = self.seed
        puff = g("puff")
        lean = g("lean") + 0.012 * puff * breath
        hx = g("hipx") + 0.5 * math.sin(t * 1.3 + s) * sway
        hy = HIP - g("crouch") + 0.35 * breath * puff
        for fx, fy in feet:  # legs never stretch: the hips drop instead
            m = (THIGH + SHIN - 0.4) ** 2 - (fx - hx) ** 2
            hy = min(hy, fy + ANKLE + math.sqrt(max(m, 9.0)))
        tr = 0.5 * math.sin(t * 47 + s) * g("shake")
        up = (math.sin(lean), math.cos(lean))
        fw = (up[1], -up[0])
        tw = g("twist")
        T = lambda f, u: (hx + fw[0] * f + up[0] * u, hy + fw[1] * f + up[1] * u)  # noqa: E731
        lift = 0.45 * breath * puff
        shN, shF = T(-0.6 + tw, SPINE + lift), T(1.0 - tw, SPINE + lift)
        mid = T(0.0, SPINE)
        hand, off = self.tr["hand"].at(t), self.tr["off"].at(t)
        wob = sway * (0.6 + 0.4 * puff)
        hN = (mid[0] + hand[0] + 0.5 * math.sin(t * 2.1 + s) * wob + tr, mid[1] + hand[1] + 0.6 * breath * puff + tr)
        sang = g("sang") + (0.045 * math.sin(t * 2.7 + s * 2) + 0.02 * math.sin(t * 6.1 + s)) * wob + tr * 0.03
        two, fore = g("two"), g("fore")
        elN, hN = _ik(shN, hN, UPPER, FORE, -1)
        grip = (hN[0] - math.cos(sang) * 4.6 * fore, hN[1] - math.sin(sang) * 4.6)
        free = (mid[0] + off[0] + tr, mid[1] + off[1] + 0.5 * breath * puff)
        elF, hF = _ik(shF, (free[0] + (grip[0] - free[0]) * two, free[1] + (grip[1] - free[1]) * two), UPPER, FORE, -1)
        hip = (hx, hy)
        an = [(f[0], f[1] + ANKLE) for f in feet]
        hipN, hipF = (hx - 0.8, hy), (hx + 1.0, hy)
        knN, anN = _ik(hipN, an[0], THIGH, SHIN, 1)
        knF, anF = _ik(hipF, an[1], THIGH, SHIN, 1)
        ha = g("head") + 0.015 * math.sin(t * 0.9 + s) + lean * 0.35
        neck = T(0.3, SPINE + 3.0 + lift)
        hc = (neck[0] + math.sin(ha) * 6.6 + 0.6, neck[1] + math.cos(ha) * 6.6)
        return dict(hip=hip, up=up, fw=fw, shN=shN, shF=shF, elN=elN, elF=elF, hN=hN, hF=hF, hipN=hipN, hipF=hipF,
                    knN=knN, knF=knF, anN=anN, anF=anF, neck=neck, hc=hc, ha=ha, sang=sang, fore=fore,
                    capeA=T(-4.6, SPINE + 2.0), capeB=T(2.0, SPINE + 3.4), breath=breath * puff, toe=g("toe"),
                    eye=g("eye"), smile=g("smile"), brow=g("brow"), visor=g("visor"), feet=[tuple(f) for f in feet])

    def bake(self, dur):
        """Walk through the whole plan once: plant and step the feet, swing the cloth, note the footfalls."""
        n = int((dur + 0.5) * HZ) + 2
        K, d = self.K, self.d
        dt = 1 / HZ
        xs = np.array([float(self.tr["x"].at(i * dt)) for i in range(n)]) / K * d  # his own forward axis
        st = float(self.tr["stance"].at(0))
        pos = [xs[0] + st, xs[0] - st]
        swing = [None, None]
        ph = self.seed * 1.7
        self.frames, self.root = [], xs
        chain, vel = None, None
        plume, pv = None, None
        for i in range(n):
            t = i * dt
            look = min(i + int(0.17 * HZ), n - 1)
            st = float(self.tr["stance"].at(t))
            fw = float(self.tr["fw"].at(t))
            err = []
            for k, s in enumerate((1, -1)):
                goal = xs[look] + (xs[look] - xs[i]) * 0.5 + s * st
                err.append((abs(goal - pos[k]), k, goal))
            for e, k, goal in sorted(err, reverse=True):
                if swing[k] is None and fw < 0.5 and (e > 4.5 and swing[1 - k] is None or e > 17):
                    swing[k] = (t, pos[k], 0.17 + min(e, 24) * 0.006)
                    break
            feet = []
            for k, s in enumerate((1, -1)):
                y = 0.0
                if swing[k] is not None:
                    t0, a, L = swing[k]
                    u = (t - t0) / L
                    goal = err[0][2] if err[0][1] == k else err[1][2]
                    if u >= 1:
                        swing[k] = None
                        self.steps.append((t, xs[i] * K * d))
                        pos[k] = goal if abs(goal - pos[k]) < 6 else pos[k]
                    else:
                        pos[k] = a + (goal - a) * ease(u)
                        y = math.sin(math.pi * u) * min(2.0 + abs(goal - a) * 0.14, 5.0)
                ex = self.tr["fN" if k == 0 else "fF"].at(t)
                fx = (pos[k] - xs[i]) * (1 - fw) + ex[0] * fw
                feet.append((fx, y * (1 - fw) + ex[1] * fw))
                if fw > 0.98:
                    pos[k] = xs[i] + ex[0]
            ph += dt * (1.5 + 1.1 * min(float(self.tr["puff"].at(t)), 3))
            j = self._solve(t, feet, math.sin(ph))
            # cloth: a chain hung from the shoulders, with weight, drag and wind (in world units)
            A = np.array([j["capeA"][0] + xs[i], j["capeA"][1]])
            if chain is None:
                chain = A + np.array([[-0.8 * q, -5.4 * q] for q in range(9)])
                vel = np.zeros_like(chain)
                P0 = np.array([j["hc"][0] + xs[i], j["hc"][1] + 7])
                plume = P0 + np.array([[-2.2 * q, 0.5 * q] for q in range(6)])
                pv = np.zeros_like(plume)
            gust = -self.wind * d * (0.75 + 0.35 * math.sin(t * 1.9 + self.seed) + 0.2 * math.sin(t * 4.3))
            for q in range(1, 9):
                fl = math.sin(t * 7 - q * 0.8 + self.seed) * (0.3 + abs(gust) * 0.35) * q
                vel[q] = vel[q] * 0.93 + np.array([gust * -26, -230 + fl * 9]) * dt
            sp = np.hypot(vel[:, 0], vel[:, 1])[:, None]
            vel *= np.minimum(1, 150 / np.maximum(sp, 1e-6))  # heavy cloth: it swings, it doesn't whip
            chain[1:] += vel[1:] * dt
            old = chain.copy()
            chain[0] = A
            for _ in range(3):
                for q in range(1, 9):
                    v = chain[q] - chain[q - 1]
                    chain[q] = chain[q - 1] + v * (5.4 / (np.hypot(*v) + 1e-6))
                    back = A[0] - 1.0 + (j["hip"][0] - j["capeA"][0]) * min(q / 4, 1) * 0.9
                    if j["up"][1] > 0.4:
                        chain[q][0] = min(chain[q][0], back - q * 0.25)
                    chain[q][1] = max(min(chain[q][1], A[1] + 1.0 - q * 0.5), 0.4)
            vel[1:] += (chain[1:] - old[1:]) / dt * 0.4
            H0 = np.array([j["hc"][0] + xs[i] - 1.0 + math.sin(j["ha"]) * 7, j["hc"][1] + math.cos(j["ha"]) * 7])
            pv = pv * 0.9 + np.array([gust * -20, -110]) * dt
            plume[1:] += pv[1:] * dt
            old = plume.copy()
            plume[0] = H0
            root = np.array([-math.cos(j["ha"]) - 0.1, 0.55])
            for q in range(1, 6):
                want = plume[q - 1] + root * 2.7 if q < 3 else plume[q]
                plume[q] = plume[q] * 0.75 + want * 0.25
                v = plume[q] - plume[q - 1]
                plume[q] = plume[q - 1] + v * (2.7 / (np.hypot(*v) + 1e-6))
            pv[1:] += (plume[1:] - old[1:]) / dt * 0.5
            j["cape"] = chain - [xs[i], 0]
            j["plume"] = plume - [xs[i], 0]
            self.frames.append(j)
        self.steps.sort()
        return self

    # ------------------------------------------------------------ drawing
    def joints(self, t):
        i = min(max(int(round(t * HZ)), 0), len(self.frames) - 1)
        return self.frames[i], self.root[i]

    def screen(self, t, p):
        """A point of his own space on the picture."""
        _, x = self.joints(t)
        return self.d * (x + p[0]) * self.K, self.ground - (p[1] + float(self.tr["dy"].at(t))) * self.K

    def sword_line(self, t):
        j, _ = self.joints(t)
        h = j["hN"]
        c, s = math.cos(j["sang"]), math.sin(j["sang"])
        return self.screen(t, h), self.screen(t, (h[0] + c * (BLADE + 2.5) * j["fore"], h[1] + s * (BLADE + 2.5)))

    def draw(self, f, t, shadow=True, unit=255.0, lit=1.0):
        """Draw him onto float frame f (values 0..unit)."""
        j, x = self.joints(t)
        K, d = self.K, self.d
        cx = d * (x + j["hip"][0]) * K
        gy = self.ground - float(self.tr["dy"].at(t)) * K
        R = int(82 * K)
        x0, y0 = int(cx) - R, int(gy) - int(110 * K)
        w, h = 2 * R, int(110 * K) + int(8 * K)
        if shadow:
            ell(f, cx, self.ground + 0.5, (13 + abs(j["up"][0]) * 14) * K, 2.6 * K, 0.42)
        ink = Ink(w, h, lambda p: ((d * (x + p[0]) * K - x0) * SS, (gy - p[1] * K - y0) * SS), K * SS, self.light, d)
        self._paint(ink, j, t)
        ink.stamp(f, x0, y0, self.rim, unit, lit)

    def _paint(self, k, j, t):
        c = self.c
        st, stF = c["steel"], c["steel"] * 0.68
        cloth, clothF = c["cloth"], c["cloth"] * 0.66
        T = lambda a, b: (j["hip"][0] + j["fw"][0] * a + j["up"][0] * b, j["hip"][1] + j["fw"][1] * a + j["up"][1] * b)  # noqa: E731
        has = self.sword_from <= t < self.sword_until
        if self.cape:
            ch = j["cape"]
            inner = [np.array(j["capeB"]) * (1 - q / 8) + (ch[q] + np.array([4.5 + q * 0.35, 1.2])) * (q / 8) for q in range(9)]
            outer = [tuple(p) for p in ch]
            k.poly(outer + [tuple(p) for p in inner[::-1]], cloth * 0.74)
            for u, m in ((0.33, 0.58), (0.7, 0.92)):
                k.path([tuple(ch[q] * (1 - u) + inner[q] * u) for q in range(1, 9)], 1.5, cloth * m)
            k.path(outer, 1.1, cloth * 1.0)
        # far arm, far leg
        k.limb(j["shF"], j["elF"], 3.0, 2.5, stF)
        k.limb(j["elF"], j["hF"], 2.7, 2.0, stF)
        k.disc(j["elF"], 2.7, stF * 1.08)
        if self.pierced:  # the blade that passed through, coming out of his back
            a, b = T(-5, 15.0), T(-24, 11.0)
            k.path([a, b], 2.3, c["blade"] * 0.8)
            k.path([a, b], 0.9, c["blade"])
        k.disc(j["hF"], 2.4, stF * 0.9)
        self._leg(k, j["hipF"], j["knF"], j["anF"], j, 1, stF, clothF)
        # near leg and torso
        self._leg(k, j["hipN"], j["knN"], j["anN"], j, 0, st, cloth)
        br = 1 + 0.035 * j["breath"]
        k.limb(T(0, 20), (j["neck"][0], j["neck"][1] + 1), 3.0, 2.7, stF if self.helmet else c["skin_d"])
        body = [(-5.2, 0), (-5.6, 8), (-6.6 * br, 15), (-5.6, 21), (-2, 23.4), (3, 23), (6.0 * br, 19), (7.4 * br, 13), (6.2, 6), (5.2, 0)]
        k.poly([T(*p) for p in body], st * 0.80)
        k.poly([T(*p) for p in ((-3.6, 9), (-4.4, 15), (-3, 21), (2.5, 21.6), (5.2 * br, 18), (6.2 * br, 13), (4.6, 8))], st)
        k.poly([T(*p) for p in ((2.0, 13), (3.0, 19.5), (4.4 * br, 17.6), (5.2 * br, 13.2))], np.minimum(st * 1.22, 255))
        k.path([T(-5.4, 6.8), T(6.0, 6.8)], 1.0, st * 0.55)
        k.path([T(-5.4, 3.6), T(5.6, 3.6)], 1.0, st * 0.6)
        k.poly([T(1.4, 17.6), T(3.2, 14.8), T(1.4, 12), T(-0.4, 14.8)], c["emblem"])  # a plain diamond
        k.path([T(-5.6, 0.6), T(5.6, 0.6)], 2.2, c["grip"])
        k.disc(T(4.4, 0.6), 1.3, c["gold"])
        if self.pierced:  # hilt at the front, over the heart
            a = T(5.5, 16.6)
            b = T(15.5, 18.6)
            k.path([a, b], 2.3, c["blade"])
            k.path([T(17.4, 22.6), b, T(18.7, 14.9)], 1.9, c["gold"])
            k.path([b, T(23, 20.1)], 2.0, c["grip"])
            k.disc(T(23.6, 20.2), 1.8, c["gold"])
        self._head(k, j, t)
        # sword, then the near arm over it
        if has:
            sword(k, j["hN"], j["sang"], j["fore"], c)
        if self.hold:
            self.hold(k, j, t)
        k.limb(j["shN"], j["elN"], 3.3, 2.8, st * 0.94)
        k.limb(j["elN"], j["hN"], 3.0, 2.2, st)
        k.disc(j["elN"], 3.1, st * 1.1)
        k.disc(j["elN"], 1.2, st * 0.7)
        k.disc(j["hN"], 2.7, st * 0.82)
        k.disc((j["hN"][0], j["hN"][1] + 0.6), 1.6, st * 1.05)
        s = j["shN"]
        k.disc(s, 5.4, st * 0.62)
        k.disc((s[0], s[1] + 0.6), 4.7, st)
        k.disc((s[0] + 0.8, s[1] + 1.7), 2.4, np.minimum(st * 1.25, 255))

    def _leg(self, k, hip, kn, an, j, which, st, cloth):
        k.limb(hip, kn, 4.3, 3.4, st * 0.9)
        k.limb(kn, an, 3.5, 2.4, st)
        k.disc(kn, 3.6, st * 1.12)
        k.disc(kn, 1.4, st * 0.72)
        # boot: flat on the ground, heel up when the shin leans far forward, sole back when he kneels
        sx, sy = an[0] - kn[0], an[1] - kn[1]
        L = math.hypot(sx, sy) or 1
        sx, sy = sx / L, sy / L
        lying = max(0.0, -sy * -1 if sy > 0 else 0.0)
        flat = min(max((-sy - 0.25) / 0.45, 0), 1) * (1 - lying)
        foot = j["feet"][which][1]
        tilt = -0.09 * min(foot, 6) + j["toe"]
        px, py = -sy * (1 - flat) + flat * math.cos(tilt), sx * (1 - flat) + flat * math.sin(tilt)
        n = math.hypot(px, py) or 1
        px, py = px / n, py / n
        P = lambda a, b: (an[0] + px * a - py * b, an[1] + py * a + px * b)  # noqa: E731
        k.poly([P(-3, 2), P(-3.2, -2.5), P(8.4, -2.5), P(8.2, -0.9), P(3.2, 1.6)], st * 0.72)
        # cloth skirt over the thigh, following it
        dx, dy = kn[0] - hip[0], kn[1] - hip[1]
        m = math.hypot(dx, dy) or 1
        ux, uy = dx / m, dy / m
        q = lambda a, b: (hip[0] + ux * a - uy * b, hip[1] + uy * a + ux * b)  # noqa: E731
        k.poly([q(-3, -5.3), q(-3, 5.3), q(10.5, 5.6), q(12, 0), q(10, -5.8)], cloth)
        k.path([q(0, 1.6), q(10.5, 2)], 1.1, cloth * 0.72)
        k.path([q(10.3, 5.2), q(11.8, 0), q(9.8, -5.2)], 1.0, self.c["gold"] * (0.7 if which else 1))

    def _head(self, k, j, t):
        c = self.c
        ca, sa = math.cos(j["ha"]), math.sin(j["ha"])
        o = j["hc"]
        P = lambda a, b: (o[0] + ca * a + sa * b, o[1] - sa * a + ca * b)  # noqa: E731
        st = c["steel"]
        if self.helmet:
            pl = [tuple(p) for p in j["plume"]]
            for w, m in ((4.6, 0.7), (3.0, 1.0)):
                k.taper(pl, w, w * 0.45, c["plume"] * m)
            helmet(k, P, st, c, j["visor"])
            return
        hair, skin, sd = c["hair"], c["skin"], c["skin_d"]
        k.disc(P(-1.2, 1.4), 6.6, hair * 0.8)
        k.poly([P(*p) for p in ((-2.4, 5.6), (3.4, 6.2), (5.2, 4.0), (5.3, 1.9), (7.2, -0.7), (5.6, -1.5), (5.9, -2.9),
                                (5.4, -3.7), (5.2, -5.6), (3.4, -6.7), (0.2, -5.4), (-2.6, -2))], skin)
        k.poly([P(*p) for p in ((-2.6, 0), (0.6, -1.2), (2.0, -4.2), (4.8, -5.4), (3.4, -6.7), (0.2, -5.4), (-2.6, -2.4))], sd)
        k.disc(P(-1.8, -0.4), 1.5, skin * 0.92)  # ear
        fl = math.sin(t * 3 + self.seed) * 0.4 * min(self.wind + 0.3, 1.2)
        k.poly([P(*p) for p in ((5.6, 4.0), (4.6, 7.0), (0.5, 8.8), (-4.4, 7.4), (-7.4 - fl, 3), (-7.6 - fl, -2.2),
                                (-5.0, -4.4 + fl), (-3.4, -1.4), (-2.6, 2.2), (0.4, 3.6), (3.2, 3.4 + fl * 0.5))], hair)
        k.path([P(-5, 5), P(-1, 7), P(3, 6.2)], 1.1, np.minimum(hair * 1.6 + 14, 255))
        e = j["eye"]
        blink = (t + self.seed * 0.77) % 3.7 < 0.13
        if e > 0.35 and not blink:
            k.poly([P(2.5, 1.5), P(4.9, 1.6), P(4.9, 0.1), P(2.7, 0.1)], np.array([246, 242, 234], np.float32))
            k.poly([P(3.6, 1.6), P(4.9, 1.6), P(4.9, 0.0), P(3.6, 0.0)], rgb("#22242e"))
        else:
            k.path([P(2.4, 0.5), P(3.7, 0.0), P(5.0, 0.5)], 0.9, rgb("#4a2c22"))
        b = j["brow"]
        k.path([P(2.0, 2.9 + b * 0.9), P(5.1, 2.8 - b * 0.4)], 1.1, hair * 0.7)
        s = j["smile"]
        k.path([P(2.7, -3.4 + s * 1.2), P(4.1, -3.7), P(5.7, -3.3)], 1.0, rgb("#7a3a30"))
        if s > 0.4:
            k.disc(P(2.3, -2.0), 0.9, skin * 0.9 + np.array([22, 0, 0]))


def helmet(k, P, st, c, up=0.0):
    """A plain visored helmet; P maps head space (forward, up) to body space."""
    k.disc(P(-0.6, 1.2), 7.0, st * 0.82)
    k.poly([P(*p) for p in ((-7.2, 1.5), (-6.6, -4), (-3.4, -6.6), (3.0, -7.0), (6.6, -3.8), (7.7, 0.0), (6.2, 3.4), (0, 5))], st * 0.82)
    k.disc(P(0.2, 2.2), 5.2, st)
    if up > 0.05:  # visor lifted: his face in the opening, the visor swung up on its pivot
        k.poly([P(*p) for p in ((0.4, 4.0), (5.6, 3.6), (6.6, -0.4), (5.4, -4.4), (1.2, -4.8))], c["skin"] * 0.86)
        k.poly([P(*p) for p in ((0.4, 4.0), (5.6, 3.6), (5.8, 2.4), (0.6, 2.4))], c["skin_d"] * 0.6)
        k.path([P(3.2, 0.8), P(5.0, 0.8)], 1.1, c["dark"])
        k.path([P(3.4, -3.0), P(5.4, -2.8)], 0.8, rgb("#7a3a30"))
        r = up * 1.25
        cr, sr = math.cos(r), math.sin(r)
        base = P
        P = lambda a, b: base(a * cr - b * sr, a * sr + b * cr)  # noqa: E731
    k.poly([P(*p) for p in ((0.2, 4.4), (6.2, 3.8), (7.7, 0.1), (6.0, -4.2), (1.2, -4.8))], st * 1.08)
    k.path([P(1.0, 6.4), P(-3.4, 6.2)], 1.6, np.minimum(st * 1.3, 255))
    k.path([P(0.4, 4.6), P(1.4, -4.8)], 0.9, st * 0.55)
    k.path([P(2.2, 1.7), P(7.2, 1.2)], 1.5, c["dark"])       # eye slit
    for q in range(3):                                      # breath holes, a slanted row
        k.disc(P(3.2 + q * 1.5, -2.6 + q * 0.55), 0.5, st * 0.4)
    k.disc(P(-1.0, 0.4), 1.3, c["gold"])


def sword(k, h, a, fore, c, buried=0.0):
    """A sword held at h pointing along a; the guard sweeps forward in a V so it never reads as a cross."""
    ca, sa = math.cos(a) * fore, math.sin(a)
    P = lambda u, v: (h[0] + ca * u - math.sin(a) * v, h[1] + sa * u + math.cos(a) * v)  # noqa: E731
    k.path([P(-GRIP, 0), P(2.5, 0)], 1.9, c["grip"])
    k.disc(P(-GRIP - 0.6, 0), 1.7, c["gold"])
    tip = BLADE + 2.5 - buried
    k.poly([P(2.5, 1.35), P(tip - 5, 1.1), P(tip, 0), P(tip - 5, -1.1), P(2.5, -1.35)], c["blade"])
    k.poly([P(2.5, 0), P(tip - 4, 0), P(tip - 5, -1.1), P(2.5, -1.35)], c["blade"] * 0.72)
    k.path([P(6.2, 4.6), P(2.6, 0), P(6.2, -4.6)], 1.7, c["gold"])


def ell(f, cx, cy, rx, ry, a):
    """Soft ground shadow."""
    x0, x1 = max(int(cx - rx), 0), min(int(cx + rx) + 1, f.shape[1])
    y0, y1 = max(int(cy - ry), 0), min(int(cy + ry) + 1, f.shape[0])
    if x1 > x0 and y1 > y0:
        yy, xx = np.mgrid[y0:y1, x0:x1]
        m = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 < 1
        f[y0:y1, x0:x1][m] *= 1 - a


class Ink:
    """Draws shaded shapes at SS times the size, then stamps them as clean pixels with a dark outline."""

    def __init__(self, w, h, proj, unit, light=(-0.5, -0.8), d=1):
        self.im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        self.g = ImageDraw.Draw(self.im)
        self.w, self.h, self.p, self.u = w, h, proj, unit
        self.light = light

    @staticmethod
    def col(c):
        return tuple(int(min(max(v, 0), 255)) for v in c[:3]) + (255,)

    def poly(self, pts, c):
        self.g.polygon([self.p(q) for q in pts], fill=self.col(c))

    def disc(self, q, r, c):
        x, y = self.p(q)
        r *= self.u
        self.g.ellipse((x - r, y - r, x + r, y + r), fill=self.col(c))

    def path(self, pts, w, c):
        pp = [self.p(q) for q in pts]
        ww = max(int(w * self.u), 1)
        self.g.line(pp, fill=self.col(c), width=ww, joint="curve")
        r = ww / 2
        for x, y in (pp[0], pp[-1]):
            self.g.ellipse((x - r, y - r, x + r, y + r), fill=self.col(c))

    def taper(self, pts, w0, w1, c):
        n = len(pts) - 1
        for i in range(n):
            self.path(pts[i:i + 2], w0 + (w1 - w0) * i / n, c)

    def _cap(self, a, b, ra, rb, c):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        self.g.polygon([(a[0] + nx * ra, a[1] + ny * ra), (b[0] + nx * rb, b[1] + ny * rb),
                        (b[0] - nx * rb, b[1] - ny * rb), (a[0] - nx * ra, a[1] - ny * ra)], fill=c)
        for (x, y), r in ((a, ra), (b, rb)):
            self.g.ellipse((x - r, y - r, x + r, y + r), fill=c)

    def limb(self, a, b, ra, rb, c):
        """A rounded, plated limb: shadow side, body and a highlight toward the light."""
        a, b, ra, rb = self.p(a), self.p(b), ra * self.u, rb * self.u
        lx, ly = self.light
        c = np.asarray(c)
        self._cap(a, b, ra, rb, self.col(c * 0.66))
        s = 0.24
        self._cap((a[0] + lx * ra * s, a[1] + ly * ra * s), (b[0] + lx * rb * s, b[1] + ly * rb * s), ra * 0.76, rb * 0.76, self.col(c))
        s = 0.5
        self._cap((a[0] + lx * ra * s, a[1] + ly * ra * s), (b[0] + lx * rb * s, b[1] + ly * rb * s), ra * 0.24, rb * 0.24,
                  self.col(np.minimum(c * 1.25, 255)))

    def stamp(self, f, x0, y0, rim=None, unit=255.0, lit=1.0):
        a = np.asarray(self.im, np.float32).reshape(self.h, SS, self.w, SS, 4)
        al = a[..., 3:] / 255
        cov = al.mean((1, 3))
        col = (a[..., :3] * al).mean((1, 3)) / np.maximum(cov, 1e-4)
        m = cov[..., 0] >= 0.42
        if rim is not None:  # edge light from the sky
            sx, sy = int(np.sign(round(self.light[0] * 1.4))), int(np.sign(self.light[1]))
            edge = m & ~np.roll(np.roll(m, -sy, 0), -sx, 1)
            col[edge] = col[edge] * 0.4 + rim * 0.6
        out = np.zeros_like(m)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
        out &= ~m
        H, W = f.shape[:2]
        X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + self.w, W), min(y0 + self.h, H)
        if X1 <= X0 or Y1 <= Y0:
            return
        s = (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))
        reg = f[Y0:Y1, X0:X1]
        reg[out[s]] *= 0.45
        reg[m[s]] = np.clip(col[s][m[s]] * lit, 0, 255) * (unit / 255)


def loose(f, items, unit=255.0, rim=None, pad=34):
    """Draw things that are not in anybody's hand. items: list of (x, y, scale, fn(ink)) in picture pixels,
    fn drawing around (0, 0) with y up."""
    for x, y, K, fn in items:
        R = int((pad + 14) * K)
        x0, y0 = int(x) - R, int(y) - R
        ink = Ink(2 * R, 2 * R, lambda p: ((x + p[0] * K - x0) * SS, (y - p[1] * K - y0) * SS), K * SS)
        fn(ink)
        ink.stamp(f, x0, y0, rim, unit)
