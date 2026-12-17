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
JACKET = c("#b4b2aa")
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
        K = _seg(w, J, Rl, THIGH, 0.075, 0.08, JEANS)
        A = _seg(w, K, Rk, SHIN, 0.065, 0.07, JEANS)
        w.prim("box", A + R0 @ np.array([0, -0.07, -0.05]), (0.06, 0.08, 0.13), SHOES, R0, smooth=False)
    Rt = R0 @ rotx(-p["lean"])
    # torso: jacket, open front showing the tee, a small chest print, hood
    w.prim("box", H, (0.21, 0.6, 0.125), JACKET, Rt, smooth=False, tex=5)
    w.prim("box", H + Rt @ np.array([0, 0.04, -0.126]), (0.075, 0.54, 0.004), TEE, Rt, smooth=False)
    w.prim("box", H + Rt @ np.array([0, 0.3, -0.131]), (0.04, 0.05, 0.003), c("#8a8a86"), Rt, smooth=False)
    w.prim("box", H + Rt @ np.array([0, 0.47, 0.07]), (0.17, 0.17, 0.08), c("#202022"), Rt, smooth=False)
    w.prim("box", H + Rt @ np.array([0, 0.56, -0.02]), (0.13, 0.06, 0.1), c("#202022"), Rt, smooth=False)
    # arms
    hands = []
    for k, side in enumerate((-1, 1)):
        S = H + Rt @ np.array([0.255 * side, 0.55, 0])
        Ru = Rt @ rotz(-p["roll"][k] * side) @ rotx(p["sh"][k])
        E = _seg(w, S, Ru, UPPER, 0.06, 0.065, JACKET, tex=5)
        Rf = Ru @ rotx(p["elbow"][k])
        Wr = _seg(w, E, Rf, FORE, 0.055, 0.06, JACKET, tex=5)
        _seg(w, Wr, Rf, 0.07, 0.045, 0.03, GLOVE)
        w.prim("box", Wr + Rf @ np.array([0, -0.07, 0]), (0.042, 0.035, 0.028), SKIN, Rf @ rotx(math.pi), smooth=False)
        hands.append((Wr + Rf @ np.array([0, -0.08, 0]), Rf))
    # neck and head
    N = H + Rt @ np.array([0, 0.6, 0])
    w.prim("cyl", N, (0.045, 0.08, 0.045), SKIN, Rt, smooth=True)
    Rh = Rt @ roty(p["head"][0]) @ rotx(-p["head"][1])
    hc = N + Rt @ np.array([0, 0.18, 0])

    def hp(x, y, z):
        return hc + Rh @ np.array([x, y, z])

    w.prim("sphere", hc, (0.1, 0.125, 0.11), SKIN, Rh)
    w.prim("sphere", hp(0, -0.07, -0.02), (0.075, 0.05, 0.08), SKIN, Rh)  # jaw
    for sx in (-1, 1):
        w.prim("sphere_lo", hp(0.103 * sx, 0.0, 0.0), (0.018, 0.032, 0.024), SKIN_D, Rh)
    w.prim("cone", hp(0, -0.005, -0.108), (0.017, 0.04, 0.016), SKIN_D, Rh @ rotx(-math.pi / 2), smooth=False)
    w.prim("box", hp(0, -0.063, -0.1), (0.026, 0.005, 0.004), c("#8a5c52"), Rh, smooth=False)
    w.prim("box", hp(0.052, -0.035, -0.094), (0.024, 0.004, 0.004), c("#7a4a42"), Rh @ rotz(0.65), smooth=False)
    # glasses: rimless green lenses, thin bridge and arms
    for sx in (-1, 1):
        w.prim("box", hp(0.046 * sx, 0.005, -0.112), (0.036, 0.034, 0.004), LENS, Rh, smooth=False)
        w.prim("box", hp(0.088 * sx, 0.03, -0.06), (0.003, 0.004, 0.055), STEEL, Rh, smooth=False)
    w.prim("box", hp(0, 0.028, -0.114), (0.012, 0.005, 0.004), STEEL, Rh, smooth=False)
    # shaggy hair: cap, fringe falling over the brow, longer sides and back
    w.prim("sphere", hp(0, 0.04, 0.012), (0.118, 0.105, 0.124), HAIR, Rh)
    rng = np.random.default_rng(7)
    for x in np.linspace(-0.085, 0.085, 6):
        tilt = rng.uniform(-0.25, 0.25)
        w.prim("cone", hp(x, 0.1, -0.1), (0.032, 0.085, 0.02), HAIR, Rh @ rotz(tilt) @ rotx(math.pi + 0.25), smooth=False)
    for sx in (-1, 1):
        for z in (-0.06, 0.0, 0.05):
            w.prim("cone", hp(0.108 * sx, 0.06, z), (0.03, 0.15, 0.03), HAIR, Rh @ rotz(-0.12 * sx) @ rotx(math.pi), smooth=False)
    for x in np.linspace(-0.08, 0.08, 5):
        w.prim("cone", hp(x, 0.05, 0.1), (0.035, 0.17, 0.03), HAIR, Rh @ rotx(math.pi - 0.2), smooth=False)
    for k in range(3):
        a = rng.uniform(0, 2 * math.pi)
        w.prim("cone", hp(0.06 * math.cos(a), 0.12, 0.06 * math.sin(a)), (0.022, 0.045, 0.022), HAIR,
               Rh @ rotz(rng.uniform(-0.8, 0.8)) @ rotx(rng.uniform(-0.8, 0.8)), smooth=False)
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
