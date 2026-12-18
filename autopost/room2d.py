"""Cozy pixel room at night: a big window onto an animated night landscape (sometimes raining on the
glass), a desk with a glowing desktop computer, keyboard, steaming mug, desk lamp, plant and books,
and sometimes a cat asleep on the desk. Same interface as art.Scene (render(t) -> uint8 frame)."""
from __future__ import annotations

import math

import numpy as np

from .art import W, Scene, bayer, noise, rgb


class Room:
    def __init__(self, seed: int, height: int, season: str = "summer"):
        self.rng = rng = np.random.default_rng(seed + 501)
        self.H = H = height
        self.mood = str(rng.choice(["night", "night", "dusk"]))
        self.subject, self.shore, self.weather = "room", None, None
        self.tint = np.array([1, 1, 1], np.float32)
        self.horizon = int(H * 0.5)
        self.raining = season != "winter" and rng.random() < (0.75 if season == "monsoon" else 0.45)
        self.cat = rng.random() < 0.45
        # window: an animated night landscape seen through the glass
        self.view = Scene(seed + 7, H, mood=self.mood, subject=str(rng.choice(["house", "none", "lighthouse", "cabin", "bridge", "train"])), season=season)
        tall = H > 300
        self.wx0, self.wx1 = 34, W - 34
        self.wy0, self.wy1 = int(H * (0.1 if tall else 0.08)), int(H * (0.5 if tall else 0.55))
        self.desk = int(H * (0.72 if tall else 0.74))
        # lighting: warm lamp pool, cool monitor glow, moonlight from the window
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.lamp_x = W - 40
        self.mon = (52, self.desk - 22)
        lamp = np.clip(1 - np.hypot(xx - self.lamp_x, (yy - self.desk + 18) * 1.3) / 95, 0, 1) ** 1.6
        mon = np.clip(1 - np.hypot(xx - self.mon[0] - 18, yy - self.mon[1]) / 70, 0, 1) ** 2
        win = np.clip(1 - np.abs(xx - W / 2) / 120, 0, 1) * np.clip((yy - self.wy1) / 60 + 1, 0, 1) * (yy > self.wy1)
        self.light = (0.34 + lamp[..., None] * np.array([1.0, 0.72, 0.42]) * 1.1
                      + mon[..., None] * np.array([0.35, 0.6, 0.9]) * 0.6
                      + win[..., None] * np.array([0.35, 0.42, 0.65]) * 0.25).astype(np.float32)
        self.base = self._paint()
        self.drops = [(rng.uniform(self.wx0, self.wx1), rng.uniform(self.wy0, self.wy1), rng.uniform(8, 20))
                      for _ in range(40)]
        self.code = [(int(rng.integers(0, 3)), int(rng.integers(6, 26)), str(rng.choice(["#8ae0a0", "#e8e0a0", "#a0c8f0", "#e0a0c8"])))
                     for _ in range(40)]
        self.focus = (W // 2, self.desk)
        self.ground_y = np.full(W, self.desk)
        self.fg = np.zeros((H, W, 4), np.uint8)

    # ------------------------------------------------------------ static room
    def _paint(self):
        H, rng = self.H, self.rng
        img = np.zeros((H, W, 3), np.float32)
        wall = rgb(str(rng.choice(["#3a3046", "#2e3a44", "#41342e"])))
        tex = noise(rng, W, H, 3, 40, octaves=2)
        img[:] = wall * (0.92 + 0.12 * tex[..., None])
        for x in range(0, W, 12):  # wallpaper stripes
            img[:, x] *= 0.94
        # skirting / desk
        d = self.desk
        wood, wood_d, wood_l = rgb("#7a5234"), rgb("#4e3220"), rgb("#9a6c46")
        img[d:d + 3] = wood_l
        img[d + 3:d + 9] = wood
        img[d + 9:] = wood_d * (0.9 + 0.1 * noise(rng, W, H - d - 9, 30, 3, octaves=2)[..., None])
        for x in (18, W - 22):  # desk legs in shadow
            img[d + 9:, x:x + 5] = wood_d * 0.7
        # window frame and sill
        fr = rgb("#d8cfc0")
        x0, x1, y0, y1 = self.wx0, self.wx1, self.wy0, self.wy1
        img[y0 - 4:y1 + 4, x0 - 4:x1 + 4] = fr
        img[y1 + 4:y1 + 7, x0 - 8:x1 + 8] = rgb("#e8e0d2")
        img[y1 + 7:y1 + 8, x0 - 8:x1 + 8] = rgb("#a89c8c")
        # curtains
        for cx0, cx1 in ((x0 - 22, x0 - 2), (x1 + 2, x1 + 22)):
            col = rgb(str(rng.choice(["#8a3a3a", "#3a5a6a", "#6a5a3a"])))
            for x in range(max(cx0, 0), min(cx1, W)):
                fold = 0.8 + 0.2 * math.sin((x - cx0) * 0.9)
                img[y0 - 10:y1 + 26, x] = col * fold
        img[y0 - 12:y0 - 9, x0 - 26:x1 + 26] = rgb("#3a2a20")  # rod
        # posters / frames on the wall
        if rng.random() < 0.7:
            px = int(rng.choice([4, W - 26]))
            py = int(H * 0.2)
            img[py:py + 26, px:px + 20] = rgb("#e8e0d0")
            img[py + 2:py + 24, px + 2:px + 18] = rgb(str(rng.choice(["#4a7a9a", "#c87a4a", "#6a9a5a"])))
        # monitor (CRT desktop): body, screen bezel, stand
        mx, my = self.mon
        body, body_d = rgb("#d6cfbe"), rgb("#a8a090")
        img[my - 22:my + 14, mx - 4:mx + 42] = body
        img[my - 22:my + 14, mx + 36:mx + 42] = body_d
        img[my - 18:my + 10, mx:mx + 34] = rgb("#1a1e22")
        img[my + 14:d, mx + 12:mx + 26] = body_d
        img[d - 2:d, mx + 6:mx + 32] = body
        # keyboard and mouse
        kx = mx - 2
        img[d + 1:d + 4, kx:kx + 40] = rgb("#c8c0b0")
        for k in range(0, 38, 3):
            img[d + 2, kx + 1 + k] = rgb("#8a8478")
        img[d + 2:d + 4, kx + 46:kx + 50] = rgb("#c8c0b0")
        # lamp
        lx = self.lamp_x
        iron = rgb("#2a2a30")
        img[d - 2:d, lx - 8:lx + 8] = iron
        for k in range(22):
            img[d - 2 - k, int(lx - 2 + k * 0.4)] = iron
        for k in range(8):
            img[d - 26 + k, int(lx - 8 - k * 0.5):int(lx + 12 + k * 0.5)] = rgb("#d8a048") * (0.8 + 0.03 * k)
        img[d - 18:d - 16, lx - 10:lx + 16] = rgb("#ffe4a0")
        # books and plant
        bx = W - 74
        for i, col in enumerate(("#8a3a3a", "#3a6a8a", "#c8a050", "#4a7a4a")):
            h = 12 + (i * 5) % 7
            img[d - h:d, bx + i * 4:bx + i * 4 + 4] = rgb(col)
        px = 8
        img[d - 10:d, px:px + 12] = rgb("#b0603a")
        for k in range(12):
            a = k * 0.55
            for r in range(4, 14):
                y, x = int(d - 10 - r * abs(math.cos(a)) * 0.9), int(px + 6 + r * math.sin(a) * 0.7)
                if 0 <= y < H and 0 <= x < W:
                    img[y, x] = rgb("#4a8a4a") if r % 3 else rgb("#6aaa5a")
        # mug
        gx = mx + 56
        img[d - 8:d, gx:gx + 7] = rgb("#e8e2d6")
        img[d - 6:d - 3, gx + 7:gx + 9] = rgb("#e8e2d6")
        img[d - 8, gx + 1:gx + 6] = rgb("#4a2c1c")
        self.mug = (gx + 3, d - 9)
        return img

    # ------------------------------------------------------------ frame
    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.base.copy()
        x0, x1, y0, y1 = self.wx0, self.wx1, self.wy0, self.wy1
        view = self.view.render(t).astype(np.float32)
        hz = self.view.horizon
        top = max(0, hz - int((y1 - y0) * 0.72))
        f[y0:y1, x0:x1] = view[top:top + (y1 - y0), x0:x1] * 0.92
        if self.raining:  # drops sliding down the glass
            for x, y, sp in self.drops:
                yy = y0 + (y - y0 + sp * t) % (y1 - y0)
                for k in range(3):
                    if y0 <= int(yy) - k < y1:
                        f[int(yy) - k, int(x)] = f[int(yy) - k, int(x)] * 0.5 + np.array([200, 210, 225]) * 0.5
        mid = (x0 + x1) // 2  # muntins
        f[y0:y1, mid - 1:mid + 1] = rgb("#d8cfc0")
        f[(y0 + y1) // 2 - 1:(y0 + y1) // 2 + 1, x0:x1] = rgb("#d8cfc0")
        f = f * self.light
        # glowing screen with scrolling code and a blinking cursor (not lit by the room)
        mx, my = self.mon
        scr = np.array([24, 40, 46], np.float32)
        f[my - 16:my + 8, mx + 2:mx + 32] = scr
        n0 = int(t * 1.5)
        for r in range(8):
            ind, ln, col = self.code[(n0 + r) % len(self.code)]
            y = my - 15 + r * 3
            f[y, mx + 4 + ind * 2:mx + 4 + ind * 2 + min(ln, 26 - ind * 2)] = rgb(col)
        if int(t * 2) % 2:
            f[my + 6, mx + 4:mx + 7] = rgb("#e8f8e8")
        f[my - 16:my + 8, mx + 2:mx + 32:2] *= 0.88  # scanlines
        # steam from the mug
        gx, gy = self.mug
        for k in range(10):
            tt = (t * 0.8 + k * 0.33) % 3.3
            y = gy - tt * 6
            x = gx + math.sin(tt * 2.5 + k) * 1.8
            a = 0.35 * (1 - tt / 3.3)
            if 0 <= int(y) < self.H:
                f[int(y), int(x)] = f[int(y), int(x)] * (1 - a) + 235 * a
        if self.cat:  # a cat asleep on the desk: curled up, breathing, tail tip twitching
            cx, cy = W - 108, self.desk
            br = 0.5 + 0.5 * math.sin(t * 1.6)
            col, dark = rgb("#d88a48") * 0.9, rgb("#a05a2a")
            for dx in range(-9, 10):
                h = int(5.5 * math.sqrt(max(0, 1 - (dx / 9.5) ** 2)) + br * 0.6)
                f[cy - h:cy, cx + dx] = col if dx % 4 else dark
            f[cy - 7:cy - 4, cx - 9:cx - 5] = col
            f[cy - 9, cx - 9] = col
            f[cy - 9, cx - 6] = col
            f[cy - 5, cx - 8:cx - 6] = rgb("#3a2414")
            tw = int(math.sin(t * 3) > 0.7)
            f[cy - 2 - tw, cx + 9:cx + 12] = dark
        return np.clip(f, 0, 255).astype(np.uint8)
