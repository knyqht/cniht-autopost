"""The recurring character: shaggy black hair, green-tinted rimless glasses, a cheek scar,
a grey jacket with dark stripes over a dark tee, dark jeans and fingerless gloves.

Built from low-poly parts on a simple skeleton so reels can animate him
(walking, sitting, drinking, petting, bird watching, typing).
"""
from __future__ import annotations

import math

import numpy as np

from .ps2 import World, c, rotx, roty, rotz

SKIN, SKIN_D = c("#d9b59a"), c("#b98f74")
HAIR = c("#141216")
JACKET = c("#b3b1ab")
TEE = c("#2a2b22")
JEANS = c("#2c2f35")
SHOES = c("#1d1d21")
GLOVE = c("#18181a")
LENS = c("#2bbf9a")
STEEL = c("#c8ccd0")

THIGH, SHIN, UPPER, FORE = 0.45, 0.45, 0.3, 0.27


# ------------------------------------------------------------------ motion
WALK_HZ = 0.85      # gait cycles per second (two steps per cycle)
WALK_SPEED = 0.95   # metres per second, matched to stride so feet don't slide
DRINK_PERIOD = 7.0  # seconds per sip cycle: rest, raise, sip, lower, rest
SIP_AT, SET_AT = 2.7, 4.9  # within a cycle: when the sip sound and the mug clink happen


def _rng(seed, salt):
    return np.random.default_rng((seed * 7919 + salt) % (1 << 32))


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def wander(t, seed, f=0.25, salt=0):
    """Smooth, non-repeating drift in about [-1, 1] (sum of incommensurate sines)."""
    r = _rng(seed, salt)
    ph = r.uniform(0, 2 * math.pi, 3)
    return (math.sin(2 * math.pi * f * t + ph[0]) * 0.55 + math.sin(2 * math.pi * f * 1.37 * t + ph[1]) * 0.3
            + math.sin(2 * math.pi * f * 2.21 * t + ph[2]) * 0.15)


def keyed(t, seed, salt, gap=(1.6, 3.6), move=0.55, amp=(0.35, 0.12)):
    """Glances: hold a look, then turn to a new one with an eased move (how people really look around)."""
    r = _rng(seed, salt)
    k0, k1, start = np.zeros(2), np.zeros(2), 0.0
    tt = r.uniform(0.3, gap[1])
    while tt <= t:
        k0 = k1
        k1 = np.array([r.uniform(-amp[0], amp[0]), r.uniform(-amp[1], amp[1])])
        start = tt
        tt += r.uniform(*gap)
    e = ease((t - start) / move) if start > 0 else 1.0
    return k0 + (k1 - k0) * e


def blink(t, seed):
    """0 = open, 1 = shut. Blinks every 2-5 s, sometimes a double blink."""
    r = _rng(seed, 99)
    tt = r.uniform(0.5, 2.5)
    while tt < t + 1:
        d = t - tt
        if 0 <= d < 0.16:
            return 1 - abs(d - 0.07) / 0.09 if d < 0.16 else 0.0
        if r.random() < 0.2:
            d2 = t - (tt + 0.3)
            if 0 <= d2 < 0.16:
                return max(0.0, 1 - abs(d2 - 0.07) / 0.09)
        tt += r.uniform(2.0, 5.0)
    return 0.0


def typing_bursts(seed, dur=20.0):
    """Key-press times while he types; the audio uses the same list so clicks match his hands."""
    r = _rng(seed, 7)
    keys, tt = [], 0.6
    while tt < dur:
        end = tt + r.uniform(1.0, 3.0)
        while tt < end:
            keys.append(tt)
            tt += r.uniform(0.07, 0.2)
        tt += r.uniform(0.6, 1.8)
    return keys


def _drink(t):
    """Arm raise 0..1 and sip 0..1 over the scripted drinking cycle."""
    c_ = t % DRINK_PERIOD
    raise_ = ease((c_ - 1.6) / 0.9) * (1 - ease((c_ - 3.8) / 1.0))
    sip = ease((c_ - 2.45) / 0.35) * (1 - ease((c_ - 3.5) / 0.4))
    return raise_, sip


def pose(name: str, t: float = 0.0, seed: int = 0) -> dict:
    """Joint angles (radians) and body offsets for one moment of an activity.
    Legs/arms: positive pitch swings forward. Everything layers small, smooth, never-quite-repeating
    motion (breathing, glances, weight shifts, blinks, hair in the wind) over the main action."""
    breath = 0.5 + 0.5 * math.sin(2 * math.pi * t / 4.3 + seed % 7)
    look = keyed(t, seed, 1)
    p = dict(hip=(0.02, 0.02), knee=(0.05, 0.05), foot=(0.0, 0.0), sh=(0.06, 0.06), roll=(0.1, 0.1),
             elbow=(0.22, 0.22), wrist=(0.1, 0.1), lean=0.03 + 0.012 * breath, twist=0.0, side=0.0,
             pyaw=0.0, proll=0.0, sway=0.0, head=(look[0] * 0.6, -0.04 + look[1] * 0.5), head_roll=0.0,
             breath=breath, blink=blink(t, seed), hair=(0.0, 0.0), seat=None, prop=None, mug_hand=1)
    wind = wander(t, seed, 0.35, 5)
    p["hair"] = (0.05 * wind, 0.04 * wander(t, seed, 0.5, 6))
    if name == "walk":
        ph = t * WALK_HZ
        legs = []
        for off in (0.0, 0.5):
            f_ = (ph + off) % 1.0
            hip = 0.06 + 0.31 * math.cos(2 * math.pi * f_)
            knee = (0.06 + 0.2 * math.exp(-((f_ - 0.12) / 0.08) ** 2)
                    + 1.05 * math.exp(-((f_ - 0.74) / 0.1) ** 2))
            foot = (-0.22 * (math.exp(-(f_ / 0.06) ** 2) + math.exp(-((f_ - 1) / 0.06) ** 2))
                    + 0.5 * math.exp(-((f_ - 0.6) / 0.07) ** 2) - 0.05)
            legs.append((hip, knee, foot))
        c2 = math.cos(2 * math.pi * ph)
        p.update(hip=(legs[0][0], legs[1][0]), knee=(legs[0][1], legs[1][1]), foot=(legs[0][2], legs[1][2]),
                 sh=(0.05 - 0.3 * c2, 0.05 + 0.3 * c2),
                 elbow=(0.28 + 0.2 * max(0.0, -c2), 0.28 + 0.2 * max(0.0, c2)), roll=(0.12, 0.12),
                 lean=0.07 + 0.01 * breath, pyaw=0.1 * c2, twist=-0.13 * c2,
                 proll=0.04 * math.sin(2 * math.pi * ph), sway=0.022 * math.sin(2 * math.pi * ph),
                 head=(look[0] * 0.8, -0.06 + 0.02 * math.cos(4 * math.pi * ph) + look[1] * 0.4),
                 head_roll=-0.02 * math.sin(2 * math.pi * ph))
        p["hair"] = (p["hair"][0] + 0.04 * math.cos(4 * math.pi * ph) - 0.05, p["hair"][1])
    elif name in ("bench", "bench_drink", "computer", "sit"):
        w1, w2 = wander(t, seed, 0.12, 2), wander(t, seed, 0.2, 3)
        p.update(hip=(1.5 + 0.03 * w1, 1.42), knee=(1.4, 1.55 + 0.08 * w2), foot=(-0.05, 0.05),
                 sh=(0.32, 0.36), roll=(0.15, 0.15), elbow=(0.95, 0.9), wrist=(0.3, 0.3),
                 lean=0.05 + 0.04 * w1 + 0.012 * breath, seat=0.5, twist=0.04 * w2,
                 head=(look[0] * 0.8, -0.03 + look[1] * 0.6))
        if name == "computer":
            keys = typing_bursts(seed)
            hit = [0.0, 0.0]
            for i, k in enumerate(keys):
                d = t - k
                if 0 <= d < 0.18:
                    hit[i % 2] = max(hit[i % 2], math.exp(-d / 0.05))
            typing = any(0 <= t - k < 0.6 for k in keys)
            read = 0.0 if typing else ease(min(1.0, (t - max([k for k in keys if k <= t] or [0])) / 0.8))
            p.update(sh=(0.82 - 0.25 * read, 0.85 - 0.1 * read), elbow=(0.78 + 0.2 * read, 0.75 + 0.05 * read),
                     wrist=(-0.15 - 0.12 * hit[0], -0.15 - 0.12 * hit[1]), roll=(0.04, 0.04),
                     lean=0.16 - 0.1 * read + 0.01 * breath + 0.02 * w1,
                     head=(0.03 * w2 + 0.12 * look[0] * read, 0.06 + 0.03 * math.sin(t * 0.9) + look[1] * 0.2 * read))
        if name == "bench_drink":
            r_, sip = _drink(t)
            p.update(sh=(0.32, 0.36 + 0.62 * r_ + 0.2 * sip), elbow=(0.95, 0.9 + 1.25 * r_ + 0.2 * sip),
                     wrist=(0.3, 0.3 - 0.3 * r_ - 0.4 * sip), prop="mug", ik={1: ((0.03, -0.1, -0.2), r_)},
                     head=(look[0] * 0.6 * (1 - r_), -0.03 + look[1] * 0.5 * (1 - r_) - 0.22 * sip))
    elif name == "sit_grass":
        w1 = wander(t, seed, 0.1, 2)
        p.update(hip=(1.3, 1.22), knee=(2.05, 1.92), sh=(0.95, 0.88), roll=(0.05, 0.05),
                 elbow=(0.55 + 0.04 * w1, 0.65), lean=-0.02 + 0.03 * w1 + 0.015 * breath, seat=0.14,
                 head=(look[0] * 1.2, -0.12 + look[1] * 0.6), head_roll=0.03 * w1)
        p["hair"] = (p["hair"][0] * 1.6, p["hair"][1] * 1.6)
    elif name in ("pet", "feed"):
        w1 = wander(t, seed, 0.15, 2)
        if name == "pet":
            cyc = (t % 1.9) / 1.9  # one stroke: reach, slide along the back, lift away
            reach = ease(cyc / 0.25) * (1 - ease((cyc - 0.75) / 0.25))
            slide = ease((cyc - 0.2) / 0.55)
            arm = dict(sh=(0.25, 0.72 + 0.32 * reach - 0.12 * slide), elbow=(0.2, 0.18 + 0.42 * slide),
                       wrist=(0.2, 0.35 - 0.4 * reach))
            head = (0.06 * w1 + 0.1 * look[0], 0.42 + 0.05 * math.sin(t * 0.7))
        else:
            cyc = (t % 3.2) / 3.2  # crumb toss: wind up, quick flick, relax
            flick = ease((cyc - 0.55) / 0.08) * (1 - ease((cyc - 0.7) / 0.25))
            wind_ = ease((cyc - 0.3) / 0.25) * (1 - ease((cyc - 0.55) / 0.06))
            arm = dict(sh=(0.3, 0.55 - 0.25 * wind_ + 0.75 * flick), elbow=(0.3, 1.1 + 0.4 * wind_ - 0.9 * flick),
                       wrist=(0.2, 0.5 - 0.8 * flick))
            head = (0.12 * look[0], 0.3 + 0.05 * w1)
        p.update(hip=(1.6, 1.0), knee=(2.45, 2.2), foot=(0.0, 0.35), lean=0.42 + 0.04 * w1 + 0.015 * breath,
                 roll=(0.1, 0.08), head=head, head_roll=0.12 + 0.04 * w1, **arm)
    elif name == "birdwatch":
        # tracks the flock through the binoculars, now and then lowers them to look with bare eyes
        c_ = t % 9.0
        lower = ease((c_ - 5.5) / 0.6) * (1 - ease((c_ - 7.6) / 0.6))
        pan = 0.25 * math.sin(t * 0.22) + 0.05 * wander(t, seed, 0.3, 3)
        p.update(sh=(1.3 - 0.95 * lower, 1.3 - 0.95 * lower), roll=(-0.5 + 0.55 * lower, -0.5 + 0.55 * lower),
                 elbow=(1.95 - 1.2 * lower, 1.95 - 1.2 * lower), wrist=(-0.2, -0.2), twist=pan * 0.5, bino_up=1 - lower,
                 ik={0: ((-0.05, -0.04, -0.2), 1 - lower), 1: ((0.05, -0.04, -0.2), 1 - lower)},
                 head=(pan * 0.5 + look[0] * 0.3 * lower, -0.22 + 0.1 * lower), prop="binoculars",
                 hip=(0.02, 0.06), knee=(0.03, 0.14), proll=0.03, sway=0.02)
    elif name in ("drink", "window_drink", "idle"):
        # standing with weight on one leg, switching sides now and then
        shift = wander(t, seed, 0.06, 4)
        wl, wr = max(0.0, shift), max(0.0, -shift)
        r_, sip = _drink(t) if name != "idle" else (0.0, 0.0)
        p.update(hip=(0.02 + 0.05 * wr, 0.02 + 0.05 * wl), knee=(0.03 + 0.16 * wr, 0.03 + 0.16 * wl),
                 proll=0.05 * shift, sway=0.03 * shift, side=-0.035 * shift,
                 sh=(0.06, 0.2 + 0.55 * r_ + 0.2 * sip) if name != "idle" else (0.06, 0.06),
                 elbow=(0.22, 1.25 + 0.95 * r_ + 0.2 * sip) if name != "idle" else (0.22, 0.22),
                 ik={1: ((0.03, -0.1, -0.2), r_)},
                 wrist=(0.1, 0.2 - 0.3 * r_ - 0.35 * sip),
                 prop="mug" if name != "idle" else None,
                 head=(look[0] * 0.7 * (1 - r_), -0.04 + look[1] * 0.5 * (1 - r_) - 0.24 * sip))
    return p


def _seg(w, joint, R, length, hw, hd, col, tex=-1):
    w.prim("box", joint, (hw, length, hd), col, R @ rotx(math.pi), smooth=False, tex=tex)
    return joint + R @ np.array([0, -length, 0])


def _limb(w, joint, R, length, r0, r1, col, tex=-1):
    """Tapered 12-sided cylinder hanging from a joint along R's -y."""
    from .ps2 import PRIMS
    V0, F = PRIMS["cyl12"]
    V = V0.copy()
    rad = r0 + (r1 - r0) * V[:, 1]
    V[:, 0] *= rad
    V[:, 2] *= rad * 1.05
    V[:, 1] *= -length
    Vw = V @ R.T + joint
    uv = np.stack([np.arctan2(V0[:, 2], V0[:, 0]) / math.pi * 1.5, -V[:, 1] * 12], 1) if tex >= 0 else None
    w.add(Vw, F, col, True, tex, uv)
    return joint + R @ np.array([0, -length, 0])


def _frame(down, pole):
    """Rotation whose -y axis points along `down`, with x roughly across `pole`."""
    yv = -down / (np.linalg.norm(down) + 1e-9)
    xv = np.cross(pole, yv)
    if np.linalg.norm(xv) < 1e-6:
        xv = np.cross([0.0, 0.0, 1.0], yv)
    xv /= np.linalg.norm(xv)
    zv = np.cross(xv, yv)
    return np.stack([xv, yv, zv], 1)


def _two_bone(S, T, pole, Rt, UPPER=UPPER, FORE=FORE):
    """Analytic two-bone IK for the arm: shoulder S reaches hand target T, elbow bends toward `pole`."""
    reach = UPPER + FORE + 0.08
    d_vec = T - S
    d = min(np.linalg.norm(d_vec), reach - 1e-3)
    dirv = d_vec / (np.linalg.norm(d_vec) + 1e-9)
    F = FORE + 0.08
    cos_a = np.clip((UPPER ** 2 + d ** 2 - F ** 2) / (2 * UPPER * d), -1, 1)
    perp = pole - dirv * (pole @ dirv)
    perp /= np.linalg.norm(perp) + 1e-9
    E = S + UPPER * (cos_a * dirv + math.sqrt(1 - cos_a ** 2) * perp)
    W = S + dirv * d
    side_ref = Rt @ np.array([1.0, 0, 0])
    return _frame(E - S, side_ref), _frame(W - E, side_ref)


def _hand(w, wrist, Rf, side):
    """Fingerless black glove: padded palm with bare fingertips."""
    Rp = Rf @ rotx(math.pi)
    w.prim("rbox", wrist, (0.04, 0.075, 0.022), GLOVE, Rp)
    tip = wrist + Rf @ np.array([0, -0.075, 0])
    for k, x in enumerate((-0.027, -0.009, 0.009, 0.027)):
        L = (0.035, 0.042, 0.04, 0.032)[k]
        w.prim("cyl", tip + Rf @ np.array([x, 0.008, 0]), (0.0095, L, 0.0095), GLOVE, Rp)
        w.prim("cyl", tip + Rf @ np.array([x, 0.008 - L * 0.55, 0]), (0.009, L * 0.6, 0.009), SKIN, Rp @ rotx(0.25))
    w.prim("cyl", wrist + Rf @ np.array([-0.035 * side, -0.03, -0.012]), (0.01, 0.04, 0.01), SKIN,
           Rp @ rotz(0.6 * side) @ rotx(-0.3))
    return tip + Rf @ np.array([0, -0.03, 0]), Rf


def _face_uv(off, sc, head_sc):
    """Spherical face-map uv for a part of the head (offset/scale given in head space)."""
    def f(V0):
        p = nrm_rows((V0 * sc + off) / head_sc)
        u = np.arctan2(p[:, 0], -p[:, 2]) / (2 * math.pi) + 0.5
        v = np.arccos(np.clip(p[:, 1], -1, 1)) / math.pi
        return np.stack([u, v], 1)
    return f


def _hair_len(a):
    """How far the hair hangs (polar angle, degrees) at angle `a` around the head (0 = face)."""
    pts = [(0.0, 84), (0.12, 92), (0.35, 101), (0.6, 104), (0.85, 118), (1.3, 132), (2.2, 150), (math.pi, 163)]
    a = abs((a + math.pi) % (2 * math.pi) - math.pi)
    xs, ys = zip(*pts)
    return float(np.interp(a, xs, ys))


def _hair_shell(w, center, R, col, M=32, rows=12, size=(0.113, 0.108, 0.126), drop=0.17, smooth=True):
    """Longish centre-parted hair as one mesh: a bowl over the skull whose rim hangs straight down,
    short over the brows, to the jaw at the sides and to the nape at the back, with a ragged edge."""
    rng = np.random.default_rng(11)
    sx, sy, sz = size
    V, F, UV = [np.array([0.0, sy * 1.02, 0.0])], [], [(0.0, 0.0)]
    for i in range(M):
        a = 2 * math.pi * i / M
        L = _hair_len(a) + rng.uniform(-4, 5) + (7 if i % 2 else 0)  # zig-zag tips read as locks
        for r in range(1, rows + 1):
            pol = math.radians(L * r / rows)
            flare = 1.0 + 0.025 * (r / rows) ** 2
            if pol <= math.pi / 2:
                y = math.cos(pol) * sy
                h = math.sin(pol) * flare
            else:  # below the equator the hair hangs down instead of curving under the head
                y = -(pol - math.pi / 2) / (math.pi / 2) * drop
                h = flare
            # part in the middle: a slight dip along the front-back centre line on top
            dip = 0.008 * math.exp(-((math.sin(a)) / 0.12) ** 2) * (1 - r / rows) if r < rows / 2 else 0.0
            V.append(np.array([math.sin(a) * h * sx, y - dip, -math.cos(a) * h * sz]))
            UV.append((L * r / rows / 40, i / M * 6))
    for i in range(M):
        i2 = (i + 1) % M
        F.append((0, 1 + i2 * rows, 1 + i * rows))
        for r in range(rows - 1):
            a0, a1 = 1 + i * rows + r, 1 + i2 * rows + r
            F += [(a0, a1, a0 + 1), (a1, a1 + 1, a0 + 1)]
    Vw = np.array(V) @ R.T + center
    w.add(Vw, np.array(F), col, smooth, 7, np.array(UV))


def _hair_uv(V0):
    p = nrm_rows(V0 + 1e-6)
    return np.stack([np.arctan2(p[:, 0], -p[:, 2]) / math.pi * 2, V0[:, 1] * 1.5], 1)


def nrm_rows(a):
    return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)


def _style():
    try:
        import tomllib
        from pathlib import Path
        cfg = tomllib.loads((Path(__file__).resolve().parent.parent / "config.toml").read_text("utf8"))
        return cfg.get("character_style", "blocky")
    except Exception:
        return "blocky"


STYLE = _style()


def build_guy(base, yaw: float, p: dict, ground=None) -> tuple[World, dict]:
    """Return a World holding the character and a dict of useful world points."""
    if STYLE == "blocky":
        from .ps2_blocky import build_blocky
        return build_blocky(base, yaw, p)
    w = World()
    R0 = roty(yaw)
    Rp = R0 @ roty(p["pyaw"]) @ rotz(p["proll"])  # pelvis
    # leg chain relative to the hip centre, to find how high the hip must be
    legs = []
    for k, side in enumerate((-1, 1)):
        Rl = Rp @ rotx(p["hip"][k])
        Rk = Rl @ rotx(-p["knee"][k])
        knee = Rp @ np.array([0.1 * side, 0, 0]) + Rl @ np.array([0, -THIGH, 0])
        ankle = knee + Rk @ np.array([0, -SHIN, 0])
        legs.append((side, Rl, Rk, ankle, p["foot"][k]))
    if p["seat"] is not None:
        hip_h = p["seat"] + 0.08
    else:
        hip_h = -min(l[3][1] for l in legs) + 0.07
    base = np.asarray(base, float)
    H = base + np.array([0, hip_h, 0]) + R0 @ np.array([p["sway"], 0, 0])
    pts = {}
    for side, Rl, Rk, _, foot in legs:
        J = H + Rp @ np.array([0.1 * side, 0, 0])
        w.prim("sphere", J, (0.085, 0.085, 0.09), JEANS, R0)
        K = _limb(w, J, Rl, THIGH, 0.085, 0.068, JEANS, tex=6)
        w.prim("sphere", K, (0.068, 0.068, 0.07), JEANS, Rl)
        A = _limb(w, K, Rk, SHIN, 0.066, 0.058, JEANS, tex=6)
        w.prim("cyl12", A + Rk @ np.array([0, 0.03, 0]), (0.062, 0.035, 0.062), JEANS * 0.85, Rk @ rotx(math.pi))
        Rs = R0 @ rotx(0.05 - foot)
        w.prim("rbox", A + Rs @ np.array([0, -0.085, -0.045]), (0.058, 0.075, 0.13), SHOES, Rs)
        w.prim("rbox", A + Rs @ np.array([0, -0.1, -0.045]), (0.061, 0.03, 0.136), c("#e2e0da"), Rs)
        w.prim("rbox", A + Rs @ np.array([0, -0.098, -0.15]), (0.05, 0.035, 0.032), c("#e2e0da"), Rs)  # toe cap
        for k_ in range(3):  # laces
            w.prim("box", A + Rs @ np.array([0, -0.03 - 0.008 * k_, -0.07 - 0.022 * k_]), (0.025, 0.003, 0.004),
                   c("#dcdad4"), Rs @ rotx(-0.5), smooth=False)
    Rt = Rp @ roty(p["twist"]) @ rotz(p["side"]) @ rotx(-p["lean"])
    br = p["breath"]

    def tp(x, y, z):
        return H + Rt @ np.array([x, y, z])

    # torso: waist and chest of the striped jacket, open front showing the dark tee
    w.prim("torso", tp(0, -0.03, 0), (0.215, 0.64 * (1 + 0.006 * br), 0.125 * (1 + 0.025 * br)), JACKET, Rt, tex=5)
    w.prim("torso", tp(0, -0.02, -0.008), (0.095, 0.61 * (1 + 0.006 * br), 0.124 * (1 + 0.025 * br)), TEE, Rt)
    w.prim("box", tp(0, 0.38, -0.1345), (0.03, 0.026, 0.002), c("#8e8e8a"), Rt, smooth=False)
    w.prim("box", tp(0, 0.35, -0.1345), (0.045, 0.007, 0.002), c("#8e8e8a"), Rt, smooth=False)
    # dark hood bunched behind the neck and a collar around it
    HOOD = c("#20211b")
    w.prim("rbox_soft", tp(0, 0.47, 0.075), (0.17, 0.2, 0.09), HOOD, Rt @ rotx(-0.2))
    w.prim("rbox_soft", tp(0, 0.55, 0.012), (0.125, 0.055, 0.105), HOOD, Rt)
    for sx in (-1, 1):  # hood lining folding over the shoulders, zip edges, front pockets
        w.prim("rbox_soft", tp(0.085 * sx, 0.5, -0.06), (0.04, 0.09, 0.05), HOOD, Rt @ rotz(0.35 * sx))
        w.prim("box", tp(0.097 * sx, -0.02, -0.119), (0.004, 0.55, 0.004), c("#5c5c5e"), Rt, smooth=False)
        w.prim("rbox", tp(0.14 * sx, 0.02, -0.108), (0.05, 0.13, 0.012), JACKET * 0.86, Rt @ rotz(-0.12 * sx), tex=5)
    w.prim("rbox_soft", tp(0, -0.04, 0), (0.19, 0.05, 0.12), JACKET * 0.8, Rt)  # waistband
    N = tp(0, 0.6, 0)
    Rh = Rt @ roty(p["head"][0]) @ rotx(-p["head"][1]) @ rotz(p["head_roll"])
    hc = N + Rt @ np.array([0, 0.18, 0])
    # arms: forward kinematics from the pose, optionally pulled to a target by two-bone IK
    hands = []
    for k, side in enumerate((-1, 1)):
        S = tp(0.245 * side, 0.53 + 0.006 * br, 0)
        w.prim("sphere", S, (0.064, 0.062, 0.066), JACKET, Rt, tex=5)
        Ru = Rt @ rotz(-p["roll"][k] * side) @ rotx(p["sh"][k])
        Rf = Ru @ rotx(p["elbow"][k])
        ik = (p.get("ik") or {}).get(k)
        if ik and ik[1] > 0.001:
            fk_hand = S + Ru @ np.array([0, -UPPER, 0]) + Rf @ np.array([0, -FORE - 0.08, 0])
            goal = hc + Rh @ np.array(ik[0])
            goal = fk_hand + (goal - fk_hand) * ease(ik[1])
            Ru, Rf = _two_bone(S, goal, Rt @ np.array([0.7 * side, -1.0, 0.25]), Rt)
        E = _limb(w, S, Ru, UPPER, 0.066, 0.056, JACKET, tex=5)
        w.prim("sphere", E, (0.056, 0.056, 0.058), JACKET, Ru, tex=5)
        Wr = _limb(w, E, Rf, FORE, 0.056, 0.048, JACKET, tex=5)
        w.prim("cyl12", Wr + Rf @ np.array([0, 0.02, 0]), (0.05, 0.03, 0.05), JACKET * 0.75, Rf @ rotx(math.pi))
        hands.append(_hand(w, Wr, Rf @ rotx(p["wrist"][k]), side))
    # neck and head
    w.prim("cyl12", N - Rt @ np.array([0, 0.03, 0]), (0.045, 0.11, 0.045), SKIN * 0.95, Rt)
    HS = np.array([0.1, 0.125, 0.11])

    def hp(x, y, z):
        return hc + Rh @ np.array([x, y, z])

    w.prim("head", hc, HS, SKIN, Rh, tex=8, uv=_face_uv(np.zeros(3), HS, HS))
    for sx in (-1, 1):
        w.prim("sphere", hp(0.1 * sx, -0.005, 0.005), (0.016, 0.03, 0.022), SKIN_D, Rh)
    w.prim("sphere", hp(0, -0.02, -0.1), (0.01, 0.03, 0.014), SKIN, Rh @ rotx(0.3))
    w.prim("sphere", hp(0, -0.043, -0.104), (0.011, 0.009, 0.008), SKIN * 0.97, Rh)
    # eyelids close over the painted eyes when he blinks
    if p["blink"] > 0.15:
        lid = SKIN * 0.82 + c("#2bbf9a") * 0.12
        h = 0.02 * min(1.0, p["blink"] * 1.3)
        for sx in (-1, 1):
            Rl_ = Rh @ roty(-0.42 * sx)
            w.prim("box", hp(0.042 * sx, 0.016 - h, -0.1), (0.021, h, 0.004), lid, Rl_, smooth=False)
            w.prim("box", hp(0.042 * sx, 0.016 - h - 0.002, -0.101), (0.021, 0.0025, 0.004), c("#1c1414"), Rl_,
                   smooth=False)
    # glasses: narrow rectangular green lenses (painted) under a thin dark top bar, dark temple arms
    FR = c("#2a2a2e")
    for sx in (-1, 1):
        Rg = Rh @ roty(-0.4 * sx)
        w.prim("box", hp(0.043 * sx, 0.0165, -0.106), (0.026, 0.0022, 0.003), FR, Rg, smooth=False)
        w.prim("box", hp(0.091 * sx, 0.014, -0.05), (0.0022, 0.003, 0.058), FR, Rh, smooth=False)
    w.prim("box", hp(0, 0.014, -0.116), (0.012, 0.0022, 0.003), FR, Rh, smooth=False)
    # hair: neat, longish and centre-parted; bangs sweep down to the brows, sides cover the ears,
    # the back reaches the nape
    HT = c("#221f26")
    _hair_shell(w, hc + Rh @ np.array([0, 0.04, 0.008]), Rh @ rotx(p["hair"][0] * 0.5) @ rotz(p["hair"][1] * 0.5), HT)
    # props
    if p["prop"] == "mug":
        hpos, Rf = hands[1]
        w.prim("cyl", hpos + Rf @ np.array([0, 0.0, -0.05]), (0.04, 0.1, 0.04), c("#e8e2d6"), R0 @ rotx(-0.1), smooth=True)
        w.prim("cyl", hpos + Rf @ np.array([0, 0.095, -0.05]), (0.034, 0.004, 0.034), c("#4a2c1c"), R0, smooth=True)
    elif p["prop"] == "binoculars":
        if p.get("bino_up", 1) > 0.5:  # held to his eyes: follow the head
            for sx in (-1, 1):
                w.prim("cyl12", hp(0.035 * sx, 0.01, -0.105), (0.026, 0.12, 0.026), c("#2a2a2a"), Rh @ rotx(-math.pi / 2))
                w.prim("cyl12", hp(0.035 * sx, 0.01, -0.225), (0.029, 0.01, 0.029), c("#101012"), Rh @ rotx(-math.pi / 2))
        else:  # lowered to chest height in both hands
            mid = (hands[0][0] + hands[1][0]) / 2
            for sx in (-1, 1):
                w.prim("cyl12", mid + R0 @ np.array([0.035 * sx, 0.0, 0.05]), (0.026, 0.12, 0.026), c("#2a2a2a"),
                       R0 @ rotx(-math.pi / 2 + 0.3))
    pts.update(head=hc, hip=H, hands=[h[0] for h in hands], eye_dir=Rh @ np.array([0, 0, -1]))
    return w, pts
