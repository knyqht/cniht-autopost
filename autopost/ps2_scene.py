"""Natural low-poly scenes for the PS2 style: terrain, lakes, trees, cute animals."""
from __future__ import annotations

import math

import numpy as np

from .art import noise
from .ps2 import LOW_W, MOODS, World, c, make_textures, ps2_post, render, rotx, roty, rotz, weather
from .ps2_guy import ease, WALK_SPEED, build_guy, pose

OUTDOOR_MOODS = ["golden", "spring", "sunset", "foggy", "night", "snow", "autumn", "rain"]
ACTIVITIES = ["walk", "bench", "bench_drink", "pet_cat", "pet_fox", "feed_ducks", "birdwatch", "drink",
              "sit_grass", "computer", "window_drink"]
INDOOR = {"computer", "window_drink"}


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
            # fresnel-ish: close water shows its own deep colour, far water mirrors the horizon
            deep = c("#1d3a48") * 0.6 + zen * 0.25 + hor * 0.15
            f = np.clip((WV[:, 2] - 3) / 35, 0, 1)[:, None] ** 0.7
            wcol = deep * (1 - f) + wc * f
            world.add(WV, WF, wcol, tex=3, uv=np.stack([WV[:, 0] * 0.3, WV[:, 2] * 1.2], 1), emit=True)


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
        if kind == "autumn":
            g = c(str(rng.choice(["#d8742a", "#c8502a", "#e0a032", "#a8401e", "#8a8a30"]))) * rng.uniform(0.85, 1.05)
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




def bench(w, base, yaw):
    wood, iron = c("#7a5232"), c("#2a2a2e")
    R = roty(yaw)
    for dz in (-0.12, 0.0, 0.12):
        w.prim("box", base + R @ np.array([0, 0.42, dz]), (0.8, 0.04, 0.055), wood, R, smooth=False, tex=2)
    for dy in (0.62, 0.78):
        w.prim("box", base + R @ np.array([0, dy, 0.2]), (0.8, 0.06, 0.025), wood, R, smooth=False, tex=2)
    for sx in (-0.7, 0.7):
        w.prim("box", base + R @ np.array([sx, 0, 0]), (0.03, 0.42, 0.18), iron, R, smooth=False)
        w.prim("box", base + R @ np.array([sx, 0.42, 0.2]), (0.03, 0.45, 0.025), iron, R, smooth=False)


def birds(t, center, n, seed):
    """A small flock flapping across the sky (dynamic geometry)."""
    w = World()
    rng = np.random.default_rng(seed)
    for k in range(n):
        off = np.array([rng.uniform(-4, 4), rng.uniform(-1.5, 1.5), rng.uniform(-3, 3)])
        p = center + off + np.array([1.6 * t - 8, 0.3 * math.sin(t * 0.7 + k), 0])
        flap = 0.25 * math.sin(t * 9 + k * 1.7)
        s = 0.22
        V = [p, p + np.array([-s, s * flap * 2 + 0.05, 0.08]), p + np.array([s, s * flap * 2 + 0.05, 0.08]),
             p + np.array([0, 0, 0.12])]
        w.add(V, [(0, 1, 3), (0, 3, 2)], c("#1e1e24"), smooth=False, emit=True)
    return w


def room(w, rng, night, activity):
    """A small bedroom: desk with a CRT computer on the back wall, window on the right wall."""
    wall = c("#9a96a8") if night else c("#c9c0b0")
    floor = c("#6e4c34")
    X0, X1, Z0, Z1, Hc = -2.4, 2.4, -2.2, 2.6, 2.7

    def quad(a, b, cc, d, col, tex=-1, emit=False, uvs=None):
        w.add(np.array([a, b, cc, d], float), [(0, 1, 2), (0, 2, 3)], col, smooth=False, tex=tex, uv=uvs, emit=emit)

    quad((X0, 0, Z0), (X1, 0, Z0), (X1, 0, Z1), (X0, 0, Z1), floor, tex=2,
         uvs=np.array([(0, 0), (8, 0), (8, 8), (0, 8)]) * 1.0)
    quad((X0, Hc, Z0), (X0, Hc, Z1), (X1, Hc, Z1), (X1, Hc, Z0), wall * 0.85)
    for a, b, cc, d in (((X0, 0, Z1), (X1, 0, Z1), (X1, Hc, Z1), (X0, Hc, Z1)),
                        ((X0, 0, Z0), (X0, 0, Z1), (X0, Hc, Z1), (X0, Hc, Z0)),
                        ((X1, 0, Z0), (X1, Hc, Z0), (X1, Hc, Z1), (X1, 0, Z1)),
                        ((X0, 0, Z0), (X0, Hc, Z0), (X1, Hc, Z0), (X1, 0, Z0))):
        quad(a, b, cc, d, wall, tex=6, uvs=np.array([(0, 0), (6, 0), (6, 4), (0, 4)]) * 1.0)
    # window on the right wall
    zen, hor = (c("#0b1436"), c("#24356a")) if night else (c("#7fb2ea"), c("#e2eef6"))
    wx = X1 - 0.01
    w.add(np.array([(wx, 0.95, 0.1), (wx, 0.95, 1.4), (wx, 2.15, 1.4), (wx, 2.15, 0.1)]), [(0, 1, 2), (0, 2, 3)],
          np.array([hor, hor, zen, zen]), smooth=False, emit=True)
    if night:
        w.prim("sphere_lo", (wx - 0.01, 1.85, 0.45), (0.01, 0.07, 0.07), c("#f2ecd4"), emit=True)
    frame = c("#e8e4dc") * (0.5 if night else 1)
    for z in (0.1, 0.75, 1.4):
        w.prim("box", (wx - 0.02, 0.95, z), (0.02, 0.6, 0.03), frame, smooth=False)
    for y in (0.95, 1.55, 2.15):
        w.prim("box", (wx - 0.02, y - 0.02, 0.75), (0.02, 0.04, 0.68), frame, smooth=False)
    # desk, CRT, keyboard, lamp, chair
    desk = c("#5a4030")
    w.prim("box", (-0.7, 0.72, 2.25), (0.9, 0.04, 0.32), desk, smooth=False, tex=2)
    for sx in (-1.55, 0.15):
        w.prim("box", (sx, 0, 2.25), (0.04, 0.72, 0.3), desk, smooth=False)
    beige = c("#cfc6b0")
    w.prim("box", (-0.7, 0.76, 2.32), (0.26, 0.42, 0.22), beige, smooth=False)
    w.prim("box", (-0.7, 0.82, 2.06), (0.2, 0.3, 0.06), beige, smooth=False)
    scr = c("#8fd0ff") if night else c("#a8d8f0")
    w.add(np.array([(-0.88, 0.86, 1.995), (-0.52, 0.86, 1.995), (-0.52, 1.1, 1.995), (-0.88, 1.1, 1.995)]),
          [(0, 1, 2), (0, 2, 3)], scr, smooth=False, emit=True)
    w.prim("box", (-0.7, 0.76, 1.82), (0.22, 0.015, 0.07), c("#bdb4a0"), smooth=False)
    w.prim("box", (-0.3, 0.76, 1.86), (0.03, 0.015, 0.045), c("#bdb4a0"), smooth=False)
    w.prim("cyl", (0.0, 0.76, 2.35), (0.06, 0.3, 0.06), c("#2a2a2a"), smooth=False)
    w.prim("cone", (0.0, 1.0, 2.35), (0.14, 0.14, 0.14), c("#ffcf7a") if night else c("#d8c8a0"), emit=night, smooth=False)
    w.prim("box", (-0.7, 0.42, 1.25), (0.24, 0.05, 0.24), c("#2a2a30"), smooth=False)
    w.prim("box", (-0.7, 0.45, 1.02), (0.24, 0.55, 0.04), c("#2a2a30"), smooth=False)
    w.prim("cyl", (-0.7, 0, 1.25), (0.04, 0.42, 0.04), c("#3a3a3a"), smooth=False)
    # bed, shelf with books, posters, plant
    w.prim("box", (-1.7, 0, -0.3), (0.65, 0.4, 1.0), c("#3a3a44"), smooth=False)
    w.prim("box", (-1.7, 0.4, -0.3), (0.62, 0.08, 0.95), c(str(rng.choice(["#3f5f8a", "#7a3a3a", "#3a6a5a"]))), smooth=False, tex=4)
    w.prim("box", (-1.7, 0.48, -1.05), (0.4, 0.1, 0.18), c("#e8e4dc"), smooth=False)
    w.prim("box", (-2.25, 1.5, 0.9), (0.15, 0.03, 0.6), desk, smooth=False)
    for k in range(9):
        w.prim("box", (-2.25, 1.53, 0.4 + k * 0.11), (0.1, rng.uniform(0.12, 0.2), 0.045),
               c(str(rng.choice(["#a83a32", "#3a5a8a", "#d8b040", "#3a7a4a", "#e8e0cc", "#6a3a7a"]))), smooth=False)
    for px, pz, pw in ((-2.39, -0.5, 0.35), (-1.6, 2.59, 0.3)):
        col = c(str(rng.choice(["#d84a3a", "#3a8ad8", "#e8c040", "#7a4ad8", "#3ac08a"])))
        if pz > 2:
            quad((px - pw, 1.4, pz), (px + pw, 1.4, pz), (px + pw, 2.2, pz), (px - pw, 2.2, pz), col)
        else:
            quad((px, 1.4, pz - pw), (px, 2.2, pz - pw), (px, 2.2, pz + pw), (px, 1.4, pz + pw), col)
    w.prim("cyl", (1.9, 0, 2.2), (0.15, 0.3, 0.15), c("#a8603a"), smooth=False)
    w.prim("sphere_lo", (1.9, 0.5, 2.2), (0.28, 0.3, 0.28), c("#3a7a3a"), smooth=False)
    w.lights = [((-0.7, 1.0, 1.9), (0.35, 0.55, 0.8) if night else (0.12, 0.16, 0.2), 3.0)]
    if night:
        w.lights.append(((0.0, 1.0, 2.2), (0.75, 0.55, 0.3), 2.6))


class Scene3D:
    """Static world + the character (and birds) rebuilt per frame, with a slowly moving camera."""

    def __init__(self, **kw):
        self.__dict__.update(kw)
        self.W, self.H = LOW_W, int(LOW_W * self.height_px / 1080)

    def guy_state(self, t):
        base = np.asarray(self.base, float)
        if self.activity == "walk":
            base = base + self.vel * t
            base[1] = self.land.height(base[0], base[2])
        return base

    def render(self, t=0.0):
        base = self.guy_state(t)
        dyn, _ = build_guy(base, self.yaw, pose(self.pose_name, t, self.seed))
        if self.activity == "walk":
            shadow(dyn, self.land, base[0], base[2], 0.32, 0.28, self.yaw, self.shadow_col)
        if self.bird_center is not None:
            b = birds(t, self.bird_center, self.n_birds, self.seed)
            for k in ("P", "N", "C", "UV", "T", "E"):
                getattr(dyn, k).extend(getattr(b, k))
        f = np.array([-math.sin(self.yaw), 0, -math.cos(self.yaw)])
        # opening hook: start in close on him and ease back into the wide shot (reels only)
        k = 1 - ease(min(1.0, t / self.intro)) if getattr(self, "intro", 0) else 0.0
        if self.indoor:
            eye, target = np.asarray(self.cam_eye, float), np.asarray(self.cam_target, float)
            eye = eye + np.array([0.02, 0.01, 0.02]) * t
            eye = eye + (target - eye) * 0.25 * k
        else:
            ang = self.cam_angle + 0.012 * t + 0.35 * k
            dirv = roty(ang) @ f
            tall = self.height_px > 1500  # reels are 9:16: step back a little more
            dist = self.cam_dist * (1.75 if tall else 1.25) * (1 - 0.5 * k)
            eye = base + dirv * dist + np.array([0, self.cam_h + 0.25, 0])
            eye[1] = max(eye[1], self.land.height(eye[0], eye[2]) + 0.6)
            # aim above him so he sits in the lower half, under the quote, with sky behind
            target = base + np.array([0, self.look_h + (0.55 if tall else 0.75), 0]) + self.look_off
        img = render(self.world, (eye, target, self.fov), self.W, self.H, self.mood, self.textures, self.rng, t, dyn=dyn)
        self.focus = float(np.linalg.norm(base + np.array([0, 1.2, 0]) - eye))
        return weather(img, self.weather, t, self.seed)

    def frame(self, t=0.0, seed=0):
        """Finished full-resolution frame (uint8) with depth of field focused on him."""
        img = self.render(t)
        return ps2_post(img, None, seed, self.world._z, self.focus, GRADES.get(self.mood))


GRADES = {"golden": (1.06, 1.0, 0.9), "sunset": (1.08, 0.97, 0.9), "autumn": (1.06, 0.99, 0.9),
          "night": (0.95, 0.98, 1.08), "room_night": (1.0, 0.97, 1.02), "snow": (0.98, 1.0, 1.04),
          "rain": (0.96, 0.99, 1.03), "foggy": (0.98, 1.0, 1.02)}

CAM = {  # distance, angle from his front, eye height, look height, fov
    "walk": (3.4, 0.35, 1.45, 1.15, 46), "bench": (2.9, 0.45, 1.25, 0.95, 46),
    "bench_drink": (2.5, 0.4, 1.4, 1.15, 44), "pet_cat": (2.5, 0.95, 1.15, 0.5, 46),
    "pet_fox": (2.6, 0.95, 1.15, 0.5, 46), "feed_ducks": (2.6, math.pi - 0.7, 1.35, 0.3, 52),
    "birdwatch": (2.7, 0.55, 1.35, 1.55, 50), "drink": (2.2, 0.45, 1.62, 1.5, 42),
    "sit_grass": (2.8, math.pi - 0.35, 1.2, 0.7, 52),
}


def build(seed, height_px, mood=None, activity=None):
    rng = np.random.default_rng(seed)
    activity = activity or str(rng.choice(ACTIVITIES))
    mood = mood or str(rng.choice(OUTDOOR_MOODS))
    indoor = activity in INDOOR
    if indoor:
        mood = "room_night" if mood in ("night", "sunset", "rain", "foggy") else "room_day"
    m = MOODS[mood]
    w = World()
    textures = make_textures(rng)
    common = dict(seed=seed, height_px=height_px, activity=activity, indoor=indoor, textures=textures, rng=rng,
                  bird_center=None, n_birds=0, look_off=np.zeros(3), weather=None)
    if indoor:
        night = mood == "room_night"
        room(w, rng, night, activity)
        if activity == "computer":
            base, yaw, pname = (-0.7, 0, 1.3), math.pi, "computer"
            eye, target = (1.1, 1.75, -0.2), (-0.75, 1.45, 1.75)
        else:
            base, yaw, pname = (1.75, 0, 0.75), -math.pi / 2, "window_drink"
            eye, target = (-0.2, 1.75, -1.4), (1.7, 1.75, 0.75)
        return Scene3D(world=w, mood=mood, base=base, yaw=yaw, pose_name=pname, cam_eye=eye, cam_target=target,
                       fov=55, land=None, **common)

    snow = bool(m.get("snow"))
    lake = (16, 10, 9) if activity == "feed_ducks" else ((34, 12, 7) if rng.random() < 0.35 else None)
    land = Land(rng, mood, lake)
    land.add_to(w, rng, m, snow)
    sh = tuple(c(m["grass"]) * c(m["amb"]) * 0.9)

    # where he stands and which way he faces
    gx, gz = rng.uniform(-0.6, 0.6), 4.5
    yaw = rng.uniform(-0.5, 0.5)
    if activity == "feed_ducks":
        gz = 2.0
        while gz < 20 and not land.wet(gx, gz + 1.2, 0.0):
            gz += 0.25
        yaw = math.pi + rng.uniform(-0.3, 0.3)  # faces the water (+z)
    elif activity == "sit_grass":
        yaw = math.pi + rng.uniform(-0.3, 0.3)  # looking out at the view, back to the camera
    base = np.array([gx, land.height(gx, gz), gz])
    f = np.array([-math.sin(yaw), 0, -math.cos(yaw)])
    vel = np.zeros(3)
    pname = activity
    if activity == "walk":
        vel = f * WALK_SPEED
        base = base - vel * 6
        base[1] = land.height(base[0], base[2])
    elif activity in ("bench", "bench_drink"):
        bench(w, base, yaw)
    elif activity in ("pet_cat", "pet_fox"):
        pname = "pet"
        a = base + f * 0.55
        a[1] = land.height(a[0], a[2])
        if activity == "pet_cat":
            cat(w, a, yaw + math.pi, 0.75, col=str(rng.choice(["#8c8c94", "#d98a3a", "#3a3434", "#e8e4dc"])))
        else:
            fox(w, a, yaw + math.pi, 0.72)
        shadow(w, land, a[0], a[2], 0.3, 0.35, yaw, sh)
    elif activity == "feed_ducks":
        pname = "feed"
        for k in range(int(rng.integers(3, 6))):
            p = base + f * rng.uniform(1.4, 3.2) + roty(yaw) @ np.array([rng.uniform(-1.2, 1.2), 0, 0])
            p[1] = land.water - 0.02
            big = k == 0
            duck(w, p, rng.uniform(0, 6.3), 1.1 if big else 0.5,
                 body="#f4f2ec" if big else "#f2d458", head="#f4f2ec" if big else "#f2d458")
    if activity != "walk":  # a walking figure gets a shadow that moves with him (added per frame)
        shadow(w, land, base[0], base[2], 0.35, 0.3, yaw, sh)

    focus = base
    for _ in range(150):
        x, z = rng.uniform(-42, 42), rng.uniform(6, 95)
        if abs(x) < 4.5 and z < 16:
            continue
        if land.wet(x, z, 0.5):
            continue
        k = m["trees"] if m["trees"] != "mixed" else ("pine" if rng.random() < 0.5 else "round")
        tree(w, rng, x, land.height(x, z) - 0.1, z, k, m, snow)
    for _ in range(12):
        x, z = rng.uniform(-14, 14), rng.uniform(2.5, 30)
        if np.hypot(x - focus[0], z - focus[2]) < 2.5:
            continue
        r = rng.uniform(0.15, 0.6)
        part(w, "sphere_lo", (0, 0, 0), (r * 1.3, r * 0.8, r), "#8a867c" if not snow else "#c8ccd6",
             (x, land.height(x, z), z), rng.uniform(0, 6), 1, rot=rotx(rng.uniform(-0.3, 0.3)), smooth=False, tex=1)
    # a background animal for context
    if activity not in ("pet_cat", "pet_fox", "feed_ducks") and rng.random() < 0.5:
        x, z = rng.uniform(-5, 5), rng.uniform(9, 14)
        if not land.wet(x, z, 0.3):
            kind = str(rng.choice(["bunny", "deer", "fox"]))
            p = np.array([x, land.height(x, z), z])
            {"bunny": lambda: bunny(w, p, rng.uniform(0, 6), 1.2, str(rng.choice(["#a8825e", "#f0eee8"]))),
             "deer": lambda: deer(w, p, rng.uniform(0, 6), 1.1),
             "fox": lambda: fox(w, p, rng.uniform(0, 6), 1.0)}[kind]()
    if not snow:
        g2 = c(m["grass2"])
        for _ in range(600):
            z = rng.uniform(0.5, 16)
            x = rng.uniform(-1, 1) * (2.0 + z * 0.7)
            if land.wet(x, z, 0.1) or np.hypot(x - focus[0], z - focus[2]) < 0.5:
                continue
            y = land.height(x, z)
            for _b in range(3):
                hgt = rng.uniform(0.08, 0.24)
                lean = rng.uniform(-0.08, 0.08, 2)
                bx = x + rng.uniform(-0.06, 0.06)
                w.add([(bx - 0.022, y, z), (bx + 0.022, y, z), (bx + lean[0], y + hgt, z + lean[1])], [(0, 1, 2)],
                      g2 * rng.uniform(0.7, 1.15), smooth=False)
        if m.get("flowers") or mood == "golden":
            for _ in range(200):
                z = rng.uniform(1, 18)
                x = rng.uniform(-1, 1) * (2 + z * 0.8)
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

    dist, ang, ch, lh, fov = CAM[activity]
    ang *= rng.choice([-1, 1])
    common["weather"] = "rain" if m.get("rain") else "snow" if snow else "leaves" if m.get("leaves") else None
    if activity == "birdwatch" or (mood in ("golden", "spring", "autumn", "sunset") and rng.random() < 0.5):
        common["bird_center"] = base + f * 16 + np.array([0, 7 if activity == "birdwatch" else 10, 0])
        common["n_birds"] = int(rng.integers(4, 8))
    if activity == "birdwatch":
        common["look_off"] = np.array([0, 0.35, 0]) + f * 0.0
    if activity == "feed_ducks":
        common["look_off"] = f * 1.8
    if activity == "sit_grass":
        common["look_off"] = f * 3.0 + np.array([0, 0.6, 0])
    return Scene3D(world=w, mood=mood, base=base, yaw=yaw, pose_name=pname, vel=vel, land=land, shadow_col=sh,
                   cam_dist=dist, cam_angle=ang, cam_h=ch, look_h=lh, fov=fov, **common)


def render_frame(seed, height_px, mood=None, activity=None):
    sc = build(seed, height_px, mood, activity)
    return sc.frame(0, seed), sc.mood, sc.activity
