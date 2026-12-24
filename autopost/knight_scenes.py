"""Scenes acted out by the jointed knights in knight.py (same interface as art.Scene: render(t) -> uint8 frame).

  Duel        a fight that is different every time: cuts, thrusts, parries, dodges, a bind where they push
              against each other. Blows get through: blood, a fall, getting up again. It always ends in one of
              these (ENDINGS): mercy, win, rise (cut down, he stands and walks on), fists (both swords lost)
              or slain (he is run through and dies).
  Rest        he sits down by his sword and lies back in the grass to look at the sky.
  Vista       a sword through his heart, he walks to the edge of a cliff and opens his arms to a huge sky.
  KnightRoom  an evening off: in his chair at the computer, typing, stretching, sipping from a mug.
"""
from __future__ import annotations

import math

import numpy as np

from .art import W, Scene, bayer, noise, rgb
from .knight import BLADE, LOOKS, RIVALS, Knight, ell, loose, sword
from .caves import Cave
from .pixels import FINE, fine
from .realms import World, _gradient, _px, _rect
from .stagecraft import Blood, Camera

RIM = {"golden": "#fff0c0", "autumn": "#ffe0a8", "sunset": "#ffb070", "dusk": "#e8a0b8", "night": "#8aa8e8",
       "dawn": "#ffe0c8", "overcast": "#d8e0e8", "dungeon": "#ffb868"}


def _grass(f, x0, x1, y, col, rng, t, n, h=(3, 8)):
    """Blades of grass in front of him, swaying."""
    s = f.shape[1] // W
    for _ in range(n):
        x, hh, ph = rng.uniform(x0, x1), rng.uniform(*h), rng.uniform(0, 6)
        c = col * rng.uniform(0.75, 1.25)
        yy = y + rng.uniform(-1, 3) * s
        for k in range(int(hh)):
            _px(f, (x + math.sin(t * 1.6 + ph + x * 0.05) * (k / hh) ** 2 * 2.2) * s, yy - k * s, np.minimum(c, 255))


def _field(seed, height, mood, subject, season):
    """An open landscape with firm ground: no lake under his feet."""
    for k in range(12):
        sc = Scene(seed + k * 101, height, mood=mood, subject=subject, season=season)
        if sc.shore is None and not sc.water:
            break
    return sc


# =========================================================================== duel
PLOW = dict(hand=(9.0, -11.0), sang=0.72, lean=0.10, crouch=4.5, twist=0.5, two=1.0, head=0.05, fore=1.0)
ROOF = dict(hand=(0.0, 5.0), sang=1.95, lean=0.04, crouch=4.0, twist=-1.5, two=1.0, head=0.08, fore=1.0)
GUARDS = [PLOW, PLOW, ROOF]
# wind-up pose, height of the contact, attacker's and defender's blade angles there, distance between them
CUTS = {
    "high": (dict(hand=(-3.0, 9.0), sang=2.45, lean=-0.08, twist=-3.0, crouch=2.5), 61, 0.80, 1.20, 57),
    "side": (dict(hand=(-6.0, 1.0), sang=2.95, lean=-0.04, twist=-3.5, crouch=4.0), 50, 0.36, 1.35, 58),
    "low": (dict(hand=(-9.0, -13.0), sang=-2.55, lean=0.06, twist=-4.0, crouch=7.0), 33, -0.12, -0.80, 58),
    "thrust": (dict(hand=(-6.0, -5.0), sang=0.06, lean=0.02, twist=-3.5, crouch=6.0), 53, 0.10, 1.25, 64),
}


FISTS = dict(hand=(14.0, -3.0), off=(11.0, -5.0), two=0.0, lean=0.12, crouch=5.0, twist=1.0, head=0.1)
ENDINGS = {"mercy": 10.0, "win": 10.4, "rise": 11.6, "fists": 10.6, "slain": 10.2}  # seconds each needs
PAIN = dict(eye=0.0, shake=0.8)   # eyes shut, trembling
GRIM = dict(eye=1.0, shake=0.0)
WOUNDS = [(3.6, 13.5), (0.6, 7.0), (-1.0, 17.0)]


class Duel(World):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0, how: str | None = None):
        super().__init__(seed, height, mood)
        rng = self.rng
        self.season, self.sound, self.dur = season, "battle", dur
        self.indoor = mood == "dungeon"
        if self.indoor:
            self.bg = Cave(seed, height, dur, str(rng.choice(["gems", "gems", "mushrooms", "gate", "fire"])), visitor=False)
            self.tint = np.array([0.92, 0.8, 0.74], np.float32)
        else:
            self.bg = _field(seed, height, mood, str(rng.choice(["castle", "castle", "none"])), season)
            self.tint = np.maximum(self.bg.tint, 0.55)
        self.horizon, self.ground_y = self.bg.horizon, self.bg.ground_y
        self.fy = int(height * 0.83)
        self.fx = ["embers"] if self.indoor or mood in ("sunset", "night", "dusk") and rng.random() < 0.6 else \
            (["fog"] if mood in ("overcast", "dawn") else ["motes"])
        self.focus = (W // 2, self.fy - 40)
        hero, rival = int(rng.integers(0, len(LOOKS))), RIVALS[int(rng.integers(0, len(RIVALS)))]
        i, j = (hero, rival) if rng.random() < 0.5 else (rival, hero)  # he may stand on either side
        self.mid, self.gap = W / 2, 80.0
        kw = dict(tint=self.tint, rim=RIM.get(mood), wind=float(rng.uniform(-0.8, 0.8)) * (0.15 if self.indoor else 1))
        self.A = Knight(self.fy, 1, i, seed=1.3, x=self.mid - self.gap / 2, stance=9.0, **PLOW, **kw)
        self.B = Knight(self.fy, -1, j, seed=4.1, x=self.mid + self.gap / 2, stance=9.0,
                        cape=j is hero or bool(rng.random() < 0.4), **ROOF, **kw)
        self.hits = []       # (time, x, y, strength)
        self.puffs = []      # dust (time, x, size)
        self.events = []
        self.lost = []       # swords out of hand: (t0, t1, x0, y0, a0, x1, a1, height of the arc, whose)
        self.hero = self.A if i is hero else self.B
        self.foe = self.B if self.hero is self.A else self.A
        self.how = how or str(rng.choice(list(ENDINGS)))
        self.blood, self.cam = Blood(self.fy, seed), Camera(height, 0.70)
        self.first = None    # who is drawn behind, when it matters
        self.bleeds = []     # (what, when, ...) worked out once the bodies have been moved
        self._plan()
        for k in (self.A, self.B):
            k.bake(dur)
            for tt, x in k.steps:
                self.events.append((tt, "step"))
                self.puffs.append((tt, x, 0.5))
        for kind, t, k, arg in self.bleeds:
            if kind == "blade":
                self.blood.blade(k, t, dur)
            elif kind == "burst":
                self.blood.burst(t, *k.body_point(t, arg), -k.d)
            elif kind == "drip":
                self.blood.drip(t, dur, lambda u, k=k, p=arg: k.body_point(u, p), 0.45, 0.12)
            else:  # a pool under him
                self.blood.pools.append((t, k.body_point(t + 0.6, (0, 10))[0], self.fy + 2, arg))
        self.events.sort(key=lambda e: e[0])

    # ------------------------------------------------------------ choreography
    def _place(self, t0, t1, gap=None, mid=None, kind="s"):
        """Move both to a new distance and middle point."""
        self.gap = self.gap if gap is None else gap
        self.mid = self.mid if mid is None else min(max(mid, 84), W - 84)
        self.A.to(t0, t1, kind, x=self.mid - self.gap / 2)
        self.B.to(t0, t1, kind, x=self.mid + self.gap / 2)

    def _aim(self, k, t0, t1, P, ang, kind, lean, crouch, **more):
        """Bring his blade onto point P (picture pixels) at t1, at the given blade angle."""
        px = k.d * (P[0] - (self.mid - k.d * self.gap / 2))
        py = self.fy - P[1]
        sx, sy = k.shoulder(t1, lean=lean, crouch=crouch, hipx=0.0)
        ca, sa = math.cos(ang), math.sin(ang)
        best = min(range(9, 35), key=lambda q: abs(math.hypot(px - ca * q - sx, py - sa * q - sy) - 19))
        k.to(t0, t1, kind, hand=(px - ca * best - sx, py - sa * best - sy), sang=ang, fore=1.0)
        k.to(t0, t1, "s", lean=lean, crouch=crouch, two=1.0, **more)

    def _guard(self, k, t0, t1, pose=None):
        k.to(t0, t1, "s", fw=0.0, hipx=0.0, shake=0.0, **(pose or GUARDS[int(self.rng.integers(0, 3))]))

    def _clash(self, t, P, power=1.0):
        self.hits.append((t, P[0], P[1], power))
        self.events += [(t, "clang" if power > 0.5 else "scrape"), (t - 0.17, "whoosh")]
        self.A.quiet.append(t)
        self.B.quiet.append(t)

    def _voice(self, k, t, what):
        """effort, pain or cry, in his own voice (the rival's recordings end in b)."""
        self.events.append((t, what if k is self.hero else what + "b"))

    def _look(self, t0, t1, z, k=None, dx=0.0, up=48.0):
        """Push the camera in on a knight, or back out."""
        x = W / 2 if k is None else self.mid - k.d * self.gap / 2 + dx
        self.cam.to(t0, t1, z, x, self.fy - up)

    def _strike(self, a, d, t, kind="high", wind=0.36, push=6.0, settle=True):
        """a cuts at d, who parries. Returns the moment of contact."""
        pose, hy, aa, da, gap = CUTS[kind]
        a.to(t, t + wind, "s", two=1.0, fore=1.0, **pose)
        tc = t + wind + 0.15
        self._place(t + wind * 0.35, tc, gap, self.mid + a.d * push)
        P = (self.mid + a.d * 1.0, self.fy - hy)
        self._aim(a, t + wind, tc, P, aa, "i", 0.24 if kind != "thrust" else 0.32, 7.0 if kind != "low" else 10.0, twist=3.5)
        self._aim(d, tc - 0.24, tc, P, da, "o", -0.05, 6.0 if kind != "low" else 8.0, twist=1.5)
        self._clash(tc, P)
        if self.rng.random() < 0.5:
            self._voice(a, tc - 0.2, "effort")
        # the blades bounce apart, his body gives with the blow
        a.to(tc, tc + 0.12, "o", hand=a.get("hand", tc) + np.array([-3.0, 1.5]), sang=aa + 0.35)
        d.to(tc, tc + 0.12, "o", hand=d.get("hand", tc) + np.array([-4.0, 0.0]), sang=da + 0.3, lean=-0.12)
        if settle:
            self._guard(a, tc + 0.14, tc + 0.52)
            self._guard(d, tc + 0.14, tc + 0.5)
        return tc

    def _exchange(self, a, d, t):
        tc = self._strike(a, d, t, str(self.rng.choice(["high", "side", "low", "thrust"])))
        self._place(tc + 0.2, tc + 0.7, 78)
        return tc + 0.75

    def _flurry(self, a, d, t):
        """Three quick cuts that drive him back."""
        order = [["high", "low", "side"], ["side", "high", "thrust"], ["low", "high", "high"]][int(self.rng.integers(0, 3))]
        for i, kind in enumerate(order):
            t = self._strike(a, d, t, kind, wind=0.36 if i == 0 else 0.25, push=9.0, settle=i == 2) + 0.13
        self._place(t + 0.1, t + 0.7, 82)
        return t + 0.75

    def _dodge(self, a, d, t):
        """The cut meets air: he hops back, then answers while the other is off balance."""
        a.to(t, t + 0.36, "s", two=1.0, **CUTS["high"][0])
        self._place(t + 0.2, t + 0.5, 62, self.mid + a.d * 4)
        d.to(t + 0.28, t + 0.5, "o", lean=-0.26, crouch=7.0, hand=(2.0, -9.0), sang=1.5, head=0.2)
        self._place(t + 0.34, t + 0.62, 84, self.mid + a.d * 8, "o")
        a.to(t + 0.36, t + 0.66, "i", hand=(15.0, -15.0), sang=-0.75, lean=0.42, crouch=10.0, twist=4.0)
        self.events.append((t + 0.42, "whoosh"))
        a.to(t + 0.72, t + 0.95, "s", hand=(9.0, -12.0), sang=0.2, lean=0.25)
        tc = self._strike(d, a, t + 0.62, "high", wind=0.3, push=10.0)
        self._place(tc + 0.2, tc + 0.7, 78)
        return tc + 0.75

    def _duck(self, a, d, t):
        """A wide cut at the head passes over him, and he comes up under it."""
        a.to(t, t + 0.36, "s", two=1.0, **{**CUTS["side"][0], "hand": (-5.0, 4.0)})
        self._place(t + 0.15, t + 0.5, 60)
        a.to(t + 0.36, t + 0.5, "i", sang=1.6, fore=0.35, hand=(8.0, 6.0), lean=0.2)
        a.to(t + 0.5, t + 0.66, "o", sang=0.12, fore=1.0, hand=(19.0, 4.0), twist=4.0)
        d.to(t + 0.22, t + 0.46, "s", crouch=19.0, lean=0.75, hand=(3.0, -10.0), sang=0.35, head=-0.35, twist=0.0)
        self.events.append((t + 0.42, "whoosh"))
        a.to(t + 0.7, t + 0.95, "s", hand=(7.0, -6.0), sang=0.7, lean=-0.05)
        tc = self._strike(d, a, t + 0.66, "low", wind=0.24, push=9.0)
        self._place(tc + 0.2, tc + 0.7, 80)
        return tc + 0.75

    def _bind(self, a, d, t, knee=False):
        """Blades locked, both push; one gives way. With knee, he is driven to the ground and fights back up."""
        tc = self._strike(a, d, t, "high", push=4.0, settle=False)
        L = 1.5 if knee else float(self.rng.uniform(1.0, 1.4))
        m0, t0 = self.mid, tc + 0.02
        n = 4
        for i in range(n):
            t1 = tc + L * (i + 1) / n
            self._place(t0, t1, 52, m0 + [3, -5, 5, -2][i] * a.d)
            down = [0.5, 1.0, 1.0, 0.75][i] if knee else 0.0
            P = (self.mid + a.d * (2 + 3 * down), self.fy - (60 - 13 * down) - [0, 2, -1, 1][i])
            lean = 0.27 + 0.05 * (i % 2)
            self._aim(a, t0, t1, P, 0.86 - 0.3 * down, "s", lean + 0.08 * down, 8 + 3 * down, twist=2.0, shake=1.0)
            self._aim(d, t0, t1, P, 1.05 - 0.25 * down, "s", (0.3 - 0.1 * (i % 2)) * (1 - down * 0.7), 8 + 12.5 * down,
                      twist=2.0, shake=1.0)
            if knee:
                d.to(t0, t1, "s", fw=1.0, fN=(10.0, 0.0), fF=(-15.0, 1.5))
            self.hits.append((t1 - 0.1, P[0], P[1], 0.35))
            t0 = t1
        self.events.append((tc + 0.12, "scrape"))
        if knee:
            self.events.append((tc + L * 0.45, "thud"))
            a, d = d, a  # he drives up from his knee and throws the other off
        self.events.append((t0 + 0.05, "whoosh"))
        a.to(t0, t0 + 0.2, "o", hand=(20.0, 2.0), sang=1.1, lean=0.32, crouch=6.0, shake=0.0, fw=0.0)
        self._place(t0, t0 + 0.42, 88, self.mid + a.d * 8, "o")
        d.to(t0 + 0.02, t0 + 0.3, "o", lean=-0.36, hand=(3.0, 8.0), sang=2.0, head=-0.1, crouch=5.0, shake=0.0, fw=0.0, twist=-3.0)
        self._guard(a, t0 + 0.35, t0 + 0.85)
        self._guard(d, t0 + 0.45, t0 + 1.0)
        self._place(t0 + 0.6, t0 + 1.1, 78)
        return t0 + 1.1

    def _circle(self, t, L):
        """They measure each other: small steps, changing guards, breathing."""
        r = self.rng
        self._place(t, t + L * 0.5, 84, self.mid + r.uniform(-9, 9))
        self._guard(self.A, t + 0.05, t + 0.5)
        self._guard(self.B, t + 0.2, t + 0.7)
        self._place(t + L * 0.5, t + L, 76, self.mid + r.uniform(-9, 9))
        return t + L

    def _hurt(self, k, t):
        """He has been cut: blood, a cry, and it shows on him."""
        p = WOUNDS[len(k.wounds) % len(WOUNDS)]
        k.wounds.append((t, p, 1.0))
        self.bleeds += [("burst", t, k, p), ("drip", t + 0.5, k, p)]
        self.events.append((t, "cut"))
        self._voice(k, t + 0.06, "pain")
        if k is self.hero:
            k.to(t + 0.02, t + 0.2, "o", **PAIN)

    def _through(self, a, d, t, thrust=False):
        """a's blade gets past the guard and into him. Returns the moment it lands."""
        a.to(t, t + 0.36, "s", two=1.0, fore=1.0, **CUTS["thrust" if thrust else "side"][0])
        self._voice(a, t + 0.3, "cry" if thrust else "effort")
        tc = t + 0.52
        self._place(t + 0.12, tc, 56, self.mid + a.d * 5)
        d.to(t + 0.2, tc, "o", hand=(8.0, 2.0), sang=1.9, lean=-0.06)  # his parry goes the wrong way
        px, py = self.gap - 3.0, 45.0 if thrust else 47.0  # the height of the wound
        ang, reach, lean = (0.04, 25.0, 0.34) if thrust else (0.12, 34.0, 0.24)
        sx, sy = a.shoulder(tc, lean=lean, crouch=7.0, hipx=0.0)
        a.to(t + 0.36, tc, "i", hand=(px - math.cos(ang) * reach - sx, py - math.sin(ang) * reach - sy), sang=ang, lean=lean,
             crouch=7.0, twist=4.0)
        self.events.append((tc - 0.16, "whoosh"))
        a.quiet.append(tc)
        self.bleeds.append(("blade", tc, a, None))
        if not thrust:  # the cut carries on, down and through
            a.to(tc, tc + 0.2, "o", hand=(13.0, -17.0), sang=-0.85, lean=0.3)
            a.to(tc + 0.35, tc + 0.9, "s", hand=(8.0, -17.0), sang=-0.55, two=0.0, off=(0.0, -23.0), lean=0.06, crouch=3.0, twist=0.0)
        return tc

    def _wound(self, a, d, t):
        """Cut open, he goes down on one knee, holds the wound, then pushes himself back up on his sword."""
        t = self._through(a, d, t)
        self._hurt(d, t)
        d.to(t, t + 0.25, "o", lean=-0.38, hand=(9.0, -4.0), sang=0.9, two=0.0, off=(9.0, -2.0), head=-0.25, twist=-2.0)
        self._place(t + 0.05, t + 0.7, 84, self.mid + a.d * 10, "o")
        d.to(t + 0.55, t + 1.05, "i", crouch=19.5, lean=0.42, head=0.5, twist=0.0)
        d.to(t + 0.55, t + 1.0, "s", fw=1.0, fN=(10.0, 0.0), fF=(-15.0, 1.5), hand=(14.0, -10.0), sang=-1.32, off=(5.0, -8.0), puff=3.2, shake=0.5)
        self.events += [(t + 1.0, "thud"), (t + 1.2, "breath", 1.6)]
        self.puffs.append((t + 1.0, self.mid + a.d * self.gap / 2, 0.8))
        if d is self.hero:
            self._look(t + 0.1, t + 1.1, 1.75, d)
        d.to(t + 1.5, t + 1.9, "s", head=-0.12, lean=0.3)  # he looks up at the man who did it
        d.to(t + 1.9, t + 2.1, "s", **GRIM)
        self._voice(d, t + 2.15, "effort")
        d.to(t + 2.1, t + 2.9, "s", crouch=5.0, lean=0.12, fw=0.0, shake=0.0, off=(5.0, -9.0))
        self._look(t + 2.2, t + 3.0, 1.0)
        self._guard(a, t + 2.5, t + 3.0)
        self._guard(d, t + 2.95, t + 3.4, PLOW)
        self._place(t + 2.7, t + 3.3, 78, W / 2)
        return t + 3.4

    def _plan(self):
        r = self.rng
        hero, foe, how = self.hero, self.foe, self.how
        win, lose = (foe, hero) if how == "slain" else (hero, foe)
        end = self.dur - ENDINGS[how]
        takes = dict(exchange=1.3, flurry=2.2, dodge=1.9, duck=1.9, bind=3.1, knee=3.2, wound=3.95)
        t = self._circle(0.0, 0.7)
        att = lose if r.random() < 0.5 else win
        bag, last, tries, cut = [], None, 0, False
        while t < end - 1.3 and tries < 60:
            tries += 1
            if not bag:
                bag = ["exchange", "flurry", "dodge", "duck", "bind", "knee"]
                r.shuffle(bag)
            room = end - t - takes["wound"]
            fits = [m for m in bag if takes[m] + 0.2 <= room]
            if not cut and room >= 0 and (last or not fits):  # nobody comes out of it unhurt
                mv, cut = "wound", True
                if how in ("win", "mercy", "fists"):
                    att = foe  # the one who wins has bled for it
            else:
                mv = bag.pop(bag.index(fits[-1])) if not cut and fits else bag.pop()
            if mv == last or t + takes[mv] > end:
                continue
            last = mv
            other = self.B if att is self.A else self.A
            if mv in ("bind", "knee"):
                t = self._bind(att, other, t, knee=mv == "knee")
            else:
                t = getattr(self, "_" + mv)(att, other, t)
            tired = 1 + 1.6 * t / end
            self.A.to(t - 0.3, t, puff=tired)
            self.B.to(t - 0.3, t, puff=tired)
            if r.random() < 0.55 and t + 1.0 + (0 if cut else takes["wound"]) < end:
                t = self._circle(t, float(r.uniform(0.6, 1.0)))
            if r.random() < 0.7:
                att = other
        self.end_at = t
        self._place(t, t + 0.5, 78, W / 2 - win.d * 14)  # room behind the loser for his retreat
        self.done = getattr(self, "_end_" + how)(win, lose, t)
        self.events.append((self.done - 3.0, "hush"))

    # ------------------------------------------------------------ endings
    def _loses_sword(self, l, t, x1, arc=46.0, flight=0.96, flat=False):
        """The sword leaves his hand at t and lands at x1, point down in the earth, or flat."""
        l.sword_until = t
        d = 1 if x1 > self.mid else -1
        a1 = (0.04 if d > 0 else math.pi - 0.04) if flat else -math.pi / 2 - 0.22 * d
        x0 = self.mid - l.d * (self.gap / 2 - 22)
        self.lost.append((t, t + flight, x0, self.fy - (40 if flat else 62), math.pi / 2 + 0.6 * d, x1, a1, arc, l))
        self.events += [(t + flight, "plate" if flat else "stick")]

    def _disarm(self, w, l, t):
        """Three quick cuts; the last takes the sword from his hand."""
        d = w.d
        t = self._strike(l, w, t + 0.35, "high", push=2.0, settle=False) + 0.14
        t = self._strike(w, l, t, "low", wind=0.24, push=5.0, settle=False) + 0.12
        t = self._strike(w, l, t, "high", wind=0.3, push=6.0, settle=False)
        self.hits.append((t + 0.02, *self.hits[-1][1:3], 1.4))
        self._loses_sword(l, t + 0.02, W / 2 - d * 90)  # over the winner's head, out of reach
        # a shove with the hilt; he reels back, arms out
        self._place(t + 0.12, t + 0.42, 44, self.mid + d * 5)
        w.to(t + 0.14, t + 0.36, "i", hand=(17.0, -3.0), sang=1.9, lean=0.36, crouch=8.0, twist=4.0)
        hit = t + 0.38
        self.events += [(hit, "punch"), (hit, "plate")]
        self._voice(l, hit + 0.05, "pain")
        l.to(t + 0.05, hit, "o", hand=(9.0, 6.0), off=(12.0, 0.0), two=0.0, lean=-0.1)
        l.to(hit, hit + 0.22, "o", lean=-0.42, hand=(14.0, 9.0), off=(15.0, 1.0), head=0.45, twist=-3.0, crouch=6.0)
        self._place(hit, hit + 0.75, 74, self.mid + d * 14, "o")
        w.to(hit + 0.15, hit + 0.75, "s", lean=0.06, crouch=3.0, puff=2.6, **{k: PLOW[k] for k in ("hand", "sang", "twist")})
        return hit + 0.62

    def _knees(self, l, t):
        l.to(t, t + 0.55, "i", crouch=19.5, lean=0.34, hipx=0.0, head=0.5, twist=0.0)
        l.to(t, t + 0.45, "s", fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5))
        l.to(t, t + 0.6, "s", hand=(9.0, -15.0), off=(3.0, -21.0), two=0.0, puff=3.2)
        self.events.append((t + 0.5, "thud"))
        self.puffs.append((t + 0.5, self.mid - l.d * self.gap / 2, 1.0))
        return t + 0.75

    def _down(self, l, t):
        """Over onto his back. He hits the ground 0.76 s after t."""
        l.to(t, t + 0.5, "i", crouch=26.0, lean=-0.45, hipx=-4.0, hand=(9.0, 3.0), off=(10.0, -4.0), two=0.0, head=0.1, twist=0.0)
        l.to(t, t + 0.5, "s", fw=1.0, fN=(14.0, 0.0), fF=(9.0, 0.0))
        l.to(t + 0.5, t + 0.8, "i", crouch=31.5, lean=-1.50, hipx=-7.0, head=-1.05)
        l.to(t + 0.5, t + 1.1, "s", hand=(2.0, 9.0), off=(-14.0, -3.0), fN=(15.0, 0.0), fF=(24.0, 0.0), sang=0.1)
        self.events.append((t + 0.76, "thud"))
        self.puffs.append((t + 0.76, self.mid - l.d * (self.gap / 2 + 20), 1.6))
        l.to(t + 1.1, t + 1.6, "i", hand=(9.0, -1.5))
        return t + 1.1

    def _end_mercy(self, w, l, t):
        t = self._knees(l, self._disarm(w, l, t))
        # the point at his throat, a long moment, then it drops and a hand comes out instead
        self._place(t - 0.3, t + 0.3, 66)
        w.to(t - 0.2, t + 0.35, "s", hand=(12.0, -9.0), sang=-0.12, two=0.0, off=(-3.0, -20.0), lean=0.08, crouch=2.0, head=0.2)
        l.to(t, t + 0.5, "s", head=-0.3, lean=0.12)
        self._look(t, t + 1.0, 1.45, w, w.d * 26)
        self.events.append((t + 0.1, "breath", 2.2))
        t += 1.5
        w.to(t - 1.0, t - 0.7, "s", shake=0.9)  # the arm trembles: he could
        w.to(t, t + 0.8, "s", hand=(-3.0, -22.0), sang=-1.9, puff=1.4, shake=0.0)
        self._place(t + 0.3, t + 1.1, 47)
        w.to(t + 0.9, t + 1.6, "s", off=(20.0, -11.0), lean=0.3, crouch=6.0)
        l.to(t + 1.1, t + 1.8, "s", hand=(18.0, 5.0), head=-0.35)
        t += 1.95
        self.events += [(t - 0.15, "plate"), (t + 0.2, "peace", self.mood), (t + 0.9, "sigh")]
        l.to(t, t + 0.9, "s", crouch=3.0, lean=0.05, fw=0.0, head=0.0, hand=(20.0, -7.0), off=(1.0, -22.0), puff=1.6)
        w.to(t, t + 0.9, "s", lean=-0.06, crouch=3.0, off=(20.0, -7.0))
        t += 1.4
        w.to(t, t + 0.7, "s", lean=0.03, off=(3.0, -22.0))
        l.to(t, t + 0.7, "s", hand=(5.0, -21.0), head=0.45)  # a bow of the head
        return t + 1.0

    def _end_win(self, w, l, t):
        """The other falls. The winner stands over him, and what it cost him comes out: he sinks to his knee."""
        t = self._through(w, l, self._disarm(w, l, t) - 0.2)
        self._hurt(l, t)
        self._place(t + 0.05, t + 0.5, 74, None, "o")
        t = self._knees(l, t + 0.15)
        l.to(t, t + 0.55, "s", crouch=14.0, lean=0.5, hand=(9.0, -19.0), head=0.1)  # he tries to rise and cannot
        t += 0.65
        self._down(l, t)
        self.bleeds.append(("pool", t + 0.9, l, 18))
        l.to(t + 1.3, t + 2.6, "s", fN=(24.0, 0.0), puff=2.2)
        w.to(t + 0.4, t + 1.2, "s", hand=(6.0, -20.0), sang=-0.95, two=0.0, off=(4.0, -9.0), lean=0.16, crouch=4.0, head=0.4)
        w.to(t + 1.0, t + 1.3, "s", eye=1.0)
        self._look(t + 0.9, t + 2.0, 1.8, w)
        self.events += [(t + 1.0, "breath", 2.6), (t + 2.3, "peace", self.mood)]
        t += 2.0
        w.to(t, t + 0.7, "i", crouch=19.5, lean=0.36, hand=(15.0, -8.0), sang=-1.36, head=0.45, eye=0.0, puff=3.0)
        w.to(t, t + 0.55, "s", fw=1.0, fN=(10.0, 0.0), fF=(-15.0, 1.5))
        self.events += [(t + 0.62, "thud"), (t + 2.0, "sigh")]
        self._look(t, t + 0.9, 1.9, w, 0, 36)
        w.to(t + 1.4, t + 2.4, "s", head=-0.32, lean=0.16, eye=1.0, puff=1.8)  # then up at the sky
        return t + 2.6

    def _end_rise(self, w, l, t):
        """Struck down flat. He gets up, bleeding, and walks; now it is the other who gives ground."""
        d = w.d
        t = self._through(l, w, t + 0.2)
        self._hurt(w, t)
        w.to(t, t + 0.25, "o", lean=-0.40, hand=(8.0, 0.0), two=0.0, head=-0.2, twist=-2.0)
        self._place(t + 0.05, t + 0.7, 82, W / 2 - d * 8, "o")
        self._down(w, t + 0.25)
        self.bleeds.append(("pool", t + 1.3, w, 15))
        self._look(t + 0.5, t + 1.5, 1.7, w, -d * 14, 26)
        w.to(t + 1.3, t + 1.8, "s", eye=0.0, puff=3.0)
        self.events += [(t + 1.3, "heart", 2.0), (t + 1.3, "breath", 2.4)]
        t += 2.2
        w.to(t - 0.1, t + 0.1, "s", **GRIM)
        self._voice(w, t + 0.1, "effort")
        w.to(t, t + 0.6, "s", crouch=30.0, lean=-0.10, head=0.2, hand=(6.0, -16.0), sang=-0.5, off=(-9.0, -17.0), fN=(14.0, 0.0), fF=(6.0, 0.0))
        w.to(t + 0.6, t + 1.15, "s", crouch=19.5, lean=0.42, hipx=0.0, hand=(14.0, -10.0), sang=-1.3, off=(5.0, -8.0), fN=(10.0, 0.0), fF=(-15.0, 1.5))
        self._voice(w, t + 1.3, "effort")
        w.to(t + 1.25, t + 2.0, "s", crouch=4.5, lean=0.2, fw=0.0, hand=(6.0, -21.0), sang=-0.8, head=0.0)
        l.to(t + 1.0, t + 1.6, "s", hand=(9.0, -8.0), sang=0.9, two=1.0, lean=-0.08, head=-0.1)
        self._look(t + 1.5, t + 2.6, 1.25, w, d * 24)
        t += 2.05
        for i in range(3):  # step by step, a bad leg, the blade hanging; the other backs away
            self._place(t, t + 0.55, 80 - 4 * i, self.mid + d * 9)
            w.to(t, t + 0.3, "s", lean=0.28, crouch=7.0)
            w.to(t + 0.3, t + 0.6, "s", lean=0.16, crouch=4.0)
            t += 0.6
        self._voice(w, t + 0.2, "cry")
        t = self._strike(w, l, t, "high", wind=0.32, push=6.0, settle=False)
        self.hits.append((t + 0.02, *self.hits[-1][1:3], 1.4))
        self._loses_sword(l, t + 0.02, W / 2 - d * 88)
        l.to(t + 0.05, t + 0.35, "o", lean=-0.35, hand=(13.0, 7.0), off=(13.0, 0.0), two=0.0, crouch=6.0)
        self._place(t + 0.05, t + 0.6, 66, None, "o")
        t = self._knees(l, t + 0.5)
        self.events += [(t, "breath", 2.4), (t + 0.8, "peace", self.mood)]
        w.to(t - 0.6, t + 0.2, "s", hand=(5.0, -21.0), sang=-0.9, two=0.0, off=(4.0, -9.0), lean=0.08, crouch=2.5, head=0.15, puff=3.0, twist=0.0)
        self._look(t - 0.2, t + 0.9, 1.8, w)
        w.to(t + 0.9, t + 1.7, "s", head=-0.3, lean=-0.06, puff=2.0)
        return t + 2.0

    def _punch(self, a, d, t, power=1.0, wind=0.24):
        """A bare fist (gauntlet) to the head. Returns the moment it lands."""
        near = self.rng.random() < 0.65
        fist = "hand" if near else "off"
        a.to(t, t + wind, "s", **{**FISTS, fist: (-5.0, -5.0), "twist": -3.5 if near else 3.0, "lean": -0.02})
        tc = t + wind + 0.12
        self._place(t + 0.06, tc, 40, self.mid + a.d * 5 * power)
        a.to(t + wind, tc, "i", **{fist: (24.0, 5.0)}, twist=4.0 if near else -3.0, lean=0.36, crouch=7.0)
        self._voice(a, tc - 0.14, "effort")
        self.events += [(tc, "punch"), (tc + 0.01, "plate")]
        a.quiet.append(tc)
        d.to(tc, tc + 0.14, "o", head=-0.55, lean=-0.30 * power, hand=(9.0, -8.0), off=(8.0, -10.0), twist=-3.0)
        x = self.mid + a.d * (self.gap / 2 - 9)
        for _ in range(int(5 * power)):
            self.blood.drop(tc, x, self.fy - 62, a.d * self.rng.uniform(5, 50), self.rng.uniform(-60, 0))
        if d is self.hero:
            d.to(tc, tc + 0.1, "o", **PAIN)
            d.to(tc + 0.5, tc + 0.7, "s", **GRIM)
        a.to(tc + 0.08, tc + 0.38, "s", **FISTS)
        return tc

    def _end_fists(self, w, l, t):
        """Both swords go. What is left is fists, holding on, and who stays up longer."""
        d = w.d
        t = self._strike(l, w, t + 0.1, "high", push=3.0, settle=False)
        self.hits.append((t + 0.02, *self.hits[-1][1:3], 1.4))
        self._loses_sword(l, t + 0.02, W / 2 - d * 92)
        self._loses_sword(w, t + 0.04, W / 2 + d * 92, 38.0, 0.9)
        self._place(t + 0.05, t + 0.5, 72, W / 2, "o")
        for k in (w, l):
            k.to(t + 0.05, t + 0.3, "o", lean=-0.25, hand=(12.0, 3.0), off=(13.0, -2.0), two=0.0)
            k.to(t + 0.4, t + 0.85, "s", **FISTS)
        t += 0.95
        for a, b in ((l, w), (w, l), (l, w)):
            t = self._punch(a, b, t) + 0.34
            b.to(t - 0.12, t + 0.16, "s", **FISTS)
        # they hold on to each other, too tired to let go
        self._place(t, t + 0.35, 31, W / 2)
        self._look(t, t + 1.0, 1.6)
        for k in (w, l):
            k.to(t, t + 0.35, "s", hand=(19.0, 2.0), off=(18.0, -5.0), lean=0.36, crouch=9.0, head=0.25, shake=0.8, puff=3.2, twist=0.0)
        self.events += [(t + 0.3, "plate"), (t + 0.35, "breath", 1.5), (t + 0.4, "cloth")]
        for i in range(3):
            self._place(t + 0.4 + i * 0.4, t + 0.8 + i * 0.4, 31, W / 2 + (6, -6, 5)[i] * d)
        t += 1.65
        self._voice(w, t, "cry")
        w.to(t, t + 0.2, "o", hand=(24.0, 0.0), off=(23.0, -4.0), shake=0.0)
        l.to(t, t + 0.25, "o", lean=-0.25, hand=(10.0, -5.0), off=(9.0, -8.0), shake=0.0)
        self._place(t + 0.02, t + 0.35, 46, None, "o")
        self._look(t + 0.1, t + 0.8, 1.0)
        t = self._punch(w, l, t + 0.3, 1.5, 0.34)
        self._place(t + 0.05, t + 0.5, 62, self.mid + d * 5, "o")
        self._down(l, t + 0.1)
        self._voice(l, t + 0.1, "pain")
        # nobody cheers: he stands swaying, then his own legs go
        w.to(t + 0.4, t + 1.1, "s", hand=(5.0, -22.0), off=(3.0, -23.0), lean=0.22, crouch=6.0, head=0.4, twist=0.0)
        w.to(t + 0.6, t + 0.9, "s", eye=1.0)
        self.events += [(t + 0.9, "breath", 3.0), (t + 1.9, "peace", self.mood), (t + 3.0, "sigh")]
        self._look(t + 0.8, t + 1.9, 1.7, w, 0, 40)
        t += 1.5
        w.to(t, t + 0.65, "i", crouch=19.5, lean=0.30, hand=(9.0, -15.0), off=(6.0, -18.0))
        w.to(t, t + 0.5, "s", fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5))
        self.events.append((t + 0.58, "thud"))
        w.to(t + 1.0, t + 1.9, "s", lean=0.10, head=-0.30, eye=0.0, puff=2.0)
        return t + 2.2

    def _end_slain(self, w, l, t):
        """Run through. A long moment face to face, the blade comes out, and he goes down for good."""
        d = w.d
        t = self._strike(l, w, t + 0.3, "side", push=3.0, settle=False) + 0.1
        t = self._through(w, l, t, thrust=True)
        self.first = w  # drawn first, so the blade goes in at the front and comes out behind him
        self._hurt(l, t)
        l.to(t, t + 0.18, "o", lean=0.16, head=0.45, hand=(14.0, -6.0), sang=-0.3, two=0.0, off=(12.0, -9.0), crouch=5.0, twist=0.0, shake=0.7, puff=0.5)
        self._loses_sword(l, t + 0.55, self.mid + d * 8, 2.0, 0.36, flat=True)
        self._look(t + 0.1, t + 0.9, 1.9, l)
        l.to(t + 0.7, t + 1.2, "s", head=-0.05)  # he looks the other in the eye
        self.events += [(t + 0.1, "gasp"), (t + 0.5, "heart", 6.0)]
        out = t + 1.35
        w.to(out - 0.1, out + 0.35, "s", hand=(-2.0, -13.0), sang=0.0, lean=-0.04, twist=-1.0, crouch=4.0)
        self._place(out, out + 0.6, 78, self.mid + d * 5, "o")
        self.events.append((out, "cut"))
        self.bleeds += [("burst", out, l, WOUNDS[0])]
        l.to(out, out + 0.3, "o", lean=-0.14, off=(5.0, -7.0), hand=(8.0, -10.0), head=0.35, shake=0.2)
        w.to(out + 0.6, out + 1.4, "s", hand=(5.0, -21.0), sang=-0.95, two=0.0, off=(0.0, -23.0), lean=0.05, crouch=2.0, head=0.3)
        t = self._knees(l, out + 0.75)
        l.to(t - 0.7, t, "s", off=(5.0, -8.0))
        self._look(t - 0.8, t + 0.4, 1.9, l, 0, 38)
        self.events += [(t + 0.1, "breath", 1.5), (t + 1.75, "dying"), (t + 3.4, "peace", self.mood)]
        l.to(t + 0.3, t + 1.3, "s", head=-0.42, lean=0.04, puff=2.2)  # the sky, once more
        t += 1.75
        l.to(t, t + 0.4, "s", eye=0.0)
        self._down(l, t + 0.15)
        self.bleeds.append(("pool", t + 1.0, l, 24))
        self._look(t + 0.2, t + 1.5, 1.7, l, d * 14, 24)
        l.to(t + 1.2, t + 3.0, "s", puff=0.0, shake=0.0, off=(-12.0, -2.0))  # the breath stops
        w.to(t + 1.0, t + 1.9, "s", head=0.6, lean=0.12)
        return t + 3.0

    # ------------------------------------------------------------ frame
    def _dust(self, f, t, cam):
        col = np.array([190, 170, 140], np.float32) * self.tint
        z, ox, oy = cam
        for t0, x, s in self.puffs:
            u = (t - t0) / (0.35 + 0.3 * s)
            if 0 <= u < 1:
                r = np.random.default_rng(int(t0 * 97 + x))
                for _ in range(int(5 + 9 * s)):
                    a = r.uniform(-1, 1)
                    _px(f, (x + a * (5 + 13 * s * u)) * z + ox, (self.fy - r.uniform(0, 5) * s * math.sin(u * 2.4)) * z + oy, col, 0.45 * (1 - u))

    def render(self, t: float = 0.0) -> np.ndarray:
        cam = z, ox, oy = self.cam.at(t)
        f = self.cam.view(self.bg.render(t).astype(np.float32), cam)
        self.blood.draw(f, t, cam)
        for t0, t1, x0, y0, a0, x1, a1, arc, whose in self.lost:
            if t < t0:
                continue
            u, flat = min((t - t0) / (t1 - t0), 1.0), math.sin(a1) > -0.5
            y1 = self.fy + 1 - (0 if flat else (BLADE - 6) * math.sin(-a1))
            spin = a0 + (a1 + (0 if flat else 2 * math.pi * (-1 if x1 > x0 else 1)) - a0) * u
            x = x0 + (x1 - x0) * u
            y = y0 + (y1 - y0) * u * u - arc * 4 * u * (1 - u)
            if u >= 1:
                spin = a1 if flat else a1 + 0.10 * math.exp(-(t - t1) * 5) * math.sin((t - t1) * 38)  # it quivers where it lands
                ell(f, (x1 + 4) * z + ox, (self.fy + 1) * z + oy, 7 * z, 2 * z, 0.4)
            red = whose.blood_on_blade(t)
            loose(f, [(x * z + ox, y * z + oy, z, lambda k: sword(k, (0, 0), spin, 1.0, whose.c, buried=9.0 if u >= 1 and not flat else 0.0, blood=red))],
                  rim=self.A.rim)
        order = (self.A, self.B) if self.first is None else (self.first, self.B if self.first is self.A else self.A)
        for k in order:
            k.draw(f, t, cam=cam)
        self.blood.draw(f, t, cam, marks=False)
        self._dust(f, t, cam)
        flash = 0.0
        for t0, x, y, p in self.hits:  # sparks where the blades meet
            dt, x, y = t - t0, x * z + ox, y * z + oy
            if 0 <= dt < 0.5:
                r = np.random.default_rng(int(t0 * 1000))
                for _ in range(int(18 * p) + 3):
                    a, sp, life = r.uniform(0, math.tau), r.uniform(12, 62) * min(p, 1), r.uniform(0.2, 0.5)
                    if dt < life:
                        for q in range(2):
                            v = dt - q * 0.02
                            _px(f, x + math.cos(a) * sp * v, y + math.sin(a) * sp * v + 70 * v * v,
                                np.array([255, 232 - 90 * dt / life, 150 - 100 * dt / life], np.float32), (1 - dt / life) * (1 - 0.4 * q))
                if dt < 0.09 and p > 0.5:
                    flash = max(flash, p * (1 - dt / 0.09))
                    for q in range(7):  # an uneven burst
                        a = r.uniform(0, math.tau)
                        for s in range(int(r.uniform(2, 7))):
                            _px(f, x + math.cos(a) * s, y + math.sin(a) * s, np.array([255, 252, 232], np.float32), 0.95)
        if flash > 0.3:  # a small jolt
            f = np.roll(f, 1, axis=0) if int(t * 24) % 2 else np.roll(f, 1, axis=1)
            f = f + 14 * flash
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== rest
class Rest(World):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer", dur: float = 20.0):
        super().__init__(seed, height, mood)
        rng = self.rng
        self.season, self.sound, self.dur = season, "rest", dur
        self.bg = _field(seed, height, mood, str(rng.choice(["castle", "none"])), season)
        self.tint = np.maximum(self.bg.tint, 0.55)
        self.horizon, self.ground_y = self.bg.horizon, self.bg.ground_y
        self.fy, self.K = int(height * 0.825), 1.1
        self.look = int(rng.integers(0, len(LOOKS)))
        self.fx = ["sparkles"] if mood in ("night", "dusk") else ["motes"]
        d = int(rng.choice([-1, 1]))
        self.x = W / 2 + d * 20
        k = self.k = Knight(self.fy, d, self.look, self.K, sword=False, seed=2.2, wind=-0.35 * d, tint=self.tint,
                            rim=RIM.get(mood), x=self.x - d * 30, stance=5.0, off=(5.0, -22.0), hand=(3.0, -23.0), head=0.1)
        self.sx = self.x + d * 62   # his sword stands in the ground here
        k.to(0.2, 1.6, "s", x=self.x)
        k.to(1.5, 2.3, "s", head=-0.3)                                      # a look at the sky
        k.to(2.0, 2.75, "s", crouch=20.0, lean=0.62, off=(13.0, -21.0), hand=(-3.0, -20.0), head=0.35)  # lowers himself, a hand to the ground
        k.to(3.0, 4.0, "s", crouch=31.5, lean=-0.28, hipx=-7.0, fw=1.0, fN=(16.0, 0.0), fF=(19.0, 0.0), hand=(-11.0, -19.5),
             off=(12.0, -8.0), head=0.0)                                    # sits, one hand behind him
        k.to(4.2, 5.0, "s", off=(16.0, -3.0), lean=-0.2, puff=1.8)          # a long breath out
        k.to(5.1, 6.7, "s", lean=-1.42, crouch=31.8, head=-1.0, hand=(-10.0, 1.5), off=(-12.0, 1.0), fN=(17.0, 0.0),
             fF=(23.0, 0.0), puff=1.3)
        k.to(7.2, 8.4, "s", fF=(26.0, 0.0))
        if dur > 12:  # reaches for the sky, slowly closes his hand, and lets it rest on his chest
            k.to(9.0, 10.6, "s", hand=(6.0, 24.0))
            k.to(11.6, 12.4, "s", hand=(5.0, 20.0))
            k.to(12.8, 14.0, "s", hand=(11.0, 6.5))
            k.to(14.6, 15.6, "s", eye=0.0, puff=1.6)
            k.to(dur - 1.2, dur - 0.8, "s", eye=1.0)
        k.bake(dur)
        self.events = [(tt, "step") for tt, _ in k.steps if tt < 3] + [(3.95, "plate"), (4.3, "sigh"), (5.2, "cloth"), (6.6, "breathslow", dur - 7.5)]
        if mood in ("night", "dusk"):
            self.events.append((None, "crickets"))
        elif season != "winter":
            self.events.append((None, "birdsong"))
        self.gcol = rgb(self.bg.m["ground"][2]) * 0.9
        self.focus = (int(self.x), self.fy - 20)

    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.bg.render(t).astype(np.float32)
        k, d, c = self.k, self.k.d, self.k.c
        ell(f, self.sx, self.fy - 5, 8, 2, 0.4)
        a = -math.pi / 2 + 0.16 * d
        f, n = fine(f), FINE
        loose(f, [(self.sx * n, (self.fy - 6 - 27 * self.K) * n, self.K * n, lambda i: sword(i, (0, 0), a, 1.0, c, buried=11.0))], rim=k.rim)
        k.draw(f, t, cam=(n, 0.0, 0.0))
        _grass(f, 0, W, (self.fy + 4) * n, self.gcol, np.random.default_rng(self.seed + 5), t, 120)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== vista
VISTAS = {
    "sun": dict(sky=["#2a2450", "#6a3a78", "#c85a70", "#f59a5a", "#ffd890"], orb=("#fff2c4", "#ffc860"),
                cloud=("#ffd8a0", "#e07a70", "#7a3f70"), rock=("#3a2a40", "#241a2c", "#6a4454"), rim="#ffcf80",
                tint=(1.0, 0.84, 0.8), glow=(1.0, 0.72, 0.4), petals="#ffd0b0"),
    "planet": dict(sky=["#05061a", "#101540", "#28307a", "#5a4aa0", "#b070b8"], orb=("#e8c8f0", "#8a6ac8"),
                   cloud=("#c8a8e0", "#6a5ab0", "#2c2c68"), rock=("#262448", "#16152e", "#4a4680"), rim="#c0b0ff",
                   tint=(0.78, 0.76, 1.0), glow=(0.6, 0.5, 1.0), petals="#e8c8ff"),
    "aurora": dict(sky=["#030a1c", "#06203a", "#0c3a52", "#1a5a68", "#5aa08e"], orb=None,
                   cloud=("#8ad0c0", "#2c7078", "#123c50"), rock=("#16303c", "#0c1c28", "#2e5a64"), rim="#90ffd8",
                   tint=(0.72, 0.92, 0.95), glow=(0.35, 1.0, 0.75), petals="#c0ffe8"),
}


class Vista(World):
    def __init__(self, seed: int, height: int, dur: float = 20.0, kind: str | None = None):
        super().__init__(seed, height, "realm")
        rng, H = self.rng, height
        self.kind = kind or str(rng.choice(list(VISTAS)))
        v = self.v = VISTAS[self.kind]
        self.sound, self.dur, self.season = "vista", dur, "summer"
        self.tint = np.array(v["tint"], np.float32)
        self.K, self.fy = 1.15, int(H * 0.80)
        self.sky = _gradient(H, v["sky"], 0, int(H * 0.72))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.yy, self.xx = yy, xx
        ox, oy, r = W * 0.70, H * 0.545, 62.0
        self.orb = (ox, oy, r)
        dist = np.hypot(xx - ox, yy - oy)
        self.glow = np.clip(1 - dist / 210, 0, 1) ** 2
        b = bayer(H, W)
        if v["orb"]:
            hi, lo = (rgb(c) for c in v["orb"])
            m = dist < r
            if self.kind == "sun":
                self.sky[m] = np.where((dist / r + (b - 0.5) * 0.3 > 0.8)[..., None], lo, hi)[m]
            else:
                shade = np.clip(((xx - ox) * 0.6 + (yy - oy) * 0.7) / r * 0.5 + 0.5 + (noise(rng, W, H, 70, 9, 3) - 0.5) * 0.6, 0, 1)
                q = np.floor(shade * 4 + b) / 4
                self.sky[m] = (hi * (1 - q[..., None]) + lo * q[..., None])[m]
                e = np.hypot((xx - ox) * 0.96 + (yy - oy) * 0.27, ((yy - oy) * 0.96 - (xx - ox) * 0.27) * 4.6)
                ring = ((e > r * 1.25) & (e < r * 1.42) | (e > r * 1.5) & (e < r * 1.62)) & ~(m & ((yy - oy) * 0.96 - (xx - ox) * 0.27 < 0))
                self.sky[ring] = self.sky[ring] * 0.25 + hi * 0.75
        self.stars = [(int(rng.integers(0, W)), int(rng.integers(0, int(H * 0.5))), rng.uniform(0.3, 1), rng.uniform(1, 4), rng.uniform(0, 6))
                      for _ in range(0 if self.kind == "sun" else 110)]
        # a sea of clouds, three layers sliding at different speeds
        self.layers = []
        for i, (y0, sp) in enumerate(((0.66, 1.4), (0.72, 2.8), (0.80, 5.0))):
            x = np.arange(W * 2)
            puff = sum(np.abs(np.sin(x * math.pi * n / (W * 2) + rng.uniform(0, 6))) * a for n, a in ((8, 9), (18, 6), (38, 3)))
            self.layers.append((H * y0 - puff, sp, rgb(v["cloud"][i])))
        # the cliff he stands on
        self.edge = int(W * 0.62)
        rock, rock_d, rock_l = (rgb(c) for c in v["rock"])
        tex = noise(rng, W, H, 12, 20, 3)
        und = self.edge - np.maximum(yy - self.fy, 0) * 0.42 + (noise(rng, W, H, 14, 14, 2) - 0.5) * 16
        top = self.fy + (noise(rng, W, 4, 26, 4, 2)[0] - 0.5) * 3
        self.cliff = (yy >= top) & (xx < np.where(yy < self.fy + 6, self.edge, und))
        q = np.floor(tex * 2.4 + b * 0.8)
        self.rock = np.where((q < 1)[..., None], rock_d, np.where((q < 2)[..., None], rock, rock * 1.18))
        self.rock[(yy < top + 3)] = rock_l
        self.petals = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(8, 20), rng.uniform(0, 6)) for _ in range(46)]
        self.fx = ["sparkles"] if self.kind != "sun" else ["motes"]
        k = self.k = Knight(self.fy, 1, int(rng.integers(0, len(LOOKS))), self.K, sword=False, seed=0.9, wind=-1.1,
                            tint=self.tint, rim=v["rim"], light=(0.8, -0.6), x=26.0, stance=6.0, lean=0.30, head=0.5, crouch=5.0,
                            hand=(7.0, -8.0), off=(6.0, -21.0), puff=2.0, eye=1.0)
        k.pierced = True
        k.wounds.append((-4.0, (5.5, 15.5), 1.0))
        # tired steps, each with a pause
        x, t = 26.0, 0.25
        for step, lean in ((20, 0.36), (17, 0.30), (18, 0.38), (17, 0.26)):
            k.to(t, t + 0.75, "s", x=x + step, lean=lean, crouch=6.0)
            k.to(t + 0.75, t + 1.0, "s", lean=lean - 0.07, crouch=4.0)
            x += step
            t += 1.0
        k.to(t - 0.5, t + 0.8, "s", head=-0.22)                   # he sees it
        k.to(t + 0.5, t + 1.7, "s", lean=0.02, crouch=2.0, hand=(4.0, -20.0), off=(5.0, -22.0), puff=2.6)
        t += 1.7
        self.t_open = t
        k.to(t, t + 1.9, "s", hand=(19.0, 10.0), off=(23.0, -2.0), lean=-0.20, head=-0.42, twist=-2.0)  # opens his arms
        k.to(t + 1.9, t + 3.4, "s", hand=(16.0, 15.0), off=(23.0, 3.0), lean=-0.25, eye=0.0)
        t += 3.6
        k.to(t, t + 1.3, "s", crouch=19.5, lean=-0.05, fw=1.0, fN=(9.0, 0.0), fF=(-15.0, 1.5), hand=(18.0, 6.0), off=(22.0, -5.0), eye=1.0)
        self.events = [(t + 1.15, "thud"), (self.t_open + 0.5, "chime"), (self.t_open + 2.2, "chime")]
        k.to(t + 1.6, t + 3.0, "s", hand=(20.0, 9.0), off=(23.0, 0.0), lean=-0.16, head=-0.45, puff=1.5)
        if dur > t + 5.5:
            k.to(t + 3.6, t + 5.0, "s", hand=(9.0, -12.0), off=(9.0, -14.0), lean=0.1, head=-0.15, eye=0.0, puff=1.0)
        e = max(dur - 2.6, t + 3.2)  # and then the strength goes out of him, all at once
        k.to(e, e + 0.7, "i", hand=(7.0, -20.0), off=(6.0, -21.0), head=0.62, lean=0.30, eye=0.0, puff=0.2)
        k.bake(dur)
        self.blood = Blood(self.fy, seed)
        self.blood.drip(0.2, dur, lambda u: k.body_point(u, (-24, 11)), 0.35, 0.04)
        self.blood.drip(0.4, dur, lambda u: k.body_point(u, (6, 12)), 0.6, 0.04)
        self.events += [(tt, "step") for tt, _ in k.steps]
        self.events += [(0.4, "breath", 4.5), (self.t_open + 0.3, "sigh"), (e - 4.0, "heart", 4.2), (e, "sigh"), (e + 0.4, "plate")]
        self.focus = (int(W * 0.5), self.fy - 40)

    def render(self, t: float = 0.0) -> np.ndarray:
        v, H = self.v, self.H
        f = self.sky.copy()
        for x, y, b, sp, ph in self.stars:
            if not v["orb"] or math.hypot(x - self.orb[0], y - self.orb[1]) > self.orb[2]:
                a = b * (0.55 + 0.45 * math.sin(t * sp + ph))
                f[y, x] = f[y, x] * (1 - a) + 250 * a
        if self.kind == "aurora":
            x = np.arange(W)
            for i, (y0, amp, hue) in enumerate(((0.16, 12, "#58ffb8"), (0.26, 16, "#48d8e8"), (0.36, 11, "#a878ff"))):
                base = H * y0 + np.sin(x * 0.028 + t * 0.32 + i * 2) * amp + np.sin(x * 0.071 - t * 0.5 + i) * 5 + 46
                ln = 62 + 18 * np.sin(x * 0.05 + t * 0.6 + i)
                u = (base - self.yy) / ln
                ray = 0.65 + 0.35 * np.sin(x * 0.55 + np.sin(x * 0.11 + t * 0.8) * 3)
                a = np.where((u > 0) & (u < 1), np.clip(1 - u, 0, 1) ** 1.5 * np.minimum(u * 9, 1), 0) * ray * 0.75
                a = np.where(a > bayer(H, W) * 0.12, a, 0)[..., None]
                f = f * (1 - a) + rgb(hue) * a
        # the light grows as he opens his arms
        up = min(max((t - self.t_open) / 3.0, 0), 1)
        g = self.glow * (0.30 + 0.28 * up + 0.03 * math.sin(t * 1.4))
        f = f + (np.array(v["glow"], np.float32) * 255 * g[..., None])
        for ridge, sp, col in self.layers:
            r = np.roll(ridge, -(int(t * sp) % (W * 2)))[:W]
            f[self.yy >= r] = col
            f[(self.yy >= r) & (self.yy < r + 2)] = np.minimum(col * 1.25 + 12, 255)
            f[(self.yy >= r + 9) & (bayer(H, W) < np.clip((self.yy - r - 9) / 30, 0, 0.8))] = col * 0.84
        f[self.cliff] = self.rock[self.cliff]
        f, n = fine(f), FINE
        self.blood.draw(f, t, (n, 0.0, 0.0))
        self.k.draw(f, t, cam=(n, 0.0, 0.0))
        # petals of light, carried off by the wind; some leave from his heart
        pc = rgb(v["petals"])
        for x, y, sp, ph in self.petals:
            _px(f, (x - t * sp * 1.3) % W * n, (y + math.sin(t * 1.2 + ph) * 7 + t * sp * 0.35) % (H * 0.95) * n, pc, 0.75)
        j, _ = self.k.joints(t)
        hx, hy = self.k.screen(t, (j["hip"][0] + j["up"][0] * 16, j["hip"][1] + j["up"][1] * 16))
        for i in range(16):
            if t * 0.24 + i / 16 > 1:
                u = (t * 0.24 + i / 16) % 1
                _px(f, (hx - 12 - u * 80 + math.sin(u * 9 + i) * 5) * n, (hy - u * 46 + math.sin(u * 7 + i * 2) * 6) * n, pc, (1 - u) * 0.95)
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== room
class KnightRoom(World):
    """Seen from the side: chair, desk, an old computer, a window on the night, his gear hung up."""

    def __init__(self, seed: int, height: int, season: str = "summer", dur: float = 20.0):
        super().__init__(seed, height, "night")
        rng, H = self.rng, height
        self.dur, self.season, self.sound = dur, season, "room_night"
        self.K = 1.3
        self.fy = int(H * 0.835)
        self.raining = season != "winter" and rng.random() < 0.4
        self.view = Scene(seed + 7, H, mood=str(rng.choice(["night", "night", "dusk"])),
                          subject=str(rng.choice(["castle", "castle", "none"])), season=season)
        self.wx0, self.wx1, self.wy0, self.wy1 = 22, 118, int(H * 0.40), int(H * 0.60)
        self.desk = self.fy - 40
        self.dx0 = 128
        self.mx = 158       # front of the screen
        self.look = int(rng.integers(0, len(LOOKS)))
        self.cat = rng.random() < 0.6
        self.steel = rgb(LOOKS[self.look]["steel"])
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        lamp = np.clip(1 - np.hypot(xx - 196, (yy - self.desk + 62) * 0.9) / 120, 0, 1) ** 1.5
        self.mon = np.clip(1 - np.hypot(xx - self.mx + 8, (yy - self.desk + 18) * 1.1) / 78, 0, 1) ** 1.5
        self.amb = 0.42 + lamp[..., None] * np.array([1.0, 0.7, 0.4], np.float32) * 0.95
        self.base = self._paint(rng)
        self.drops = [(rng.uniform(self.wx0, self.wx1), rng.uniform(0, 80), rng.uniform(10, 24)) for _ in range(30)]
        # he sits; the chair takes his weight
        sit = dict(crouch=17.5, hipx=0.0, fw=1.0, fN=(19.0, 0.0), fF=(14.0, 0.0))
        self.cx = 92.0
        typing = dict(hand=(20.5, -14.0), off=(22.0, -13.5), lean=0.10, head=0.10, twist=1.0)
        k = self.k = Knight(self.fy, 1, self.look, self.K, cape=False, sword=False, seed=3.1, wind=0.0, x=self.cx,
                            tint=(0.86, 0.8, 0.86), light=(0.8, -0.6), rim="#9ad8e8", puff=0.8, **sit, **typing)
        self.keys, self.sips = [], []
        t, acts = 0.0, ["stretch", "sip", "laugh", "lounge"]
        rng.shuffle(acts)
        i = 0
        while t < dur:
            t = self._type(k, t, float(rng.uniform(1.8, 2.8)), rng, typing)
            if t + 4.6 < dur:
                t = getattr(self, "_" + acts[i % len(acts)])(k, t, typing)
            i += 1
        k.bake(dur)
        k.hold = self._mug_in_hand
        self.events = [(None, "computer")] + ([(None, "rain")] if self.raining else []) + [(x, "key") for x in self.keys] + \
            [(x, "sip") for x, _ in self.sips] + [(x, "clink") for _, x in self.sips]
        if self.cat:
            self.events.append((None, "purr"))
        self.code = [(int(rng.integers(0, 3)), int(rng.integers(3, 11))) for _ in range(40)]
        self.focus = (W // 2, self.desk)
        self.ground_y = np.full(W, self.fy)

    # ------------------------------------------------------------ what he does
    def _type(self, k, t, L, rng, P):
        e = t + L
        while t < e:
            for _ in range(int(rng.integers(4, 10))):
                dt = float(rng.uniform(0.09, 0.17))
                hand = "hand" if rng.random() < 0.5 else "off"
                o, x = P[hand], float(rng.uniform(-1.4, 1.4))
                k.to(t, t + dt * 0.45, "o", **{hand: (o[0] + x, o[1] + 1.8)})
                k.to(t + dt * 0.45, t + dt * 0.9, "i", **{hand: (o[0] + x, o[1] - 0.4)})
                self.keys.append(t + dt * 0.9)
                t += dt
            k.to(t, t + 0.3, "s", head=0.10 + float(rng.uniform(-0.10, 0.10)))
            t += float(rng.uniform(0.15, 0.5))
        return t

    def _stretch(self, k, t, P):
        """Leans back and stretches, hands up and behind his head."""
        k.to(t, t + 0.9, "s", hand=(5.0, 21.0), off=(9.0, 21.0), lean=-0.16, head=-0.30, eye=0.0, puff=2.2)
        k.to(t + 1.3, t + 2.0, "s", hand=(-9.0, 8.0), off=(-7.0, 8.5), lean=-0.24, head=-0.12, eye=1.0)
        k.to(t + 3.5, t + 4.2, "s", puff=0.8, **P)
        return t + 4.25

    def _lounge(self, k, t, P):
        """Slides down in the chair, legs out, tapping a foot, and watches the screen."""
        k.to(t, t + 0.9, "s", lean=-0.30, hipx=5.0, fN=(31.0, 0.0), fF=(27.0, 0.0), toe=0.3, hand=(8.0, -18.0), off=(9.0, -16.0),
             head=0.05)
        for q in range(4):
            k.to(t + 1.2 + q * 0.3, t + 1.5 + q * 0.3, "s", toe=0.3 if q % 2 else 0.6)
        k.to(t + 3.4, t + 4.2, "s", hipx=0.0, fN=(19.0, 0.0), fF=(14.0, 0.0), toe=0.0, **P)
        return t + 4.25

    def _laugh(self, k, t, P):
        """Something on the screen is funny."""
        k.to(t, t + 0.3, "s", lean=0.22, head=0.0)
        k.to(t + 0.6, t + 0.95, "s", lean=-0.10, head=-0.28, eye=0.0, hand=(8.0, -13.0), off=(14.0, -14.0))
        for q in range(6):
            s = t + 0.95 + q * 0.17
            k.to(s, s + 0.085, "s", lean=-0.10 + 0.07 * (1 - q / 7))
            k.to(s + 0.085, s + 0.17, "s", lean=-0.10)
        k.to(t + 2.1, t + 2.5, "s", eye=1.0, head=0.18)
        k.to(t + 2.7, t + 3.3, "s", **P)
        return t + 3.35

    def _sip(self, k, t, P):
        """Reaches for the mug, drinks, puts it back."""
        k.to(t, t + 0.6, "s", hand=(25.0, -11.5), lean=0.2)
        self.sips.append((t + 1.75, t + 3.35))
        k.to(t + 0.7, t + 1.55, "s", hand=(11.5, 3.2), lean=-0.10, head=-0.05)
        k.to(t + 1.6, t + 2.0, "s", hand=(11.0, 4.6), head=-0.30)
        k.to(t + 0.95, t + 1.35, "s", visor=1.0)  # lifts the visor to drink
        k.to(t + 2.75, t + 3.1, "s", visor=0.0)
        k.to(t + 2.3, t + 2.7, "s", hand=(12.0, 1.0), head=0.05, eye=1.0)
        k.to(t + 2.7, t + 3.3, "s", hand=(25.0, -11.5), lean=0.2)
        k.to(t + 3.45, t + 4.0, "s", **P)
        return t + 4.05

    def _holding(self, t):
        return any(s - 1.1 <= t < c for s, c in self.sips)

    def _mug_in_hand(self, k, j, t):
        if not self._holding(t):
            return
        a = max(0.0, -j["ha"] - 0.05) * 1.8
        x, y = j["hN"]
        ca, sa = math.cos(a), math.sin(a)
        P = lambda u, v: (x + 1.8 + ca * u - sa * v, y + sa * u + ca * v)  # noqa: E731
        k.poly([P(-2.8, -3.2), P(2.8, -3.2), P(2.8, 3.6), P(-2.8, 3.6)], rgb("#e8e0d0"))
        k.poly([P(1.2, -3.2), P(2.8, -3.2), P(2.8, 3.6), P(1.2, 3.6)], rgb("#b8ae9c"))

    # ------------------------------------------------------------ the room
    def _paint(self, rng):
        H, fy, d = self.H, self.fy, self.desk
        img = np.zeros((H, W, 3), np.float32)
        wall = rgb(str(rng.choice(["#54486a", "#44586a", "#64504a"])))
        img[:] = wall * (0.92 + 0.12 * noise(rng, W, H, 3, 40, 2)[..., None])
        for y in range(0, H, 16):  # stone wall courses
            img[y] *= 0.86
            for x in range((y // 16 % 2) * 14, W, 28):
                img[y:y + 16, x] *= 0.88
        wood = rgb("#7a5236")
        img[fy - 6:] = wood * (0.85 + 0.2 * noise(rng, W, H - fy + 6, 40, 2, 2)[..., None])
        img[fy - 7:fy - 5] = wood * 0.55
        for y in range(fy + 4, H, 11):
            img[y] *= 0.7
        x0, x1, y0, y1 = self.wx0, self.wx1, self.wy0, self.wy1
        _rect(img, x0 - 4, y0 - 4, x1 + 4, y1 + 4, rgb("#8a6646"))
        _rect(img, x0 - 7, y1 + 4, x1 + 7, y1 + 8, rgb("#a07a54"))
        # a rug
        rug = rgb(LOOKS[self.look]["cloth"]) * 0.8
        for y in range(fy + 3, min(fy + 15, H)):
            e = 6 + (y - fy)
            _rect(img, 40 - e, y, 176 + e, y + 1, rug * (1.35 if y in (fy + 5, fy + 12) else 1))
        # his sword leaning on the wall, his shield above the desk
        c = dict(blade=rgb("#d8dce8"), grip=rgb("#5a3a24"), gold=rgb("#d0a448"))
        loose(img, [(9, fy - 7 - 38 * 1.3, 1.3, lambda k: sword(k, (0, 0), -math.pi / 2 - 0.06, 1.0, c))])
        cloth, em = rgb(LOOKS[self.look]["cloth"]), rgb(LOOKS[self.look]["emblem"])

        def shield(k):
            P = [(-9, 12), (0, 13.5), (9, 12), (8.6, 0), (5, -8), (0, -13), (-5, -8), (-8.6, 0)]
            k.poly(P, self.steel * 0.8)
            k.poly([(x * 0.82, y * 0.84) for x, y in P], cloth)
            k.poly([(0, 6), (4, 0), (0, -6), (-4, 0)], em)
        loose(img, [(168, int(H * 0.545), 1.2, shield)])
        # desk
        top = rgb("#a4744a")
        _rect(img, self.dx0, d, W, d + 4, top)
        _rect(img, self.dx0, d + 3, W, d + 5, top * 0.6)
        _rect(img, self.dx0 + 4, d + 5, self.dx0 + 8, fy + 1, top * 0.7)
        _rect(img, 184, d + 5, W, fy + 1, top * 0.62)
        for q in range(3):
            _rect(img, 187, d + 8 + q * 11, W, d + 17 + q * 11, top * 0.78)
            _rect(img, 199, d + 12 + q * 11, 205, d + 13 + q * 11, rgb("#d0a448"))
        # computer, turned a little toward us
        m = self.mx
        case, case_d = rgb("#d8d0be"), rgb("#a49c8a")
        _rect(img, m + 4, d - 4, m + 26, d, case_d)
        for x in range(m, m + 32):
            u = (x - m) / 32
            _rect(img, x, d - 35 + int(u * 5), x + 1, d - 4 - int(u * 3), case if u < 0.5 else case_d)
        _rect(img, self.dx0 + 3, d - 2, self.dx0 + 25, d, case)   # keyboard
        _rect(img, self.dx0 + 3, d - 3, self.dx0 + 25, d - 2, case_d)
        # lamp
        _rect(img, 201, d - 2, 213, d, rgb("#2a2a30"))
        _rect(img, 206, d - 40, 208, d - 2, rgb("#2a2a30"))
        for q in range(11):
            _rect(img, 203 - q // 2, d - 51 + q, 212 + q // 2, d - 50 + q, rgb("#e0a850"))
        return img

    def _chair(self, f):
        x, y = self.cx, self.fy
        w, wd, cu = rgb("#8a5c38") * 0.62, rgb("#5e3c24") * 0.6, rgb(LOOKS[self.look]["cloth"]) * 0.5
        seat = y - 19
        _rect(f, x - 14, seat, x + 13, seat + 4, w)
        _rect(f, x - 13, seat - 3, x + 12, seat, cu)
        for q in range(44):
            _rect(f, x - 17 - q * 0.17, seat - q, x - 13 - q * 0.17, seat - q + 1, w)
        _rect(f, x - 26, seat - 45, x - 19, seat - 41, w * 1.15)
        _rect(f, x - 14, seat + 4, x - 11, y + 1, wd)
        _rect(f, x + 9, seat + 4, x + 12, y + 1, wd)
        _rect(f, x - 12, seat + 11, x + 10, seat + 13, wd)

    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.base.copy()
        x0, x1, y0, y1 = self.wx0, self.wx1, self.wy0, self.wy1
        v = self.view.render(t).astype(np.float32)
        top = max(0, self.view.horizon - int((y1 - y0) * 0.80))
        f[y0:y1, x0:x1] = v[top:top + y1 - y0, x0 + 30:x1 + 30] * 1.5
        if self.raining:
            for x, y, sp in self.drops:
                yy = int(y0 + (y + sp * t) % (y1 - y0))
                f[max(yy - 3, y0):yy, int(x)] = f[max(yy - 3, y0):yy, int(x)] * 0.5 + 150
        for q in (1, 2):  # upright bars only
            bx = x0 + (x1 - x0) * q // 3
            f[y0:y1, bx - 1:bx + 1] = rgb("#8a6646")
        fl = 0.92 + 0.05 * math.sin(t * 9) + 0.03 * math.sin(t * 23)
        light = self.amb + self.mon[..., None] * np.array([0.35, 0.75, 0.85], np.float32) * 0.75 * fl
        f = f * light
        d, m = self.desk, self.mx
        # the screen, a thin slanted face with scrolling lines
        n0 = int(t * 1.8)
        for x in range(8):
            f[d - 31 + x // 4:d - 9 - x // 5, m + 1 + x] = np.array([70, 190, 200], np.float32) * fl
        for r in range(7):
            ind, ln = self.code[(n0 + r) % 40]
            _rect(f, m + 2 + ind, d - 29 + r * 3, m + 2 + min(ind + ln, 7), d - 28 + r * 3, rgb("#f0fff0"))
        ell(f, self.cx + 6, self.fy + 1, 34, 3, 0.4)
        self._chair(f)
        c = self.k.c
        if not self._holding(t):  # mug on the desk, steaming
            gx = self.dx0 + 1
            _rect(f, gx - 4, d - 9, gx + 3, d, rgb("#e8e0d0") * 0.9)
            _rect(f, gx + 1, d - 9, gx + 3, d, rgb("#b8ae9c") * 0.9)
            for q in range(9):
                u = (t * 0.35 + q / 9) % 1
                _px(f, gx - 1 + math.sin(u * 7 + q) * 2, d - 10 - u * 17, np.array([235, 235, 235], np.float32), 0.35 * (1 - u))
        if self.cat:  # asleep on the rug, breathing
            cx, cy = 34, self.fy + 5
            br = 0.5 + 0.5 * math.sin(t * 1.5)
            col, dark = rgb("#c8803f"), rgb("#94562a")
            ell(f, cx, cy, 15, 2.5, 0.4)
            for x in range(-13, 14):
                h = int(8.2 * math.sqrt(max(0, 1 - (x / 13.5) ** 2)) + br * 1.1)
                _rect(f, cx + x, cy - h, cx + x + 1, cy, col if x % 5 else dark)
            _rect(f, cx + 8, cy - 8, cx + 16, cy - 1, col)
            _rect(f, cx + 8, cy - 10, cx + 10, cy - 8, col)
            _rect(f, cx + 13, cy - 10, cx + 15, cy - 8, col)
            _rect(f, cx + 11, cy - 5, cx + 14, cy - 4, rgb("#3a2414"))
            tw = 2 if math.sin(t * 1.1) > 0.85 else 0
            _rect(f, cx - 17, cy - 3 - tw, cx - 11, cy - tw, dark)
        f = fine(f)
        self.k.draw(f, t, shadow=False, cam=(FINE, 0.0, 0.0))
        return np.clip(f, 0, 255).astype(np.uint8)


__all__ = ["Duel", "Rest", "Vista", "KnightRoom"]
