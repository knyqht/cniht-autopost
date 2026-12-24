"""A jointed knight for the 2D scenes: a side-view body with real limbs (hips, knees, elbows, spine, head),
moved by eased keyframes, feet that stay planted and take proper steps, breathing, and a cape that swings
with him. He can be wounded (blood on armour and blade) but his face is never seen: what he feels shows in how he holds himself.
Drawn larger and reduced to crisp pixels, finer than the scenery's (FINE), so motion stays smooth.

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

SS = 3            # drawn this many times larger, then reduced
HZ = 60           # steps per second of the body simulation
THIGH, SHIN, UPPER, FORE = 18.0, 17.5, 13.0, 12.5
HIP, SPINE, ANKLE = 37.0, 20.0, 2.6
BLADE, GRIP = 36.0, 7.0

# Our knight always wears the blackish suit, helmet on; only his cloth changes; the helmet is plain, no plume.
LOOKS = [
    dict(steel="#41434f", cloth="#8e2428", emblem="#d8a848"),
    dict(steel="#3e4250", cloth="#28406e", emblem="#c8ccd8"),
    dict(steel="#434148", cloth="#4c2a5c", emblem="#d8a848"),
    dict(steel="#40424a", cloth="#2c2c36", emblem="#b8bcc8"),
]
# the ones he fights: lighter armour, so the two are easy to tell apart
RIVALS = [
    dict(steel="#a9aebb", cloth="#2e7446", emblem="#f4f0e0"),
    dict(steel="#7f8c94", cloth="#7a4a22", emblem="#f0e4c8"),
    dict(steel="#8e98a8", cloth="#b8b0a0", emblem="#5a6a8a"),
]
BLOOD, BLOOD_D = rgb("#c01c26"), rgb("#7c0e18")

DEFAULT = dict(x=0.0, dy=0.0, crouch=2.0, hipx=0.0, lean=0.03, twist=0.0, head=0.0, hand=(6.0, -20.0), off=(2.0, -23.0),
               two=0.0, sang=-1.2, fore=1.0, stance=6.0, fN=(6.0, 0.0), fF=(-6.0, 0.0), fw=0.0, toe=0.0,
               eye=1.0, puff=1.0, shake=0.0, visor=0.0)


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

    def __init__(self, ground, facing=1, look=0, scale=1.0, cape=True, sword=True, seed=0, wind=0.0,
                 tint=(1, 1, 1), rim=None, light=(-0.5, -0.8), **pose):
        self.ground, self.d, self.K = float(ground), facing, scale
        self.cape, self.wind, self.seed = cape, wind, seed
        lk = look if isinstance(look, dict) else LOOKS[look % len(LOOKS)]
        tint = np.maximum(np.asarray(tint, np.float32), 0.42)
        self.c = {k: rgb(v) * tint for k, v in lk.items()}
        self.c.update(blade=rgb("#e6eaf4") * np.maximum(tint, 0.7),
                      grip=rgb("#5a3a24") * tint, gold=rgb("#d0a448") * tint, dark=rgb("#17151c"))
        self.rim = None if rim is None else rgb(rim)
        n = math.hypot(*light)
        self.light = (light[0] / n, light[1] / n)
        self.tr = {k: Track(pose.get(k, v)) for k, v in DEFAULT.items()}
        self.sword_until = 1e9 if sword else -1.0   # when the sword leaves his hand
        self.sword_from = -1.0
        self.pierced = False
        self.wounds = []     # (time, (forward, up) on the torso from the hip, size)
        self.bloody = 1e9    # when his blade gets blood on it
        self.wiped = 1e9     # when that has dripped off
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
                    eye=g("eye"), visor=g("visor"), feet=[tuple(f) for f in feet])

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
            j["cape"] = chain - [xs[i], 0]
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

    def blood_on_blade(self, t):
        if t < self.bloody:
            return 0.0
        return min(1.0, max(0.35, 1 - 0.65 * (t - self.wiped) / 3)) if t > self.wiped else 1.0

    def body_point(self, t, p):
        """A point of his torso (forward, up from the hip) on the picture, however he leans or lies."""
        j, _ = self.joints(t)
        return self.screen(t, (j["hip"][0] + j["fw"][0] * p[0] + j["up"][0] * p[1], j["hip"][1] + j["fw"][1] * p[0] + j["up"][1] * p[1]))

    def draw(self, f, t, shadow=True, unit=255.0, lit=1.0, cam=(1.0, 0.0, 0.0), arm=False):
        """Draw him onto float frame f (values 0..unit). cam: zoom and offset, picture = point * zoom + offset.
        arm: only his near arm, to lay it over somebody he holds."""
        j, x = self.joints(t)
        z, ox, oy = cam
        K, d = self.K * z, self.d
        ox += d * x * K
        cx = ox + d * j["hip"][0] * K
        gy = self.ground * z + oy - float(self.tr["dy"].at(t)) * K
        R = int(82 * K)
        x0, y0 = int(cx) - R, int(gy) - int(110 * K)
        w, h = 2 * R, int(110 * K) + int((8 + max(0.0, -min(q[1] for q in j["feet"]))) * K)      # a leg may hang over an edge
        if shadow and not arm:
            ell(f, cx, self.ground * z + oy + 0.5, (13 + abs(j["up"][0]) * 14) * K, 2.6 * K, 0.42)
        ink = Ink(w, h, lambda p: ((ox + d * p[0] * K - x0) * SS, (gy - p[1] * K - y0) * SS), K * SS, self.light, d)
        if arm:
            self._arm(ink, j)
        else:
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
        k.limb(T(0, 20), (j["neck"][0], j["neck"][1] + 1), 3.0, 2.7, stF)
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
        for t0, (wa, wb), size in self.wounds:  # blood spreads over the plates and runs down
            if t >= t0:
                u = min((t - t0) / 5, 1) ** 0.6
                p = T(wa, wb)
                k.disc(p, (0.9 + 1.7 * u) * size, BLOOD_D)
                for q, ln in ((-1.3, 7), (0.3, 12), (1.5, 5)):
                    s0 = T(wa + q * size * 0.8, wb)
                    run = min(ln * u * size, max(s0[1] - 1.5, 0))
                    k.path([s0, (s0[0] - 0.4, s0[1] - run)], 1.3, BLOOD if q == 0.3 else BLOOD_D)
                k.disc(p, (0.5 + 0.9 * u) * size, BLOOD)
        self._head(k, j, t)
        # sword, then the near arm over it
        if has:
            sword(k, j["hN"], j["sang"], j["fore"], c, blood=self.blood_on_blade(t))
        if self.hold:
            self.hold(k, j, t)
        self._arm(k, j)

    def _arm(self, k, j):
        st = self.c["steel"]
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
        blink = (t + self.seed * 0.77) % 3.7 < 0.13
        hurt = min((t - self.wounds[0][0]) / 3, 1) if self.wounds else 0
        helmet(k, P, st, c, j["visor"], 0.0 if blink else j["eye"], hurt)


def helmet(k, P, st, c, up=0.0, eye=1.0, hurt=0.0):
    """A plain visored helmet; P maps head space (forward, up) to body space. His face is always hidden: only a glint
    of the eyes in the slit (eye 0 = shut), and blood running out of it when he is hurt. up tips the visor to drink."""
    k.disc(P(-0.6, 1.2), 7.0, st * 0.82)
    k.poly([P(*p) for p in ((-7.2, 1.5), (-6.6, -4), (-3.4, -6.6), (3.0, -7.0), (6.6, -3.8), (7.7, 0.0), (6.2, 3.4), (0, 5))], st * 0.82)
    k.disc(P(0.2, 2.2), 5.2, st)
    if up > 0.05:  # tipped up on its pivot: only shadow inside
        k.poly([P(*p) for p in ((0.2, 4.4), (5.8, 3.8), (6.6, -0.4), (5.6, -4.4), (1.2, -4.8))], c["dark"])
        r = up * 1.25
        cr, sr = math.cos(r), math.sin(r)
        base = P
        P = lambda a, b: base(a * cr - b * sr, a * sr + b * cr)  # noqa: E731
    k.poly([P(*p) for p in ((0.2, 4.4), (6.2, 3.8), (7.7, 0.1), (6.0, -4.2), (1.2, -4.8))], st * 1.08)
    k.path([P(1.0, 6.4), P(-3.4, 6.2)], 1.6, np.minimum(st * 1.3, 255))
    k.path([P(0.4, 4.6), P(1.4, -4.8)], 0.9, st * 0.55)
    k.path([P(2.2, 1.7), P(7.2, 1.2)], 1.5, c["dark"])       # eye slit
    if eye > 0.35 and up < 0.05:
        k.path([P(4.7, 1.45), P(6.0, 1.3)], 0.85, rgb("#dcd8c8") * min(0.55 + 0.45 * eye, 1))
    for q in range(3):                                      # breath holes, a slanted row
        k.disc(P(3.2 + q * 1.5, -2.6 + q * 0.55), 0.5, st * 0.4)
    k.disc(P(-1.0, 0.4), 1.3, c["gold"])
    if hurt > 0:
        k.path([P(3.4, 1.0), P(3.5, 1.0 - 4.6 * hurt)], 0.8, BLOOD)
        k.path([P(5.6, 0.6), P(5.4, 0.6 - 2.6 * hurt)], 0.7, BLOOD_D)


def sword(k, h, a, fore, c, buried=0.0, blood=0.0):
    """A sword held at h pointing along a; the guard sweeps forward in a V so it never reads as a cross."""
    ca, sa = math.cos(a) * fore, math.sin(a)
    P = lambda u, v: (h[0] + ca * u - math.sin(a) * v, h[1] + sa * u + math.cos(a) * v)  # noqa: E731
    k.path([P(-GRIP, 0), P(2.5, 0)], 1.9, c["grip"])
    k.disc(P(-GRIP - 0.6, 0), 1.7, c["gold"])
    tip = BLADE + 2.5 - buried
    k.poly([P(2.5, 1.35), P(tip - 5, 1.1), P(tip, 0), P(tip - 5, -1.1), P(2.5, -1.35)], c["blade"])
    k.poly([P(2.5, 0), P(tip - 4, 0), P(tip - 5, -1.1), P(2.5, -1.35)], c["blade"] * 0.72)
    if blood > 0:  # red from the point up, in uneven runs
        n = tip - 24 * blood
        k.poly([P(n + 5, 1.3), P(tip - 5, 1.2), P(tip, 0), P(tip - 5, -1.2), P(n, -1.3), P(n + 7, 0)], BLOOD)
        k.path([P(n + 9, -0.6), P(tip - 5, -0.6)], 0.8, BLOOD_D)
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
        box = self.im.getbbox()
        if box is None:
            return
        l, u = box[0] // SS - 2, box[1] // SS - 2       # only the part that is drawn on, with room for the outline
        w, h = -(-box[2] // SS) + 2 - l, -(-box[3] // SS) + 2 - u
        x0, y0 = x0 + l, y0 + u
        a = np.asarray(self.im.crop((l * SS, u * SS, (l + w) * SS, (u + h) * SS)), np.float32).reshape(h, SS, w, SS, 4)
        al = a[..., 3:] / 255
        cov = al.mean((1, 3))
        col = (a[..., :3] * al).mean((1, 3)) / np.maximum(cov, 1e-4)
        m = cov[..., 0] >= 0.42
        on = m.astype(np.float32)[..., None]    # sharpen: every tone a little further from its neighbours
        near = lambda q: sum(np.roll(np.roll(q, i, 0), j, 1) for i in (-1, 0, 1) for j in (-1, 0, 1))  # noqa: E731
        col = np.clip(col + (col - near(col * on) / np.maximum(near(on), 1)) * 0.6 * on, 0, 255)
        if rim is not None:  # edge light from the sky
            sx, sy = int(np.sign(round(self.light[0] * 1.4))), int(np.sign(self.light[1]))
            edge = m & ~np.roll(np.roll(m, -sy, 0), -sx, 1)
            col[edge] = col[edge] * 0.4 + rim * 0.6
        out = np.zeros_like(m)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
        out &= ~m
        H, W = f.shape[:2]
        X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
        if X1 <= X0 or Y1 <= Y0:
            return
        s = (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))
        reg = f[Y0:Y1, X0:X1]
        reg[out[s]] *= 0.32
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
