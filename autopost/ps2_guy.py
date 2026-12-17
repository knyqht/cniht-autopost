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
JACKET = c("#a9a7a0")
TEE = c("#26261f")
JEANS = c("#2b2e36")
SHOES = c("#1d1d21")
GLOVE = c("#18181a")
LENS = c("#2bbf9a")
STEEL = c("#c8ccd0")

THIGH, SHIN, UPPER, FORE = 0.45, 0.45, 0.3, 0.27


def pose(name: str, t: float = 0.0) -> dict:
    """Joint angles (radians). Legs/arms: positive pitch swings forward."""
    p = dict(hip=(0.0, 0.0), knee=(0.0, 0.0), sh=(0.1, 0.1), roll=(0.08, 0.08), elbow=(0.15, 0.15),
             lean=0.0, head=(0.0, 0.0), seat=None, prop=None)
    if name == "walk":
        ph = t * 2 * math.pi * 0.9
        a = 0.45 * math.sin(ph)
        p.update(hip=(a, -a), knee=(max(0, -1.1 * math.sin(ph + 0.6)) + 0.1, max(0, 1.1 * math.sin(ph + 0.6)) + 0.1),
                 sh=(-0.4 * math.sin(ph), 0.4 * math.sin(ph)), elbow=(0.35, 0.35), lean=0.05,
                 head=(0.1 * math.sin(t * 0.4), -0.05))
    elif name in ("sit", "bench", "bench_drink", "computer"):
        p.update(hip=(1.5, 1.45), knee=(1.45, 1.5), sh=(0.35, 0.35), elbow=(0.9, 0.9), lean=0.05,
                 seat=0.5, head=(0.15 * math.sin(t * 0.3), -0.05))
        if name == "computer":
            k = 0.06 * math.sin(t * 9) * (math.sin(t * 0.7) > -0.3)
            p.update(sh=(0.85 + k, 0.85 - k), elbow=(0.75, 0.75), roll=(0.02, 0.02), lean=0.12,
                     head=(0.05 * math.sin(t * 0.5), 0.05))
        if name == "bench_drink":
            sip = max(0.0, math.sin(t * 0.8))
            p.update(sh=(0.35, 0.6 + 0.75 * sip), elbow=(0.9, 1.6 + 0.6 * sip), prop="mug",
                     head=(0.1, -0.05 - 0.12 * sip))
    elif name == "sit_grass":
        p.update(hip=(1.35, 1.25), knee=(2.0, 1.9), sh=(0.9, 0.85), elbow=(0.6, 0.7), lean=-0.05,
                 seat=0.14, head=(0.2 * math.sin(t * 0.25), -0.1))
    elif name in ("pet", "feed"):
        s = math.sin(t * 2.4)
        p.update(hip=(1.6, 1.0), knee=(2.45, 2.2), sh=(0.25, 0.95 + 0.18 * s), elbow=(0.15, 0.25 + 0.1 * s),
                 lean=0.45, head=(0.0, 0.35))
    elif name == "birdwatch":
        p.update(sh=(1.25, 1.25), roll=(-0.25, -0.25), elbow=(1.75, 1.75), head=(0.15 * math.sin(t * 0.5), -0.2),
                 prop="binoculars")
    elif name in ("drink", "window_drink"):
        sip = max(0.0, math.sin(t * 0.9))
        p.update(sh=(0.1, 0.55 + 0.8 * sip), elbow=(0.15, 1.7 + 0.6 * sip), prop="mug",
                 head=(0.0, -0.05 - 0.15 * sip))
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


def _hair_uv(V0):
    p = nrm_rows(V0 + 1e-6)
    return np.stack([np.arctan2(p[:, 0], -p[:, 2]) / math.pi * 2, V0[:, 1] * 1.5], 1)


def nrm_rows(a):
    return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)


def build_guy(base, yaw: float, p: dict, ground=None) -> tuple[World, dict]:
    """Return a World holding the character and a dict of useful world points."""
    w = World()
    R0 = roty(yaw)
    # leg chain relative to the hip centre, to find how high the hip must be
    legs = []
    for side, hip_a, knee_a in ((-1, p["hip"][0], p["knee"][0]), (1, p["hip"][1], p["knee"][1])):
        Rl = R0 @ rotx(hip_a)
        Rk = Rl @ rotx(-knee_a)
        knee = Rl @ np.array([0, -THIGH, 0])
        ankle = knee + Rk @ np.array([0, -SHIN, 0])
        legs.append((side, Rl, Rk, ankle))
    if p["seat"] is not None:
        hip_h = p["seat"] + 0.08
    else:
        hip_h = -min(l[3][1] for l in legs) + 0.07
    base = np.asarray(base, float)
    H = base + np.array([0, hip_h, 0])
    pts = {}
    for side, Rl, Rk, _ in legs:
        J = H + R0 @ np.array([0.1 * side, 0, 0])
        w.prim("sphere", J, (0.085, 0.085, 0.09), JEANS, R0)
        K = _limb(w, J, Rl, THIGH, 0.085, 0.068, JEANS)
        w.prim("sphere", K, (0.068, 0.068, 0.07), JEANS, Rl)
        A = _limb(w, K, Rk, SHIN, 0.066, 0.058, JEANS)
        w.prim("cyl12", A + Rk @ np.array([0, 0.03, 0]), (0.062, 0.035, 0.062), JEANS * 0.85, Rk @ rotx(math.pi))
        Rs = R0 @ rotx(0.05)
        w.prim("rbox", A + Rs @ np.array([0, -0.085, -0.045]), (0.058, 0.075, 0.13), SHOES, Rs)
        w.prim("rbox", A + Rs @ np.array([0, -0.095, -0.045]), (0.06, 0.022, 0.134), c("#d8d8d4"), Rs)
    Rt = R0 @ rotx(-p["lean"])

    def tp(x, y, z):
        return H + Rt @ np.array([x, y, z])

    # torso: waist and chest of the striped jacket, open front showing the dark tee
    w.prim("torso", tp(0, -0.03, 0), (0.215, 0.64, 0.125), JACKET, Rt, tex=5)
    w.prim("torso", tp(0, -0.02, -0.008), (0.095, 0.61, 0.124), TEE, Rt)
    w.prim("box", tp(0, 0.38, -0.1345), (0.03, 0.026, 0.002), c("#8e8e8a"), Rt, smooth=False)
    w.prim("box", tp(0, 0.35, -0.1345), (0.045, 0.007, 0.002), c("#8e8e8a"), Rt, smooth=False)
    # dark hood bunched behind the neck and a collar around it
    w.prim("rbox_soft", tp(0, 0.47, 0.075), (0.17, 0.2, 0.09), c("#1f1f22"), Rt @ rotx(-0.2))
    w.prim("rbox_soft", tp(0, 0.55, 0.012), (0.12, 0.05, 0.1), c("#1f1f22"), Rt)
    w.prim("rbox_soft", tp(0, -0.04, 0), (0.19, 0.05, 0.12), JACKET * 0.8, Rt)  # waistband
    # arms
    hands = []
    for k, side in enumerate((-1, 1)):
        S = tp(0.245 * side, 0.53, 0)
        w.prim("sphere", S, (0.064, 0.062, 0.066), JACKET, Rt, tex=5)
        Ru = Rt @ rotz(-p["roll"][k] * side) @ rotx(p["sh"][k])
        E = _limb(w, S, Ru, UPPER, 0.066, 0.056, JACKET, tex=5)
        w.prim("sphere", E, (0.056, 0.056, 0.058), JACKET, Ru, tex=5)
        Rf = Ru @ rotx(p["elbow"][k])
        Wr = _limb(w, E, Rf, FORE, 0.056, 0.048, JACKET, tex=5)
        w.prim("cyl12", Wr + Rf @ np.array([0, 0.02, 0]), (0.05, 0.03, 0.05), JACKET * 0.75, Rf @ rotx(math.pi))
        hands.append(_hand(w, Wr, Rf, side))
    # neck and head
    N = tp(0, 0.6, 0)
    w.prim("cyl12", N - Rt @ np.array([0, 0.03, 0]), (0.045, 0.11, 0.045), SKIN * 0.95, Rt)
    Rh = Rt @ roty(p["head"][0]) @ rotx(-p["head"][1])
    hc = N + Rt @ np.array([0, 0.18, 0])
    HS = np.array([0.1, 0.125, 0.11])

    def hp(x, y, z):
        return hc + Rh @ np.array([x, y, z])

    w.prim("head", hc, HS, SKIN, Rh, tex=8, uv=_face_uv(np.zeros(3), HS, HS))
    for sx in (-1, 1):
        w.prim("sphere", hp(0.1 * sx, -0.005, 0.005), (0.016, 0.03, 0.022), SKIN_D, Rh)
    w.prim("sphere", hp(0, -0.02, -0.1), (0.01, 0.03, 0.014), SKIN, Rh @ rotx(0.3))
    w.prim("sphere", hp(0, -0.045, -0.108), (0.013, 0.01, 0.01), SKIN, Rh)
    # glasses: rimless, so only the thin bridge and the temple arms are geometry (lenses are painted)
    for sx in (-1, 1):
        w.prim("box", hp(0.09 * sx, 0.012, -0.055), (0.0025, 0.0035, 0.06), STEEL, Rh, smooth=False)
    w.prim("box", hp(0, 0.02, -0.123), (0.011, 0.003, 0.003), STEEL, Rh, smooth=False)
    # shaggy hair: textured cap plus clumps (fringe over the brow, longer sides and back, messy top)
    HT = c("#1b191d")
    w.prim("sphere_hi", hp(0, 0.05, 0.022), (0.114, 0.105, 0.12), HT, Rh, tex=7, uv=_hair_uv)
    rng = np.random.default_rng(7)

    def clump(x, y, z, sc, rot):
        w.prim("cone8", hp(x, y, z), sc, HT * rng.uniform(0.85, 1.25), Rh @ rot, tex=7, uv=_hair_uv)

    for x in np.linspace(-0.09, 0.09, 8):
        clump(x, 0.1, -0.088, (0.028, rng.uniform(0.06, 0.085), 0.016),
              rotz(rng.uniform(-0.35, 0.35) - x * 2) @ rotx(math.pi + 0.32))
    for sx in (-1, 1):
        for z in (-0.075, -0.03, 0.015, 0.06):
            clump(0.105 * sx, 0.07, z, (0.03, rng.uniform(0.13, 0.17), 0.028),
                  rotz(-0.15 * sx + rng.uniform(-0.1, 0.1)) @ rotx(math.pi + rng.uniform(-0.15, 0.15)))
    for x in np.linspace(-0.09, 0.09, 6):
        clump(x, 0.06, 0.105, (0.035, rng.uniform(0.17, 0.21), 0.03), rotz(rng.uniform(-0.2, 0.2)) @ rotx(math.pi - 0.22))
    for _ in range(9):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.02, 0.08)
        clump(r * math.cos(a), 0.125, r * math.sin(a) + 0.01, (0.03, rng.uniform(0.05, 0.08), 0.03),
              rotz(rng.uniform(-1.0, 1.0)) @ rotx(rng.uniform(-1.0, 1.0)))
    # props
    if p["prop"] == "mug":
        hpos, Rf = hands[1]
        w.prim("cyl", hpos + Rf @ np.array([0, 0.0, -0.05]), (0.04, 0.1, 0.04), c("#e8e2d6"), R0 @ rotx(-0.1), smooth=True)
        w.prim("cyl", hpos + Rf @ np.array([0, 0.095, -0.05]), (0.034, 0.004, 0.034), c("#4a2c1c"), R0, smooth=True)
    elif p["prop"] == "binoculars":
        mid = (hands[0][0] + hands[1][0]) / 2
        for sx in (-1, 1):
            w.prim("cyl", mid + R0 @ np.array([0.035 * sx, 0.05, -0.02]), (0.03, 0.12, 0.03), c("#2a2a2a"),
                   R0 @ rotx(-math.pi / 2 + 0.15), smooth=True)
    pts.update(head=hc, hip=H, hands=[h[0] for h in hands], eye_dir=Rh @ np.array([0, 0, -1]))
    return w, pts
