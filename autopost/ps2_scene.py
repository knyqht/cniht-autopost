"""Natural low-poly scenes for the PS2 style: terrain, lakes, trees, cute animals."""
from __future__ import annotations

import math

import numpy as np

from .art import noise
from .ps2 import LOW_W, MOODS, World, c, make_textures, ps2_post, render, rotx, roty, rotz

ANIMALS = ["fox", "bunny", "deer", "ducks", "cat"]
SUBJECTS = ANIMALS + ["cabin", "lake", "meadow"]


class Land:
    def __init__(self, rng, mood, lake):
        self.xs = np.linspace(-45, 45, 47)
        self.zs = np.concatenate([np.linspace(-4, 20, 27), np.linspace(21.5, 120, 34)])
        X, Z = np.meshgrid(self.xs, self.zs)
        nz, nx = X.shape
        n1 = noise(rng, nx, nz, 7, 7, octaves=3)
        n2 = noise(rng, nx, nz, 3, 3, octaves=2)
        h = (n1 - 0.5) * 3.0 + (np.abs(X) / 45) ** 2 * 12 * np.clip(Z / 40, 0.15, 1)
        far = np.clip((Z - 50) / 50, 0, 1)
        h += far * (6 + 26 * n2)
        h -= np.clip(1 - (Z / 6) ** 2, 0, 1) * 0  # keep foreground natural
        self.water = None
        if lake:
            cz, r, depth = lake
            bowl = np.exp(-((X / (r * 1.6)) ** 2 + ((Z - cz) / r) ** 2) ** 2)
            h -= bowl * depth
        self.X, self.Z, self.h = X, Z, h
        if lake:
            self.water = self.height(0, lake[0]) + depth * 0.45

    def height(self, x, z):
        xi = np.interp(x, self.xs, np.arange(len(self.xs)))
        zi = np.interp(z, self.zs, np.arange(len(self.zs)))
        x0, z0 = int(min(xi, len(self.xs) - 2)), int(min(zi, len(self.zs) - 2))
        fx, fz = xi - x0, zi - z0
        h = self.h
        return float((h[z0, x0] * (1 - fx) + h[z0, x0 + 1] * fx) * (1 - fz) +
                     (h[z0 + 1, x0] * (1 - fx) + h[z0 + 1, x0 + 1] * fx) * fz)

    def wet(self, x, z, margin=0.2):
        return self.water is not None and self.height(x, z) < self.water + margin

    def add_to(self, world, rng, m, snow):
        X, Z, h = self.X, self.Z, self.h
        nz, nx = X.shape
        V = np.stack([X, h, Z], -1).reshape(-1, 3)
        idx = np.arange(nz * nx).reshape(nz, nx)
        a, b = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel()
        cc, d = idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
        F = np.concatenate([np.stack([a, cc, b], 1), np.stack([b, cc, d], 1)])
        mix = noise(rng, nx, nz, 3, 3, octaves=2).ravel()[:, None]
        col = c(m["grass"]) * (1 - mix) + c(m["grass2"]) * mix
        gy, gx = np.gradient(h)
        steep = np.clip((np.hypot(gx, gy).ravel() - 0.9) / 1.2, 0, 1)[:, None]
        rock = c("#8a8478") if not snow else c("#b8bcc8")
        col = col * (1 - steep) + rock * steep
        high = np.clip((h.ravel() - 22) / 6, 0, 1)[:, None]
        col = col * (1 - high) + c("#f4f6fa") * high
        if self.water is not None:
            sand = np.clip((self.water + 0.6 - h.ravel()) / 0.6, 0, 1)[:, None]
            col = col * (1 - sand) + c("#b8a67a") * sand
        uv = np.stack([V[:, 0], V[:, 2]], 1) * 0.5
        world.add(V, F, col, smooth=True, tex=0, uv=uv)
        if self.water is not None:
            hor, zen = c(m["hor"]), c(m["zen"])
            wc = hor * 0.55 + zen * 0.3 + c(m["cloud"]) * 0.05
            xs = np.linspace(-45, 45, 10)
            zs = np.linspace(0.5, 120, 14)
            WX, WZ = np.meshgrid(xs, zs)
            WV = np.stack([WX, np.full_like(WX, self.water), WZ], -1).reshape(-1, 3)
            wi = np.arange(WX.size).reshape(WX.shape)
            a, b = wi[:-1, :-1].ravel(), wi[:-1, 1:].ravel()
            cc, d = wi[1:, :-1].ravel(), wi[1:, 1:].ravel()
            WF = np.concatenate([np.stack([a, cc, b], 1), np.stack([b, cc, d], 1)])
            world.add(WV, WF, wc, tex=3, uv=np.stack([WV[:, 0] * 0.3, WV[:, 2] * 1.2], 1), emit=True)


# ------------------------------------------------------------------ props
def part(w, name, local, scale, col, base, yaw, s, rot=None, smooth=True, emit=False, tex=-1):
    R = roty(yaw)
    rr = R if rot is None else R @ rot
    w.prim(name, np.asarray(base) + R @ (np.asarray(local, float) * s), np.asarray(scale, float) * s,
           c(col) if isinstance(col, str) else col, rr, smooth, tex, emit)


def tree(w, rng, x, y, z, kind, m, snow):
    s = rng.uniform(1.6, 3.4)
    trunk = "#5a3e2a"
    if kind == "pine":
        part(w, "cyl", (0, 0, 0), (0.1, 0.6, 0.1), trunk, (x, y, z), 0, s, smooth=False, tex=2)
        g = c("#2f5a34") * rng.uniform(0.8, 1.15)
        for k, (yy, r, hh) in enumerate(((0.45, 0.6, 1.0), (0.95, 0.47, 0.85), (1.4, 0.32, 0.75))):
            col = g * (1 - 0.15 * k) if not snow else g * 0.5 + c("#eef2f8") * 0.5
            part(w, "cone8", (0, yy, 0), (r, hh, r), col, (x, y, z), rng.uniform(0, 6), s, smooth=False)
    else:
        part(w, "cyl", (0, 0, 0), (0.09, 0.9, 0.09), trunk, (x, y, z), 0, s, smooth=False, tex=2)
        g = c(m["grass"]) * rng.uniform(0.75, 1.0) * 0.85
        for dx, dy, dz, r in ((0, 1.25, 0, 0.6), (0.3, 1.05, 0.15, 0.42), (-0.28, 1.1, -0.1, 0.45)):
            part(w, "sphere_lo", (dx, dy, dz), (r, r * 0.85, r), g * rng.uniform(0.9, 1.1), (x, y, z), rng.uniform(0, 6), s, smooth=False)


def shadow(w, land, x, z, rx, rz, yaw=0.0, col=(0.07, 0.08, 0.06)):
    n = 10
    R = roty(yaw)
    pts = [np.array([x, land.height(x, z) + 0.02, z])]
    for k in range(n):
        a = 2 * math.pi * k / n
        o = R @ np.array([math.cos(a) * rx, 0, math.sin(a) * rz])
        pts.append(np.array([x + o[0], land.height(x + o[0], z + o[2]) + 0.03, z + o[2]]))
    F = [(0, 1 + (k + 1) % n, 1 + k) for k in range(n)]
    w.add(np.array(pts), F, np.array(col), emit=True)


def fox(w, base, yaw, s, colors=("#e0702a", "#f5e8d6", "#3a2418")):
    o, cr, dk = colors
    part(w, "box", (-0.07, 0, -0.12), (0.035, 0.24, 0.035), dk, base, yaw, s, smooth=False)
    part(w, "box", (0.07, 0, -0.12), (0.035, 0.24, 0.035), dk, base, yaw, s, smooth=False)
    part(w, "sphere", (0, 0.32, 0.03), (0.2, 0.27, 0.24), o, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.38, -0.13), (0.12, 0.19, 0.1), cr, base, yaw, s)
    part(w, "sphere", (0.22, 0.13, 0.06), (0.1, 0.09, 0.28), o, base, yaw, s, rot=roty(0.6), tex=4)
    part(w, "sphere", (0.09, 0.12, -0.15), (0.08, 0.07, 0.09), cr, base, yaw, s)
    part(w, "sphere", (0, 0.72, -0.05), (0.19, 0.16, 0.17), o, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.66, -0.12), (0.15, 0.08, 0.1), cr, base, yaw, s)
    part(w, "cone", (0, 0.68, -0.17), (0.07, 0.17, 0.065), cr, base, yaw, s, rot=rotx(-math.pi / 2), smooth=False)
    part(w, "sphere_lo", (0, 0.68, -0.34), (0.03, 0.025, 0.025), "#111111", base, yaw, s)
    for sx in (-1, 1):
        part(w, "cone", (0.1 * sx, 0.83, -0.04), (0.07, 0.18, 0.05), o, base, yaw, s, rot=rotz(-0.28 * sx), smooth=False)
        part(w, "cone", (0.105 * sx, 0.85, -0.075), (0.04, 0.12, 0.02), dk, base, yaw, s, rot=rotz(-0.28 * sx), smooth=False)
        part(w, "sphere_lo", (0.075 * sx, 0.755, -0.195), (0.028, 0.03, 0.02), "#0c0c0c", base, yaw, s)


def cat(w, base, yaw, s, col="#8c8c94", belly="#e8e4dc"):
    part(w, "sphere", (0, 0.28, 0.03), (0.19, 0.26, 0.22), col, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.33, -0.13), (0.11, 0.16, 0.08), belly, base, yaw, s)
    part(w, "sphere", (0, 0.64, -0.04), (0.18, 0.16, 0.16), col, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.6, -0.14), (0.09, 0.06, 0.06), belly, base, yaw, s)
    part(w, "sphere_lo", (0, 0.62, -0.2), (0.022, 0.016, 0.016), "#e48a9a", base, yaw, s)
    part(w, "sphere", (0.18, 0.06, -0.06), (0.05, 0.05, 0.26), col, base, yaw, s, rot=roty(-0.5), tex=4)
    for sx in (-1, 1):
        part(w, "cone", (0.11 * sx, 0.76, -0.03), (0.065, 0.12, 0.05), col, base, yaw, s, rot=rotz(-0.3 * sx), smooth=False)
        part(w, "sphere_lo", (0.07 * sx, 0.67, -0.17), (0.03, 0.034, 0.02), "#2a3a18", base, yaw, s)
        part(w, "sphere", (0.07 * sx, 0.03, -0.12), (0.05, 0.04, 0.07), belly, base, yaw, s)


def bunny(w, base, yaw, s, col="#f0eee8", inner="#f2b4bc"):
    part(w, "sphere", (0, 0.2, 0.04), (0.2, 0.2, 0.23), col, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.47, -0.08), (0.15, 0.14, 0.14), col, base, yaw, s, tex=4)
    part(w, "sphere", (0, 0.43, -0.17), (0.08, 0.05, 0.05), "#ffffff", base, yaw, s)
    part(w, "sphere_lo", (0, 0.45, -0.215), (0.02, 0.016, 0.016), "#e07e8e", base, yaw, s)
    part(w, "sphere", (0, 0.17, 0.28), (0.07, 0.07, 0.07), "#ffffff", base, yaw, s)
    for sx in (-1, 1):
        part(w, "sphere", (0.06 * sx, 0.7, -0.05), (0.045, 0.19, 0.03), col, base, yaw, s, rot=rotz(-0.15 * sx))
        part(w, "sphere", (0.062 * sx, 0.69, -0.075), (0.025, 0.14, 0.01), inner, base, yaw, s, rot=rotz(-0.15 * sx))
        part(w, "sphere_lo", (0.075 * sx, 0.5, -0.19), (0.026, 0.03, 0.02), "#0c0c0c", base, yaw, s)
        part(w, "sphere", (0.09 * sx, 0.03, -0.1), (0.06, 0.04, 0.11), col, base, yaw, s)


def deer(w, base, yaw, s, col="#a8693a", light="#ecdcc4"):
    for lx in (-0.3, 0.3):
        for lz in (-0.1, 0.1):
            part(w, "box", (lx, 0, lz), (0.035, 0.85, 0.035), col, base, yaw, s, smooth=False)
    part(w, "sphere", (0, 0.98, 0), (0.48, 0.26, 0.22), col, base, yaw, s, tex=4)
    part(w, "sphere", (0.02, 0.9, 0), (0.38, 0.14, 0.18), light, base, yaw, s)
    part(w, "sphere", (0.42, 1.25, 0), (0.11, 0.3, 0.1), col, base, yaw, s, rot=rotz(-0.5), tex=4)
    part(w, "sphere", (0.58, 1.55, 0), (0.16, 0.11, 0.1), col, base, yaw, s, tex=4)
    part(w, "cone", (0.68, 1.52, 0), (0.06, 0.13, 0.06), col, base, yaw, s, rot=rotz(-math.pi / 2), smooth=False)
    part(w, "sphere_lo", (0.81, 1.52, 0), (0.03, 0.03, 0.03), "#111111", base, yaw, s)
    part(w, "sphere", (-0.48, 1.05, 0), (0.06, 0.07, 0.06), "#ffffff", base, yaw, s)
    for sz in (-1, 1):
        part(w, "sphere", (0.5, 1.7, 0.09 * sz), (0.03, 0.1, 0.06), col, base, yaw, s, rot=rotx(0.4 * sz))
        part(w, "sphere_lo", (0.63, 1.58, 0.085 * sz), (0.024, 0.026, 0.02), "#0c0c0c", base, yaw, s)
    rng = np.random.default_rng(int(abs(base[0] * 1000)) + 3)
    for _ in range(7):
        part(w, "sphere_lo", (rng.uniform(-0.3, 0.3), 1.2, rng.uniform(-0.12, 0.12)), (0.035, 0.03, 0.035), "#f4ece0", base, yaw, s)


def duck(w, base, yaw, s, body="#f4f2ec", head="#f4f2ec", beak="#f0a030"):
    part(w, "sphere", (0, 0.1, 0), (0.22, 0.12, 0.14), body, base, yaw, s)
    part(w, "cone", (-0.2, 0.14, 0), (0.07, 0.12, 0.06), body, base, yaw, s, rot=rotz(2.2), smooth=False)
    part(w, "sphere", (0.17, 0.3, 0), (0.1, 0.1, 0.09), head, base, yaw, s)
    part(w, "sphere", (0.29, 0.28, 0), (0.08, 0.025, 0.05), beak, base, yaw, s)
    for sz in (-1, 1):
        part(w, "sphere_lo", (0.23, 0.33, 0.07 * sz), (0.02, 0.022, 0.015), "#0c0c0c", base, yaw, s)


def cabin(w, land, x, z, lit, rng):
    y = land.height(x, z) - 0.2
    yaw = rng.uniform(-0.6, 0.6)
    wood, roof = "#7a5232", "#4a3a36"
    part(w, "box", (0, 0, 0), (2.2, 2.2, 1.7), wood, (x, y, z), yaw, 1, smooth=False, tex=2)
    R = roty(yaw)
    pts = np.array([(-2.5, 2.2, -2.0), (2.5, 2.2, -2.0), (-2.5, 2.2, 2.0), (2.5, 2.2, 2.0), (-2.5, 3.8, 0), (2.5, 3.8, 0)])
    V = pts @ R.T + np.array([x, y, z])
    w.add(V, [(0, 4, 1), (1, 4, 5), (2, 3, 4), (3, 5, 4), (0, 2, 4), (1, 5, 3)], c(roof), smooth=False)
    win = c("#ffd27a") if lit else c("#3a4a5a")
    for wx in (-1.1, 1.1):
        part(w, "box", (wx, 0.9, -1.72), (0.38, 0.65, 0.03), win, (x, y, z), yaw, 1, smooth=False, emit=lit)
    part(w, "box", (0, 0, -1.72), (0.4, 1.4, 0.03), "#3a2618", (x, y, z), yaw, 1, smooth=False)
    part(w, "box", (1.4, 2.8, 0.5), (0.25, 1.4, 0.25), "#6a5a52", (x, y, z), yaw, 1, smooth=False)


# ------------------------------------------------------------------ scene
def build(seed, height_px, mood=None, subject=None):
    rng = np.random.default_rng(seed)
    mood = mood or str(rng.choice(list(MOODS)))
    subject = subject or str(rng.choice(SUBJECTS))
    m = MOODS[mood]
    snow = bool(m.get("snow"))
    if subject == "ducks":
        lake = (12, 18, 9)
    elif subject == "lake" or rng.random() < 0.35:
        lake = (34, 12, 7)
    else:
        lake = None
    land = Land(rng, mood, lake)
    w = World()
    land.add_to(w, rng, m, snow)
    kind = m["trees"]
    sh = tuple(c(m["grass"]) * c(m["amb"]) * 0.9)

    def shade(*args, **kw):
        shadow(*args, col=sh, **kw)

    # subject placement & camera
    h0 = land.height(0, 0)
    focus = None
    if subject in ANIMALS:
        D = rng.uniform(3.0, 3.8)
        ax = rng.uniform(-0.5, 0.5)
        if subject == "ducks":
            D = 4.2
            ay = land.water - 0.02
        else:
            ay = land.height(ax, D)
        eye = np.array([rng.uniform(-0.6, 0.6), max(h0, ay) + rng.uniform(0.7, 1.0), 0])
        focus = np.array([ax, ay, D])
        target = np.array([ax, ay + 0.9, D + 6])
        yaw = rng.uniform(-0.5, 0.5)
        if subject == "fox":
            fox(w, focus, yaw, 1.35)
            shade(w, land, ax, D, 0.4, 0.45, yaw)
        elif subject == "cat":
            cat(w, focus, yaw, 1.35, col=str(rng.choice(["#8c8c94", "#d98a3a", "#3a3434"])))
            shade(w, land, ax, D, 0.38, 0.42, yaw)
        elif subject == "bunny":
            col = str(rng.choice(["#f0eee8", "#a8825e", "#9a9690"]))
            bunny(w, focus, yaw, 1.5, col)
            shade(w, land, ax, D, 0.36, 0.42, yaw)
            if rng.random() < 0.6:
                bx = ax + rng.choice([-1, 1]) * rng.uniform(0.9, 1.4)
                bunny(w, (bx, land.height(bx, D + 0.8), D + 0.8), rng.uniform(-1, 1), 1.0, col)
        elif subject == "deer":
            D = rng.uniform(5.5, 6.5)
            focus = np.array([ax, land.height(ax, D), D])
            deer(w, focus, math.pi * rng.choice([0, 1]) + rng.uniform(-0.4, 0.4), 1.25)
            shade(w, land, ax, D, 0.8, 0.4)
            target = np.array([ax, focus[1] + 1.4, D + 6])
            eye[1] = max(h0, focus[1]) + 1.1
        elif subject == "ducks":
            duck(w, focus, rng.uniform(-0.4, 0.4) + math.pi * rng.choice([0, 1]), 1.4)
            for k in range(int(rng.integers(2, 5))):
                p = focus + np.array([rng.uniform(-1.6, 1.6), 0, rng.uniform(0.6, 2.2)])
                duck(w, p, rng.uniform(0, 6.3), 0.55, body="#f2d458", head="#f2d458")
            eye[1] = max(land.water + 0.75, h0 + 0.5)
            target = np.array([ax, land.water + 0.5, D + 12])
    elif subject == "cabin":
        cx, cz = rng.uniform(-5, 5), rng.uniform(15, 20)
        cabin(w, land, cx, cz, mood in ("night", "sunset", "foggy", "snow"), rng)
        eye = np.array([0, h0 + 1.7, 0])
        target = np.array([cx * 0.6, land.height(cx, cz) + 1.5, cz])
        focus = np.array([cx, 0, cz])
    else:
        eye = np.array([0, h0 + 1.8, 0])
        target = np.array([0, eye[1] - 0.8, 30])

    # trees and rocks
    for _ in range(150):
        x, z = rng.uniform(-42, 42), rng.uniform(6, 95)
        if abs(x) < 4 and z < 16:
            continue
        if focus is not None and np.hypot(x - focus[0], z - focus[2]) < 3:
            continue
        if land.wet(x, z, 0.5):
            continue
        k = kind if kind != "mixed" else ("pine" if rng.random() < 0.5 else "round")
        tree(w, rng, x, land.height(x, z) - 0.1, z, k, m, snow)
    for _ in range(14):
        x, z = rng.uniform(-14, 14), rng.uniform(2.5, 30)
        if focus is not None and np.hypot(x - focus[0], z - focus[2]) < 1.5:
            continue
        r = rng.uniform(0.15, 0.6)
        part(w, "sphere_lo", (0, 0, 0), (r * 1.3, r * 0.8, r), "#8a867c" if not snow else "#c8ccd6",
             (x, land.height(x, z), z), rng.uniform(0, 6), 1, rot=rotx(rng.uniform(-0.3, 0.3)), smooth=False, tex=1)

    # grass tufts, flowers, fireflies
    if not snow:
        g2 = c(m["grass2"])
        for _ in range(650):
            z = rng.uniform(0.8, 16)
            x = rng.uniform(-1, 1) * (1.5 + z * 0.7)
            if land.wet(x, z, 0.1):
                continue
            y = land.height(x, z)
            for _b in range(3):
                hgt = rng.uniform(0.1, 0.28)
                lean = rng.uniform(-0.08, 0.08, 2)
                bx = x + rng.uniform(-0.06, 0.06)
                V = [(bx - 0.025, y, z), (bx + 0.025, y, z), (bx + lean[0], y + hgt, z + lean[1])]
                w.add(V, [(0, 1, 2)], g2 * rng.uniform(0.7, 1.15), smooth=False)
        if m.get("flowers") or mood == "golden":
            for _ in range(220):
                z = rng.uniform(1, 18)
                x = rng.uniform(-1, 1) * (1.5 + z * 0.8)
                if land.wet(x, z, 0.1):
                    continue
                col = c(str(rng.choice(["#ffffff", "#ffd84a", "#ff9ec4", "#c8a6ff", "#ff6a5a"])))
                part(w, "sphere_lo", (0, 0.1, 0), (0.035, 0.028, 0.035), col, (x, land.height(x, z), z), 0, 1, smooth=False)
    if mood == "night":
        for _ in range(45):
            z = rng.uniform(2, 20)
            x = rng.uniform(-1, 1) * (2 + z * 0.7)
            part(w, "sphere_lo", (0, 0, 0), (0.035, 0.035, 0.035), "#e8ff8a",
                 (x, land.height(x, z) + rng.uniform(0.3, 2.0), z), 0, 1, emit=True)

    textures = make_textures(rng)
    fov = 52 if subject in ANIMALS else 58
    return Scene3D(w, eye, target, fov, mood, subject, textures, rng, height_px)


class Scene3D:
    """A built world plus a slow camera drift, rendered at any time t (seconds)."""

    def __init__(self, world, eye, target, fov, mood, subject, textures, rng, height_px):
        self.world, self.eye, self.target, self.fov = world, np.asarray(eye, float), np.asarray(target, float), fov
        self.mood, self.subject, self.textures, self.rng = mood, subject, textures, rng
        self.W, self.H = LOW_W, int(LOW_W * height_px / 1080)
        fwd = self.target - self.eye
        fwd[1] = 0
        fwd /= np.linalg.norm(fwd) + 1e-9
        side = np.array([fwd[2], 0, -fwd[0]])
        drift = 0.045 if subject in ANIMALS else 0.12
        self.vel = fwd * drift + side * drift * rng.choice([-0.6, 0.6])

    def render(self, t=0.0):
        eye = self.eye + self.vel * t
        return render(self.world, (eye, self.target + self.vel * t * 0.3, self.fov), self.W, self.H,
                      self.mood, self.textures, self.rng, t)


def build_scene(seed, height_px, mood=None, subject=None):
    return build(seed, height_px, mood, subject)


def render_frame(seed, height_px, mood=None, subject=None):
    sc = build(seed, height_px, mood, subject)
    return ps2_post(sc.render(0), 3, seed), sc.mood, sc.subject
