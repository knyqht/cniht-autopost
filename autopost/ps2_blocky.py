"""The same character as a blocky toy-figure avatar: block body and limbs (with knees and elbows
so every pose and IK reach still works), a rounded-cylinder head with a cartoon face, chunky
centre-parted hair, the green rectangular glasses, the cheek scar, the striped grey jacket over
the olive tee, dark hood, jeans and black-and-white sneakers.
"""
from __future__ import annotations

import math

import numpy as np

from .ps2 import World, c, rotx, roty, rotz
from .ps2_guy import (GLOVE, JACKET, JEANS, SHOES, SKIN, TEE, _hair_uv, _two_bone, ease)

THIGH, SHIN, UPPER, FORE = 0.4, 0.4, 0.28, 0.26
HOOD = c("#20211b")
WHITE = c("#e2e0da")
FR = c("#2a2a2e")
HEAD_R, HEAD_H = 0.165, 0.155  # radius, half height


def _block(w, joint, R, length, hw, hd, col, tex=-1):
    """Bevelled block hanging from a joint along R's -y; returns the far end."""
    w.prim("bbox", joint, (hw, length, hd), col, R @ rotx(math.pi), tex=tex)
    return joint + R @ np.array([0, -length, 0])


def _head_uv(V0):
    u = np.arctan2(V0[:, 0], -V0[:, 2]) / (2 * math.pi) + 0.5
    v = (1 - V0[:, 1]) / 2
    return np.stack([u, v], 1)


def build_blocky(base, yaw: float, p: dict) -> tuple[World, dict]:
    w = World()
    R0 = roty(yaw)
    Rp = R0 @ roty(p["pyaw"]) @ rotz(p["proll"])
    legs = []
    for k, side in enumerate((-1, 1)):
        Rl = Rp @ rotx(p["hip"][k])
        Rk = Rl @ rotx(-p["knee"][k])
        knee = Rp @ np.array([0.125 * side, 0, 0]) + Rl @ np.array([0, -THIGH, 0])
        ankle = knee + Rk @ np.array([0, -SHIN, 0])
        legs.append((side, Rl, Rk, ankle, p["foot"][k]))
    if p["seat"] is not None:
        hip_h = p["seat"] + 0.08
    else:
        hip_h = -min(l[3][1] for l in legs) + 0.06
    base = np.asarray(base, float)
    H = base + np.array([0, hip_h, 0]) + R0 @ np.array([p["sway"], 0, 0])
    # legs: jeans blocks with a knee cube, sneakers with white sole and toe cap
    for side, Rl, Rk, _, foot in legs:
        J = H + Rp @ np.array([0.125 * side, 0.04, 0])
        K = _block(w, J, Rl, THIGH, 0.118, 0.118, JEANS, tex=6)
        w.prim("bbox", K - Rl @ np.array([0, 0.06, 0]), (0.116, 0.12, 0.116), JEANS, Rl, tex=6)
        A = _block(w, K, Rk, SHIN, 0.115, 0.115, JEANS, tex=6)
        Rs = R0 @ rotx(0.0 - foot)
        w.prim("bbox", A + Rs @ np.array([0, -0.06, -0.03]), (0.12, 0.09, 0.16), SHOES, Rs)
        w.prim("bbox", A + Rs @ np.array([0, -0.07, -0.03]), (0.122, 0.03, 0.162), WHITE, Rs)
        w.prim("bbox", A + Rs @ np.array([0, -0.068, -0.17]), (0.1, 0.045, 0.03), WHITE, Rs)
        for k_ in range(3):
            w.prim("box", A + Rs @ np.array([0, 0.03 - 0.0 * k_, -0.06 - 0.035 * k_]), (0.05, 0.004, 0.006),
                   WHITE, Rs, smooth=False)
    Rt = Rp @ roty(p["twist"]) @ rotz(p["side"]) @ rotx(-p["lean"])
    br = p["breath"]

    def tp(x, y, z):
        return H + Rt @ np.array([x, y, z])

    TW, TH, TD = 0.25, 0.62, 0.13
    # torso: striped jacket block, open front with the olive tee and its little logo
    w.prim("bbox", tp(0, 0, 0), (TW, TH * (1 + 0.006 * br), TD * (1 + 0.02 * br)), JACKET, Rt, tex=5)
    w.prim("bbox", tp(0, 0.01, -TD - 0.002), (0.085, TH - 0.03, 0.006), TEE, Rt)
    w.prim("box", tp(0, 0.42, -TD - 0.01), (0.03, 0.03, 0.002), c("#8e8e8a"), Rt, smooth=False)
    w.prim("box", tp(0, 0.39, -TD - 0.01), (0.045, 0.008, 0.002), c("#8e8e8a"), Rt, smooth=False)
    w.prim("bbox", tp(0, -0.01, 0), (TW + 0.006, 0.06, TD + 0.006), JACKET * 0.78, Rt)  # ribbed hem
    for sx in (-1, 1):
        w.prim("box", tp(0.089 * sx, 0.0, -TD - 0.005), (0.005, TH, 0.004), c("#5c5c5e"), Rt, smooth=False)
        w.prim("bbox", tp(0.17 * sx, 0.08, -TD - 0.004), (0.06, 0.14, 0.008), JACKET * 0.85, Rt, tex=5)
    # dark hood: bunched behind the neck and a collar ring
    w.prim("bbox", tp(0, 0.46, TD + 0.03), (0.19, 0.17, 0.05), HOOD, Rt @ rotx(-0.15))
    w.prim("bbox", tp(0, TH - 0.02, 0.01), (0.15, 0.05, 0.11), HOOD, Rt)
    N = tp(0, TH + 0.02, 0)
    Rh = Rt @ roty(p["head"][0]) @ rotx(-p["head"][1]) @ rotz(p["head_roll"])
    hc = N + Rh @ np.array([0, HEAD_H + 0.01, 0])
    # arms: jacket blocks with elbow cubes, dark cuffs, fingerless black gloves with bare fingertips
    hands = []
    for k, side in enumerate((-1, 1)):
        S = tp((TW + 0.108) * side, TH - 0.035 + 0.005 * br, 0)
        Ru = Rt @ rotz(-p["roll"][k] * side) @ rotx(p["sh"][k])
        Rf = Ru @ rotx(p["elbow"][k])
        ik = (p.get("ik") or {}).get(k)
        if ik and ik[1] > 0.001:
            fk_hand = S + Ru @ np.array([0, -UPPER, 0]) + Rf @ np.array([0, -FORE - 0.08, 0])
            goal = hc + Rh @ (np.array(ik[0]) * np.array([1.3, 1.0, 1.4]))
            goal = fk_hand + (goal - fk_hand) * ease(ik[1])
            Ru, Rf = _two_bone(S, goal, Rt @ np.array([0.7 * side, -1.0, 0.25]), Rt, UPPER, FORE)
        w.prim("bbox", S - Rt @ np.array([0, 0.09, 0]), (0.107, 0.12, 0.107), JACKET, Rt, tex=5)  # shoulder cap
        E = _block(w, S, Ru, UPPER, 0.105, 0.105, JACKET, tex=5)
        w.prim("bbox", E - Rf @ np.array([0, 0.055, 0]), (0.103, 0.11, 0.103), JACKET, Rf, tex=5)
        Wr = _block(w, E, Rf, FORE, 0.103, 0.103, JACKET, tex=5)
        w.prim("bbox", Wr - Rf @ np.array([0, 0.035, 0]), (0.106, 0.035, 0.106), JACKET * 0.75, Rf)
        Rw = Rf @ rotx(p["wrist"][k])
        tip = _block(w, Wr, Rw, 0.085, 0.085, 0.07, GLOVE)
        _block(w, tip, Rw, 0.045, 0.08, 0.065, SKIN)
        hands.append((tip + Rw @ np.array([0, -0.02, 0]), Rw))
    # head: rounded cylinder with the cartoon face
    w.prim("bbox", N - Rt @ np.array([0, 0.03, 0]), (0.07, 0.06, 0.07), SKIN * 0.95, Rt)
    w.prim("rhead", hc, (HEAD_R, HEAD_H, HEAD_R), SKIN, Rh, tex=9, uv=_head_uv)

    def hp(x, y, z):
        return hc + Rh @ np.array([x, y, z])

    if p["blink"] > 0.15:  # eyelids over the painted eyes
        h = 0.034 * min(1.0, p["blink"] * 1.3)
        for sx in (-1, 1):
            a = 0.055 * 2 * math.pi * sx
            Rl_ = Rh @ roty(-a)
            pos = hp(math.sin(a) * (HEAD_R + 0.002), HEAD_H * (1 - 2 * 0.42) - h, -math.cos(a) * (HEAD_R + 0.002))
            w.prim("box", pos, (0.014, h, 0.003), SKIN * 0.9 + c("#2bbf9a") * 0.08, Rl_, smooth=False)
    # glasses: dark top bars, bridge and arms over the painted lenses
    for sx in (-1, 1):
        a = 0.055 * 2 * math.pi * sx
        y = HEAD_H * (1 - 2 * 0.405)
        w.prim("box", hp(math.sin(a) * (HEAD_R + 0.006), y, -math.cos(a) * (HEAD_R + 0.006)),
               (0.024, 0.0035, 0.004), FR, Rh @ roty(-a), smooth=False)
    w.prim("box", hp(0, HEAD_H * (1 - 2 * 0.415), -HEAD_R - 0.007), (0.012, 0.003, 0.003), FR, Rh, smooth=False)
    # shaggy spiky hair (the original look): a cap plus chunky spikes for the fringe, sides, back and top
    HT = c("#1c1a1f")
    Rhair = rotx(p["hair"][0]) @ rotz(p["hair"][1])
    w.prim("rhead", hp(0, 0.1, 0.006), (HEAD_R + 0.012, 0.07, HEAD_R + 0.016), HT, Rh, tex=7, uv=_hair_uv)
    w.prim("sphere_hi", hp(0, 0.13, 0.012), (HEAD_R + 0.008, 0.085, HEAD_R + 0.014), HT, Rh, tex=7, uv=_hair_uv)
    rng = np.random.default_rng(7)

    def spike(x, y, z, sc, rot):
        w.prim("cone8", hp(x, y, z), sc, HT * rng.uniform(0.85, 1.3), Rh @ Rhair @ rot, smooth=False, tex=7,
               uv=_hair_uv)

    for x in np.linspace(-0.13, 0.13, 7):  # fringe falling over the brow
        spike(x, 0.12, -0.15, (0.042, rng.uniform(0.1, 0.13), 0.026),
              rotz(rng.uniform(-0.3, 0.3) - x * 1.6) @ rotx(math.pi + 0.3))
    for sx in (-1, 1):  # sides
        for z in (-0.09, -0.03, 0.03, 0.09):
            spike(0.165 * sx, 0.07, z, (0.042, rng.uniform(0.17, 0.21), 0.04),
                  rotz(-0.18 * sx + rng.uniform(-0.12, 0.12)) @ rotx(math.pi + rng.uniform(-0.12, 0.12)))
    for x in np.linspace(-0.13, 0.13, 6):  # back
        spike(x, 0.06, 0.16, (0.05, rng.uniform(0.2, 0.25), 0.042), rotz(rng.uniform(-0.2, 0.2)) @ rotx(math.pi - 0.25))
    for k in range(16):  # messy top: spikes all over the crown, leaning outward and back
        a_ = 2 * math.pi * k / 16 + rng.uniform(-0.2, 0.2)
        r_ = rng.uniform(0.04, 0.14)
        x_, z_ = r_ * math.sin(a_), -r_ * math.cos(a_) + 0.015
        spike(x_, 0.19 - r_ * 0.35, z_, (0.045, rng.uniform(0.08, 0.13), 0.04),
              rotz(-x_ * 6 + rng.uniform(-0.3, 0.3)) @ rotx(z_ * 6 - 0.3 + rng.uniform(-0.3, 0.3)))
    # props (sized for the bigger blocky hands)
    if p["prop"] == "mug":
        hpos, Rf = hands[1]
        w.prim("cyl12", hpos + Rf @ np.array([0, 0.0, -0.09]), (0.05, 0.12, 0.05), c("#e8e2d6"), R0 @ rotx(-0.1))
        w.prim("cyl12", hpos + Rf @ np.array([0, 0.115, -0.09]), (0.043, 0.004, 0.043), c("#4a2c1c"), R0)
    elif p["prop"] == "binoculars":
        if p.get("bino_up", 1) > 0.5:
            for sx in (-1, 1):
                w.prim("cyl12", hp(0.055 * sx, -0.005, -HEAD_R + 0.01), (0.04, 0.14, 0.04), c("#2a2a2a"), Rh @ rotx(-math.pi / 2))
                w.prim("cyl12", hp(0.055 * sx, -0.005, -HEAD_R - 0.13), (0.044, 0.012, 0.044), c("#101012"), Rh @ rotx(-math.pi / 2))
        else:
            mid = (hands[0][0] + hands[1][0]) / 2
            for sx in (-1, 1):
                w.prim("cyl12", mid + R0 @ np.array([0.05 * sx, 0.0, 0.06]), (0.04, 0.14, 0.04), c("#2a2a2a"),
                       R0 @ rotx(-math.pi / 2 + 0.3))
    pts = dict(head=hc, hip=H, hands=[h[0] for h in hands], eye_dir=Rh @ np.array([0, 0, -1]))
    return w, pts
