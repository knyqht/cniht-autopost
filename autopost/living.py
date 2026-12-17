"""Animated life and natural events over the 2D pixel scenes: a cat, rabbit, deer, owl, ducks,
butterflies, fireflies, birds, plus shooting stars, aurora, rainbow, sun rays, lightning, falling
petals and a campfire. Everything is drawn on the low-res frame (floats 0..1) each frame, so it
stays crisp pixel art after the 5x upscale. Static props (trees, lamp post, bench, logs) go into
the scene's foreground once, at build time.
"""
from __future__ import annotations

import math

import numpy as np

from .art import W, bayer, rgb

CAT = [
    ".K.......K..",
    ".KK.....KK..",
    ".KcK...KcK..",
    ".KcccccccK..",
    "KcccccccccK.",
    "KcEEcccEEcK.",
    "KccccNccccK.",
    ".KccwwwccK..",
    "..KKcccKK...",
    ".KcccccccK..",
    "KcccccccccK.",
    "KccccccccccK",
    "KcwwcccwwccK",
    ".KKKKKKKKKK.",
]
RABBIT = [
    ".Kw.Kw....",
    ".Kw.Kw....",
    ".Kw.Kw....",
    ".KwwwwK...",
    "KwEwwwwK..",
    "KwwwwwwwK.",
    ".KNwwwwwwK",
    "..KwwwwwwK",
    "..KwwwwwwwK",
    "..KwwKwwwWK",
    "...KK.KKKK.",
]
OWL = [
    "K.....K",
    "KbbbbbK",
    "bYYbYYb",
    "bYKbYKb",
    "bbbObbb",
    "bBBBBBb",
    "bBbBbBb",
    ".bBBBb.",
    "..O.O..",
]
DUCK = [
    "...GG.",
    "..GGEo",
    "BBBBB.",
    ".BBBB.",
]


def c(h):
    return rgb(h) / 255.0


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def put(f, x, y, col, a=1.0, s=1):
    x, y = int(round(x)), int(round(y))
    for yy in range(y, y + s):
        for xx in range(x, x + s):
            if 0 <= xx < f.shape[1] and 0 <= yy < f.shape[0]:
                f[yy, xx] = f[yy, xx] * (1 - a) + np.asarray(col) * a


S = 2  # animals are drawn with 2x2 pixels so they read at phone size


def sprite(f, art, cols, x0, yb, flip=False, s=S):
    h = len(art)
    for j, row in enumerate(art):
        if flip:
            row = row[::-1]
        for i, ch in enumerate(row):
            if ch in cols:
                put(f, x0 + i * s, yb - (h - j) * s, cols[ch], s=s)


class Life:
    """Picks and animates the living things / events for one scene."""

    def __init__(self, sc, rng, kinds):
        self.sc, self.rng, self.kinds = sc, rng, list(kinds)
        self.H = sc.H
        self.tint = np.asarray(sc.tint, np.float32)
        self.sky = (sc.fg[..., 3] == 0) & (np.arange(sc.H)[:, None] < sc.horizon)
        self.events = []  # (time, sound) for the soundtrack
        for k in self.kinds:
            getattr(self, "_setup_" + k, lambda: None)()

    # ------------------------------------------------------------ placement
    def _ground_spot(self, width=14):
        rng, sc = self.rng, self.sc
        fx = getattr(sc, "focus", (W // 2, 0))[0] if sc.subject != "none" else -999
        for _ in range(40):
            x = int(rng.uniform(6, W - width - 6))
            if abs(x + width / 2 - fx) > 34:
                break
        gy = int(sc.ground_y[min(x + width // 2, W - 1)])
        yb = int(gy + (self.H - gy) * rng.uniform(0.35, 0.65))
        return x, yb

    def _shade(self, h):
        return c(h) * self.tint

    # ------------------------------------------------------------ animals
    def _setup_cat(self):
        self.cat = self._ground_spot(26)
        col = str(self.rng.choice(["#e09048", "#8a8a92", "#2c2a30", "#d8c8b0"]))
        self.cat_cols = {"c": self._shade(col), "K": self._shade(col) * 0.45, "w": self._shade("#f2ece2"),
                         "E": c("#9ad07a"), "N": c("#e8a0a0")}
        self.events += [(float(t), "meow") for t in self.rng.uniform(1.5, 9, int(self.rng.integers(1, 3)))]
        self.events.append((None, "purr"))

    def _draw_cat(self, f, t):
        x0, yb = self.cat
        cols = dict(self.cat_cols)
        if (t % 3.7) < 0.14:
            cols["E"] = cols["K"]
        sprite(f, CAT, cols, x0, yb)
        for k in range(8):  # tail curling up the right side, swishing
            a = k / 7
            sw = math.sin(t * 2.1 - a * 2.5) * 2.5 * a
            put(f, x0 + (11 + a * 4 + sw) * S, yb - (2 + a * 7) * S, cols["c"] if k < 7 else cols["K"], s=S)

    def _setup_rabbit(self):
        self.rab = self._ground_spot(22)
        col = str(self.rng.choice(["#b89a7a", "#d8d0c8", "#8a7a6a"]))
        self.rab_cols = {"w": self._shade(col), "K": self._shade(col) * 0.5, "W": c("#f6f2ee"),
                         "E": c("#1a1414"), "N": c("#d89090")}
        self.rab_flip = bool(self.rng.random() < 0.5)

    def _draw_rabbit(self, f, t):
        x0, yb = self.rab
        ph = t % 4.2
        hop = int(4 * math.sin(math.pi * (ph - 3.4) / 0.5)) if 3.4 < ph < 3.9 else 0
        nhops = int(t // 4.2) + (ph > 3.65)
        x = x0 + (nhops * 10 if not self.rab_flip else -nhops * 10)
        art = RABBIT if int(t * 3) % 7 else [r.replace("w.Kw", "..Kw", 1) for r in RABBIT]  # ear twitch
        sprite(f, art, self.rab_cols, x, yb - hop * S, flip=self.rab_flip)

    def _setup_deer(self):
        self.deer = self._ground_spot(40)
        self.deer_flip = bool(self.rng.random() < 0.5)

    def _draw_deer(self, f, t):
        x0, yb = self.deer
        body, dark, light = self._shade("#a06a40"), self._shade("#6a4228"), self._shade("#d8b088")
        s = -1 if self.deer_flip else 1
        bx = x0 + (32 if self.deer_flip else 0)

        def P(dx, dy, col):
            put(f, bx + s * dx * S, yb + dy * S, col, s=S)
        for dx in range(0, 15):  # body
            for dy in range(-13, -7):
                P(dx, dy, light if dy == -8 and 3 < dx < 12 else body)
        for lx in (1, 3, 11, 13):  # legs
            for dy in range(-7, 0):
                P(lx, dy, dark)
        P(-1, -12, c("#f4eee6"))  # tail
        ph = t % 6.0
        graze = ease(min(1, max(0, (ph - 0.5) / 0.6))) * (1 - ease(min(1, max(0, (ph - 4.2) / 0.6))))
        hx, hy = 17 + graze * 1.0, -19 + graze * 15
        for k in range(7):  # neck
            a = k / 6
            P(13 + (hx - 13) * a, -12 + (hy + 2 + 12) * a, body)
            P(14 + (hx - 13) * a, -12 + (hy + 2 + 12) * a, body)
        for dx in range(0, 4):  # head
            for dy in range(0, 3):
                P(hx + dx, hy + dy, body)
        P(hx + 4, hy + 2, c("#1a1414"))
        P(hx + 1, hy, c("#1a1414"))
        if graze < 0.5 and int(t * 4) % 9:
            P(hx - 1, hy - 1, dark)
            P(hx - 1, hy - 2, dark)

    def _setup_owl(self):
        sc, rng = self.sc, self.rng
        x = int(rng.choice([rng.uniform(14, 50), rng.uniform(W - 60, W - 24)]))
        gy = int(sc.ground_y[min(x, W - 1)]) + 6
        top = gy - int(rng.uniform(70, 95))
        bark = rgb("#2a2024") * sc.tint
        sc._rect(x, top, x + 4, gy + 2, bark)
        sc._rect(x + 4, top + 22, x + 26, top + 24, bark)
        for k in range(6):
            sc._put(top + 22 - k, x + 20 + k // 2, bark)
            sc._put(top + 10 + k, x - 1 - k, bark)
        self.owl = (x + 10, top + 22)
        self.events += [(float(t), "hoot") for t in (rng.uniform(1.0, 3.0), rng.uniform(5.5, 8.0))]

    def _draw_owl(self, f, t):
        x, yb = self.owl
        cols = {"K": c("#2a2018"), "b": c("#6a5038"), "B": c("#a08460"), "Y": c("#f2c838"), "O": c("#d89838")}
        if (t % 4.3) < 0.18:
            cols["Y"] = cols["b"]
            cols["K"] = cols["b"]
        turn = int(math.sin(t * 0.7) > 0.8)
        sprite(f, OWL, cols, x + turn * S, yb)

    def _setup_ducks(self):
        sc, rng = self.sc, self.rng
        if sc.shore is None:
            self.kinds.remove("ducks")
            return
        n = int(rng.integers(2, 5))
        y0 = sc.horizon + int((sc.shore - sc.horizon) * rng.uniform(0.4, 0.75))
        x0 = rng.uniform(20, W - 60)
        self.ducks = [(x0 + i * rng.uniform(14, 20), y0 + rng.uniform(-3, 3), rng.uniform(0, 6)) for i in range(n)]
        self.duck_dir = 1 if rng.random() < 0.5 else -1
        self.events += [(None, "water")] + [(float(t), "quack") for t in rng.uniform(0.8, 10, int(rng.integers(2, 5)))]

    def _draw_ducks(self, f, t):
        cols = {"G": c("#2f6a3a"), "E": c("#101010"), "o": c("#e8a030"), "B": self._shade("#8a6a4a")}
        for x, y, ph in self.ducks:
            xx = x + self.duck_dir * 1.6 * t
            yy = y + math.sin(t * 2 + ph) * 0.6
            sprite(f, DUCK, cols, xx, yy, flip=self.duck_dir < 0)
            for k in range(3):  # wake ripples
                put(f, xx + (13 + 3 * k if self.duck_dir < 0 else -2 - 3 * k), yy + 1, c("#e8eef2"), 0.35 - 0.1 * k)

    # ------------------------------------------------------------ small life
    def _setup_butterflies(self):
        rng = self.rng
        self.flies = [(rng.uniform(20, W - 20), self.sc.ground_y.min() + rng.uniform(-6, 30), rng.uniform(0, 6),
                       c(str(rng.choice(["#f6d860", "#f2a6c0", "#ffffff", "#a8c8f8"])))) for _ in range(int(rng.integers(2, 5)))]

    def _draw_butterflies(self, f, t):
        for x, y, ph, col in self.flies:
            xx = x + 18 * math.sin(t * 0.5 + ph) + 6 * math.sin(t * 1.7 + ph * 2)
            yy = y + 8 * math.sin(t * 0.8 + ph * 3) + 3 * math.sin(t * 3 + ph)
            put(f, xx, yy, col * 0.7)
            if int(t * 10 + ph * 5) % 2:
                put(f, xx - 1, yy - 1, col)
                put(f, xx + 1, yy - 1, col)
            else:
                put(f, xx, yy - 1, col)

    def _setup_fireflies(self):
        rng = self.rng
        gy = int(self.sc.ground_y.min())
        self.ff = [(rng.uniform(0, W), rng.uniform(gy - 30, self.H - 4), rng.uniform(0, 6), rng.uniform(0.6, 1.4))
                   for _ in range(int(rng.integers(14, 26)))]
        self.events.append((None, "crickets"))

    def _draw_fireflies(self, f, t):
        core, glow = c("#f4ffa0"), c("#b8e05a")
        for x, y, ph, sp in self.ff:
            b = max(0.0, math.sin(t * sp * 2 + ph)) ** 2
            if b < 0.05:
                continue
            xx = x + 6 * math.sin(t * 0.3 * sp + ph)
            yy = y + 4 * math.sin(t * 0.45 * sp + ph * 2)
            put(f, xx, yy, core, b)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                put(f, xx + dx, yy + dy, glow, 0.35 * b)

    def _setup_birds(self):
        rng = self.rng
        self.flock = [(rng.uniform(-60, 0) + i * rng.uniform(4, 8), rng.uniform(0.12, 0.4) * self.sc.horizon + i * rng.uniform(-3, 3),
                       rng.uniform(0, 6)) for i in range(int(rng.integers(4, 9)))]
        self.events += [(float(t), "bird") for t in rng.uniform(0.5, 10, 3)]

    def _draw_birds(self, f, t):
        col = c("#2a2430")
        for x, y, ph in self.flock:
            xx = (x + 9 * t) % (W + 80) - 40
            yy = y + math.sin(t * 1.1 + ph) * 2
            up = int(t * 5 + ph) % 2
            for dx, dy in ((-2, -up), (-1, 0), (0, 1), (1, 0), (2, -up)):
                put(f, xx + dx, yy + dy, col)

    # ------------------------------------------------------------ sky events
    def _setup_shooting_stars(self):
        rng = self.rng
        self.shoot = []
        tt = rng.uniform(0.4, 1.5)
        while tt < 18:
            self.shoot.append((tt, rng.uniform(20, W - 20), rng.uniform(0.05, 0.35) * self.sc.horizon,
                               rng.choice([-1, 1]), rng.uniform(70, 110)))
            tt += rng.uniform(1.8, 3.8)

    def _draw_shooting_stars(self, f, t):
        for t0, x, y, d, sp in self.shoot:
            dt = t - t0
            if not 0 <= dt < 0.6:
                continue
            hx, hy = x + d * sp * dt, y + sp * 0.45 * dt
            fade = 1 - dt / 0.6
            for k in range(12):
                a = fade * (1 - k / 12)
                px, py = hx - d * k, hy - 0.45 * k
                if 0 <= int(py) < self.H and 0 <= int(px) < W and self.sky[int(py), int(px)]:
                    put(f, px, py, c("#fffbe8"), a)

    def _setup_aurora(self):
        self.au_y = np.arange(self.H)[:, None].astype(np.float32)
        self.au_x = np.arange(W)[None, :].astype(np.float32)

    def _draw_aurora(self, f, t):
        hz = self.sc.horizon
        yc = hz * 0.3 + 10 * np.sin(self.au_x * 0.045 + t * 0.35) + 5 * np.sin(self.au_x * 0.12 - t * 0.6)
        d = (self.au_y - yc) / (hz * 0.45)
        band = np.where(d > 0, np.exp(-d * 2.2), np.exp(d * 9)) * (d > -0.3)
        shimmer = 0.6 + 0.25 * np.sin(self.au_x * 0.11 + t * 1.2 + np.sin(self.au_x * 0.05) * 3) + 0.15 * np.sin(self.au_x * 0.31 - t * 2)
        a = np.clip(band * shimmer * 0.42, 0, 0.42) * self.sky
        a = np.where(a > bayer(self.H, W) * 0.12, a, 0)[..., None]
        col = np.where((d > 0.55)[..., None], c("#8a6ad8"), c("#58f0a8"))
        f[:] = f + col * a

    def _setup_rainbow(self):
        rng = self.rng
        self.rb = (rng.uniform(0.3, 0.7) * W, self.sc.horizon + rng.uniform(30, 70), rng.uniform(120, 160))
        yy, xx = np.mgrid[0:self.H, 0:W]
        self.rb_r = np.hypot(xx - self.rb[0], yy - self.rb[1])

    def _draw_rainbow(self, f, t):
        cols = ["#ff5050", "#ff9a40", "#ffe060", "#70e070", "#50a8ff", "#6a60e0", "#a060d0"]
        r0 = self.rb[2]
        a0 = 0.3 * ease(t / 2.5) if t < 2.5 else 0.3
        if t == 0:
            a0 = 0.3
        for i, col in enumerate(cols):
            m = (self.rb_r >= r0 - 2 * i - 2) & (self.rb_r < r0 - 2 * i) & self.sky
            f[m] = f[m] * (1 - a0) + c(col) * a0

    def _setup_sunrays(self):
        sc = self.sc
        sx, sy = sc.sun_x, getattr(sc, "sun_y", sc.horizon - 15)
        yy, xx = np.mgrid[0:self.H, 0:W]
        self.ray_ang = np.arctan2(yy - sy, xx - sx)
        self.ray_fall = np.clip(1 - np.hypot(xx - sx, yy - sy) / (self.H * 0.9), 0, 1) ** 1.5
        self.ray_col = c(sc.m["sun"] or "#ffe8b0")

    def _draw_sunrays(self, f, t):
        p = np.sin(self.ray_ang * 9 + t * 0.12) + 0.6 * np.sin(self.ray_ang * 23 - t * 0.09) + 0.4 * np.sin(self.ray_ang * 41 + 1.3)
        a = np.clip((p - 0.9) * 0.3, 0, 0.1) * self.ray_fall * np.where(self.sky, 1.0, 0.35)
        a = np.where(a > bayer(self.H, W) * 0.05, a, 0)[..., None]
        f[:] = f + self.ray_col * a

    def _setup_lightning(self):
        rng = self.rng
        self.bolts = []
        tt = rng.uniform(0.8, 2.0)
        while tt < 18:
            xs = [rng.uniform(30, W - 30)]
            ys = np.linspace(rng.uniform(0, 0.15) * self.sc.horizon, self.sc.horizon * rng.uniform(0.7, 1.0), 14)
            for _ in ys[1:]:
                xs.append(xs[-1] + rng.uniform(-5, 5))
            self.bolts.append((tt, list(zip(xs, ys))))
            self.events.append((tt + rng.uniform(0.3, 1.2), "thunder"))
            tt += rng.uniform(3.0, 5.5)
        self.events.append((None, "rain"))

    def _draw_lightning(self, f, t):
        for t0, pts in self.bolts:
            dt = t - t0
            if not 0 <= dt < 0.25:
                continue
            on = dt < 0.07 or 0.12 < dt < 0.17
            if on:
                f[self.sky] = f[self.sky] * 0.55 + c("#e8e4ff") * 0.45
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    for s in range(6):
                        a = s / 6
                        put(f, x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, c("#ffffff"))
                        put(f, x0 + (x1 - x0) * a + 1, y0 + (y1 - y0) * a, c("#c8c0ff"), 0.6)

    # ------------------------------------------------------------ props with life
    def _setup_blossom(self):
        sc, rng = self.sc, self.rng
        x = int(rng.choice([rng.uniform(30, 70), rng.uniform(W - 70, W - 30)]))
        gy = int(sc.ground_y[min(x, W - 1)]) + 10
        sc._rect(x - 2, gy - 40, x + 3, gy + 2, rgb("#4a3028") * sc.tint)
        sc._rect(x + 2, gy - 30, x + 12, gy - 28, rgb("#4a3028") * sc.tint)
        pink = (rgb("#f0a8c0") * sc.tint, rgb("#c87898") * sc.tint, rgb("#ffe0ec") * sc.tint)
        for dx, dy, r in ((0, -50, 20), (-16, -40, 13), (16, -42, 14), (-6, -64, 12), (9, -62, 12)):
            sc._blob(x + dx, gy + dy, r, pink)
        self.sky = (sc.fg[..., 3] == 0) & (np.arange(sc.H)[:, None] < sc.horizon)
        self.petals = [(x + rng.uniform(-25, 25), gy - rng.uniform(40, 70), rng.uniform(0, 6), rng.uniform(6, 12))
                       for _ in range(18)]

    def _draw_blossom(self, f, t):
        for x, y, ph, sp in self.petals:
            tt = (t * sp / 10 + ph) % 7
            yy = y + tt * 10
            xx = x + tt * 6 + 3 * math.sin(t * 1.5 + ph)
            if yy < self.H:
                put(f, xx, yy, c("#ffc8da"))

    def _setup_campfire(self):
        sc, rng = self.sc, self.rng
        x, yb = self._ground_spot(30)
        wood = rgb("#5a3a24") * sc.tint
        for k in range(26):
            sc._rect(x + 2 + k, yb - k // 4, x + 3 + k, yb - k // 4 + 2, wood)
            sc._rect(x + 2 + k, yb - 6 + k // 4, x + 3 + k, yb - 6 + k // 4 + 2, wood * 0.8)
        for k in range(8):
            sc._rect(x + 2 + 3 * k, yb + 2, x + 4 + 3 * k, yb + 4, rgb("#6a6a70") * sc.tint)
        self.fire = (x + 15, yb - 3)
        yy, xx = np.mgrid[0:self.H, 0:W]
        self.fire_glow = np.clip(1 - np.hypot(xx - x - 9, (yy - yb) * 1.6) / 55, 0, 1) ** 2
        self.sparks = [(rng.uniform(0, 3), rng.uniform(-3, 3), rng.uniform(10, 20)) for _ in range(10)]
        self.events.append((None, "crackle"))

    def _draw_campfire(self, f, t):
        fx, fy = self.fire
        fl = 0.85 + 0.15 * math.sin(t * 13) * math.sin(t * 7.3)
        f[:] = f + c("#ff9a40")[None, None, :] * (self.fire_glow * 0.35 * fl)[..., None]
        for dx in range(-8, 9):
            h = (15 - abs(dx) * 1.5) * (0.75 + 0.35 * math.sin(t * 11 + dx * 1.7) * math.sin(t * 5.3 + dx))
            for k in range(int(max(0, h))):
                a = k / max(h, 1)
                col = c("#fff2a0") if a < 0.3 and abs(dx) < 2 else c("#ffb030") if a < 0.65 else c("#e8502a")
                put(f, fx + dx + math.sin(t * 9 + k) * 0.6 * a, fy - k, col)
        for ph, ox, sp in self.sparks:
            tt = (t * 0.9 + ph) % 2.2
            put(f, fx + ox + math.sin(t * 3 + ph) * 3, fy - 6 - tt * sp, c("#ffd070"), max(0, 1 - tt / 2.2))

    def _setup_lamppost(self):
        sc, rng = self.sc, self.rng
        x = int(rng.choice([rng.uniform(40, 80), rng.uniform(W - 90, W - 50)]))
        gy = int(sc.ground_y[min(x, W - 1)]) + 14
        iron = rgb("#1e1c24") * sc.tint
        sc._rect(x, gy - 60, x + 2, gy, iron)
        sc._rect(x - 3, gy - 64, x + 5, gy - 60, iron)
        sc._rect(x - 2, gy - 60, x + 4, gy - 56, rgb("#ffe6a0"))
        wood = rgb("#5a3e2a") * sc.tint
        bx = x + 8
        sc._rect(bx, gy - 8, bx + 22, gy - 6, wood)
        sc._rect(bx, gy - 14, bx + 22, gy - 12, wood)
        for lx in (bx + 1, bx + 20):
            sc._rect(lx, gy - 6, lx + 1, gy, iron)
        self.lamp = (x + 1, gy - 58)
        yy, xx = np.mgrid[0:self.H, 0:W]
        cone = np.clip(1 - np.abs(xx - x - 1) / (8 + (yy - gy + 58) * 0.45), 0, 1) * (yy > gy - 58)
        self.lamp_glow = (cone * np.clip(1 - (yy - gy + 58) / 80, 0, 1)) * 0.3 + \
            np.clip(1 - np.hypot(xx - x - 1, yy - gy + 58) / 20, 0, 1) ** 2 * 0.5
        self.moths = [rng.uniform(0, 6) for _ in range(3)]

    def _draw_lamppost(self, f, t):
        fl = 1.0 if (t % 5.3) > 0.08 else 0.6
        f[:] = f + c("#ffd890")[None, None, :] * (self.lamp_glow * fl)[..., None]
        lx, ly = self.lamp
        for ph in self.moths:
            put(f, lx + 5 * math.sin(t * 3 + ph), ly + 3 + 3 * math.sin(t * 4.3 + ph * 2), c("#f6f0e0"))

    # ------------------------------------------------------------ frame
    def draw(self, f, t):
        order = ["sunrays", "aurora", "rainbow", "lightning", "shooting_stars", "birds", "lamppost", "campfire",
                 "blossom", "ducks", "deer", "rabbit", "cat", "owl", "butterflies", "fireflies"]
        for k in order:
            if k in self.kinds:
                getattr(self, "_draw_" + k)(f, t)
        return np.clip(f, 0, 1)
