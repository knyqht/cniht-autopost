"""Procedural pixel-art landscapes.

A Scene is built once from a seed, mood and subject, then rendered at any time t
(seconds) so reels can animate clouds, stars, water shimmer and birds.
Everything is drawn at low resolution (216 px wide) and upscaled 5x.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

W = 216
SCALE = 5
_BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16


def rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def bayer(h: int, w: int) -> np.ndarray:
    return np.tile(_BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]


def noise(rng, w, h, cx, cy, octaves=4, persistence=0.5) -> np.ndarray:
    """Fractal value noise in [0, 1], cell size cx by cy at the first octave."""
    total = np.zeros((h, w), np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        sx, sy = max(cx / 2 ** o, 1.0), max(cy / 2 ** o, 1.0)
        gw, gh = int(w / sx) + 3, int(h / sy) + 3
        g = rng.random((gh, gw)).astype(np.float32)
        a = np.asarray(Image.fromarray(g, "F").resize((int(gw * sx), int(gh * sy)), Image.BICUBIC))[:h, :w]
        total += amp * a
        norm += amp
        amp *= persistence
    total /= norm
    lo, hi = np.percentile(total, 1), np.percentile(total, 99)
    return np.clip((total - lo) / (hi - lo + 1e-6), 0, 1)


# --------------------------------------------------------------------------- moods
# hills: far -> near, each (base, dark, light). tint multiplies sprite colours.
MOODS = {
    "golden": dict(
        sky=["#2c68c0", "#4a88d6", "#72a7e6", "#a5c9ef", "#d3e6f1"],
        cloud=["#ffffff", "#e2eaf4", "#b0c0d8"], light=(0.3, -1), coverage=0.42,
        sun=None, moon=False, stars=False, night=False, tint=(1.0, 1.0, 1.0),
        hills=[("#8fb0a0", "#80a394", "#a3c2b0"), ("#5e9a48", "#4a8238", "#7ab25a"),
               ("#3f8a2c", "#2f6f22", "#62a83f"), ("#2f7a22", "#225e18", "#4f9a30")],
        ground=("#4f9a2c", "#3a7a20", "#86c450"), water="#3f6f9a"),
    "sunset": dict(
        sky=["#3a3c78", "#5e4688", "#a3547f", "#dc6f5c", "#f5a65a"],
        cloud=["#ffcf78", "#ef8658", "#8f4a78"], light=(0.6, 1), coverage=0.5,
        sun="#ffe3a0", moon=False, stars=False, night=False, tint=(0.95, 0.78, 0.78),
        hills=[("#6e4a78", "#5e3f68", "#85597f"), ("#3c3a58", "#302e4a", "#534a68"),
               ("#26402e", "#1c3324", "#3a5536"), ("#1c3a22", "#142e1a", "#2f5028")],
        ground=("#1f4626", "#15361b", "#3e6a32"), water="#4a3a6a"),
    "dusk": dict(
        sky=["#25234c", "#433873", "#7f5891", "#c97c98", "#f0ae9e"],
        cloud=["#f8c4b2", "#c487a6", "#6a5788"], light=(0.0, 1), coverage=0.38,
        sun=None, moon=True, stars=True, night=False, tint=(0.72, 0.66, 0.82),
        hills=[("#5d4f80", "#514574", "#6f5f90"), ("#3a3a64", "#2f2f56", "#4a4a74"),
               ("#26304a", "#1d263d", "#344260"), ("#1a2438", "#131b2c", "#28344c")],
        ground=("#1d2a3a", "#141f2c", "#2c3e52"), water="#3c3a68"),
    "night": dict(
        sky=["#060a1c", "#0b1430", "#132146", "#1d305a", "#2a426c"],
        cloud=["#58689a", "#394873", "#232f58"], light=(-0.5, -1), coverage=0.3,
        sun=None, moon=True, stars=True, night=True, tint=(0.38, 0.44, 0.66),
        hills=[("#374b77", "#2d3e65", "#455d8e"), ("#283a5d", "#202e4d", "#374b74"),
               ("#1e2b45", "#172137", "#2b3d62"), ("#18243a", "#111a2b", "#243454")],
        ground=("#1b2b40", "#142031", "#2b425d"), water="#23375d"),
    "dawn": dict(
        sky=["#6f96cc", "#9db6df", "#d2c3d8", "#f2d2bd", "#fbe6c6"],
        cloud=["#fff4e4", "#f0c6be", "#b3a2c4"], light=(-0.6, 1), coverage=0.36,
        sun="#fff1c6", moon=False, stars=False, night=False, tint=(0.96, 0.9, 0.9),
        hills=[("#a7a9c6", "#9a9cba", "#b8bad4"), ("#7f9a9a", "#708c8c", "#93acaa"),
               ("#5a8064", "#4a6e54", "#709574"), ("#3e6e48", "#305c3a", "#558a5c")],
        ground=("#467a46", "#356238", "#6a9a5a"), water="#8a9ac0"),
    "overcast": dict(
        sky=["#66768a", "#7e8c9c", "#97a3ad", "#aeb7bd", "#c4cacb"],
        cloud=["#d7dbdd", "#a8b0b7", "#7b8692"], light=(0, -1), coverage=0.6,
        sun=None, moon=False, stars=False, night=False, tint=(0.82, 0.84, 0.88),
        hills=[("#8a9696", "#7f8b8c", "#99a4a3"), ("#62796a", "#556b5d", "#738a7a"),
               ("#4a6650", "#3d5743", "#5c7a60"), ("#3a5a40", "#2e4a33", "#4c6e50")],
        ground=("#3e6040", "#304e33", "#5a7a56"), water="#5d6e80"),
    "autumn": dict(
        sky=["#4f86cc", "#7aa6dc", "#a9c6e4", "#e0d4c0", "#f2d6a4"],
        cloud=["#fff6e8", "#ecd6c4", "#b8a8b4"], light=(0.5, -1), coverage=0.4,
        sun=None, moon=False, stars=False, night=False, tint=(1.0, 0.94, 0.86),
        hills=[("#b8a08a", "#ab937e", "#c8b29c"), ("#c0763a", "#a2602c", "#d8904a"),
               ("#a4522a", "#86401f", "#c4683a"), ("#6e6a2a", "#58541e", "#8a8436")],
        ground=("#8a7a30", "#6e6024", "#b09a48"), water="#4f78a0"),
}

# --------------------------------------------------------------------------- seasons
# Land colours as they look in plain daylight; each scene relights them for its mood (night, sunset...).
SEASONS = ["spring", "summer", "monsoon", "autumn", "winter"]
SEASON_LAND = {
    "spring": dict(hills=[("#9ab8a8", "#8aaa9a", "#b0ccbc"), ("#7ab85a", "#62a048", "#9ad070"),
                          ("#5aa83c", "#48902e", "#80c458"), ("#4a9a32", "#387e24", "#6ab848")],
                   ground=("#68b040", "#4e9030", "#a0d868")),
    "monsoon": dict(hills=[("#7f9a90", "#738d84", "#8fa89e"), ("#3f7f38", "#306a2a", "#56984a"),
                           ("#2f7028", "#22581c", "#448a38"), ("#24621e", "#1a4c15", "#367a2c")],
                    ground=("#357a28", "#28601e", "#5a9a40")),
    "autumn": dict(hills=MOODS["autumn"]["hills"], ground=MOODS["autumn"]["ground"]),
    "winter": dict(hills=[("#c4ccd8", "#b4bdcc", "#d8dfe8"), ("#e4eaf0", "#c6d0dc", "#f6f9fb"),
                          ("#dfe6ee", "#bcc8d6", "#f4f7fa"), ("#e8edf3", "#c2cddb", "#ffffff")],
                   ground=("#eef2f6", "#c8d2de", "#ffffff")),
}
AUTUMN_LEAVES = [("#d8803a", "#b05e26", "#f0a050"), ("#c0402a", "#902e1e", "#e0603a"), ("#e0b030", "#b08420", "#f4d060")]
BLOSSOM = ("#f0b0c8", "#cf86a2", "#ffdce8")
SNOW_PINE = ("#3c6650", "#284a3a", "#eef4f8")
SNOW_TREE = ("#e8eef4", "#c4d0dc", "#ffffff")


def _lum(c):
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


FOX = [
    "..K...............K..",
    "..KK.............KK..",
    "..KoK...........KoK..",
    "..KooL.........LooK..",
    "..LooLO.......OLooL..",
    "..LOOLOOOOOOOOOLOOL..",
    "..LOOOOOOOOOOOOOOOO..",
    ".LOOOOOOOOOOOOOOOOOo.",
    ".LOOOOKKOOOOOKKOOOOo.",
    ".LOOOOOOOOOOOOOOOOOo.",
    "WWWOOOOOOOOOOOOOOOWWW",
    ".WWWWOOOOOOOOOOOWWWw.",
    "..WWWWWOOOOOOOWWWWw..",
    "...WWWWWWWNWWWWWWw...",
    "....WWWWWWWWWWWWw....",
    "......WWWWWWWWw......",
    ".....OOWWWWWWWoo.....",
    "....OOOWWWWWWWooo....",
    "....OOOWWWWWWWooo....",
    "...OOOOWWWWWWWoooo...",
    "...OOOOWWWWWWwoooo...",
    "...OOOOOWWWWwooooo...",
    "..OOOOOOWWWwoooooo...",
    "..OOOOOOOWwoooooooLL.",
    "..OOKOOOOOOOOOOKoLLLW",
    "..OOKKOOOOOOOOKKoLLWW",
    "..oOKKOOOOOOOOKKoLWWW",
    "...oKK.oooooo.KKoWWW.",
]
FOX_COLORS = {"K": "#2a1a14", "O": "#e2782a", "o": "#b4561c", "L": "#f4a050",
              "W": "#f6ead8", "w": "#d6c4ae", "N": "#141010"}

FIGURE = [
    "..HHH..",
    ".HHHHH.",
    ".HHHHH.",
    "..HHH..",
    ".SSSSS.",
    "SSSSSSS",
    "SSSSSSS",
    "SSSSSSS",
    "SSSSSSS",
]

SUBJECTS = ["house", "cabin", "fox_fence", "fox", "lighthouse", "boat", "tree_figure", "figure", "none",
            "windmill", "bridge", "pier", "tent", "train", "bench", "castle", "sword_stone"]
WATER_SUBJECTS = {"lighthouse", "boat", "bridge", "pier"}


class Scene:
    def __init__(self, seed: int, height: int, mood: str | None = None, subject: str | None = None,
                 season: str = "summer"):
        self.rng = rng = np.random.default_rng(seed)
        self.H = H = height
        self.mood = mood or rng.choice(list(MOODS))
        self.season = season
        self.m = m = self._season_palette(MOODS[self.mood])
        self.subject = subject or rng.choice(SUBJECTS)
        self.water = self.subject in WATER_SUBJECTS or (self.subject in ("none", "figure", "house", "bench") and rng.random() < 0.35)
        self.anims = []  # moving parts of the subject (windmill sails, a train), drawn every frame
        self.tint = np.array(m["tint"], np.float32)
        tall = H > 300
        self.horizon = int(H * (rng.uniform(0.58, 0.64) if tall else rng.uniform(0.52, 0.58)))

        self.sky = self._sky()
        self._sun_moon()
        self._clouds()
        self._stars()
        self.fg = np.zeros((H, W, 4), np.uint8)
        self._land()
        self._subject()
        self._birds()

    # ----------------------------------------------------------------- seasons
    def _season_palette(self, m):
        """Recolour hills and ground for the season, keeping the mood's light (night stays dark and blue)."""
        g = MOODS["golden"]
        L = _lum(rgb(m["ground"][0])) / _lum(rgb(g["ground"][0]))
        hue = np.array(m["tint"], np.float32) / max(m["tint"])
        k = L ** (0.6 if self.season == "winter" else 0.85)  # snow stays bright under the moon
        self._light = np.clip(k * hue, 0, 1.2)
        land = SEASON_LAND.get(self.season)
        if land is None:
            return m
        m = dict(m)
        m["hills"] = [tuple(self.hx(c) for c in cols) for cols in land["hills"]]
        m["ground"] = tuple(self.hx(c) for c in land["ground"])
        return m

    def hx(self, h):
        """A daylight colour relit for this scene's mood, as hex."""
        c = np.clip(rgb(h) * self._light, 0, 255)
        return "#%02x%02x%02x" % tuple(int(v) for v in c)

    def _canopy(self, cols):
        """Tree leaves for the season: pink blossom in spring, reds and golds in autumn, snow in winter."""
        if self.season == "spring" and self.rng.random() < 0.35:
            return tuple(self.hx(c) for c in BLOSSOM)
        if self.season == "autumn":
            return tuple(self.hx(c) for c in AUTUMN_LEAVES[int(self.rng.integers(0, 3))])
        if self.season == "winter":
            return tuple(self.hx(c) for c in SNOW_TREE)
        return cols

    # ----------------------------------------------------------------- sky
    def _sky(self):
        H, m = self.H, self.m
        cols = [rgb(c) for c in m["sky"]]
        n = len(cols) - 1
        y = np.arange(H, dtype=np.float32)[:, None]
        t = np.clip(y / (self.horizon + 6), 0, 1) ** 1.15 * n
        i = np.minimum(t.astype(int), n - 1)
        frac = t - i
        pick = np.where(frac > bayer(H, W), i + 1, i)
        pick = np.minimum(pick, n)
        return np.stack(cols)[pick].astype(np.float32)

    def _sun_moon(self):
        m, rng, H = self.m, self.rng, self.H
        self.sun_x = int(rng.uniform(0.25, 0.75) * W)
        if m["sun"]:
            cy = self.horizon - int(rng.uniform(8, 26))
            self.sun_y = cy
            r = int(rng.uniform(7, 11))
            sun = rgb(m["sun"])
            yy, xx = np.mgrid[0:H, 0:W]
            d = np.hypot(xx - self.sun_x, (yy - cy) * 1.05)
            glow = np.clip(1 - (d - r) / 55, 0, 1) ** 2
            glow = np.where(glow > bayer(H, W) * 0.9 + 0.05, glow, 0)[..., None]
            self.sky = self.sky * (1 - 0.35 * glow) + sun * 0.35 * glow
            self.sky[d <= r] = sun
            self.sky[(d > r) & (d <= r + 1) & (bayer(H, W) > 0.5)] = sun * 0.92
        if m["moon"]:
            cx, cy, r = int(rng.uniform(0.15, 0.85) * W), int(rng.uniform(0.1, 0.25) * H), 6
            yy, xx = np.mgrid[0:H, 0:W]
            d = np.hypot(xx - cx, yy - cy)
            halo = (d > r) & (d < r + 5) & (bayer(H, W) > 0.75)
            self.sky[halo] = self.sky[halo] * 0.8 + rgb("#f4ecd0") * 0.2
            disc = d <= r
            self.sky[disc] = rgb("#f4ecd0")
            self.sky[disc & (np.hypot(xx - cx - 2, yy - cy - 1) < 2)] = rgb("#d8cfb2")
            self.sky[disc & (np.hypot(xx - cx + 2, yy - cy + 3) < 1.5)] = rgb("#d8cfb2")

    def _clouds(self):
        m, rng, H = self.m, self.rng, self.H
        pad = 80
        top, bot = int(H * 0.03), self.horizon + 4
        h, w = bot - top, W + pad
        d = noise(rng, w, h, 70, 26, octaves=5)
        yy = np.linspace(0, 1, h)[:, None]
        centre = rng.uniform(0.35, 0.7)
        weight = np.clip(1 - np.abs(yy - centre) / rng.uniform(0.45, 0.7), 0, 1) ** 0.6
        d = d * (0.55 + 0.45 * weight)
        thr = 1 - m["coverage"] - 0.12
        lx, ly = m["light"]
        k = 3
        s = np.roll(np.roll(d, -int(round(ly * k)), 0), -int(round(lx * k)), 1)
        g = d - s
        b = (bayer(h, w) - 0.5) * 0.06
        tone = np.zeros((h, w), np.uint8)
        mask = d > thr
        tone[mask] = 2
        tone[mask & (g < -0.03 + b)] = 3
        tone[mask & (g > 0.045 + b)] = 1
        tone[mask & (d < thr + 0.025) & (bayer(h, w) > 0.5)] = 0  # ragged edges
        self.cloud_tone, self.cloud_top = tone, top
        self.cloud_cols = [None, rgb(m["cloud"][2]), rgb(m["cloud"][1]), rgb(m["cloud"][0])]
        self.cloud_speed = rng.uniform(1.5, 3.0)  # low-res px per second

    def _stars(self):
        rng, H = self.rng, self.H
        self.stars = []
        if self.m["stars"]:
            n = 90 if self.m["night"] else 35
            for _ in range(n):
                x, y = int(rng.integers(0, W)), int(rng.integers(0, int(self.horizon * 0.75)))
                self.stars.append((x, y, rng.uniform(0.4, 1), rng.uniform(1, 4), rng.uniform(0, 6.3)))

    # ----------------------------------------------------------------- land
    def _ridge(self, base, amp, cell):
        n = noise(self.rng, W, 4, cell, 4, octaves=3)[1]
        return (base - amp * n).astype(int)

    def _fill(self, ridge, cols, haze=0.0, bushy=True, ybottom=None, cell=(7, 5)):
        H, rng = self.H, self.rng
        sky_h = rgb(self.m["sky"][-1])
        c = [rgb(x) * (1 - haze) + sky_h * haze for x in cols]
        base, dark, light = c
        ys = np.arange(H)[:, None]
        mask = ys >= ridge[None, :]
        if ybottom is not None:
            mask &= ys < ybottom
        if bushy:
            tex = noise(rng, W, H, cell[0], cell[1], octaves=2) + (bayer(H, W) - 0.5) * 0.2
        else:
            tex = np.full((H, W), 0.5) + (bayer(H, W) - 0.5) * 0.1
        col = np.where((tex < 0.34)[..., None], dark, np.where((tex > 0.7)[..., None], light, base))
        edge = mask & (ys < ridge[None, :] + 1)
        col = np.where(edge[..., None], light, col)
        self.fg[mask, :3] = col[mask].astype(np.uint8)
        self.fg[mask, 3] = 255

    def _blob(self, cx, cy, r, cols, squash=1.0):
        H = self.H
        base, dark, light = (rgb(x) if isinstance(x, str) else x for x in cols)
        lx, ly = self.m["light"]
        ln = math.hypot(lx, ly) or 1
        lx, ly = -lx / ln * 0 + (-0.6), -0.8  # canopy lit from above-left
        for y in range(int(cy - r * squash) - 1, int(cy + r * squash) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                if not (0 <= x < W and 0 <= y < H):
                    continue
                dx, dy = (x - cx) / r, (y - cy) / (r * squash)
                dist = math.hypot(dx, dy) + self.rng.uniform(-0.12, 0.12)
                if dist > 1:
                    continue
                s = dx * lx + dy * ly + self.rng.uniform(-0.3, 0.3)
                c = light if s > 0.35 else dark if s < -0.3 else base
                self.fg[y, x, :3] = c
                self.fg[y, x, 3] = 255

    def _tree(self, x, yb, r, cols, pine=False):
        trunk = rgb("#3a2a1e") * self.tint
        if pine:
            base, dark, light = (rgb(c) for c in cols)
            h = int(r * 3)
            for i in range(h):
                half = int((i / h) * r) + 0
                y = yb - h + i
                for dx in range(-half, half + 1):
                    if 0 <= x + dx < W and 0 <= y < self.H:
                        self.fg[y, x + dx, :3] = light if dx < -half // 2 else dark if dx > half // 2 else base
                        self.fg[y, x + dx, 3] = 255
            return
        th = max(2, r // 2)
        for y in range(yb - th, yb + 1):
            if 0 <= x < W and 0 <= y < self.H:
                self.fg[y, x, :3] = trunk
                self.fg[y, x, 3] = 255
        self._blob(x, yb - th - r + 1, r, cols)

    def _land(self):
        m, rng, H = self.m, self.rng, self.H
        hz = self.horizon
        hills = m["hills"]
        if self.water:
            self.shore = hz + int((H - hz) * rng.uniform(0.5, 0.68))
            self._fill(self._ridge(hz + 1, rng.uniform(10, 28), 60), hills[0], haze=0.3, bushy=False, ybottom=hz + 1)
            self._fill(self._ridge(hz + 1, rng.uniform(3, 9), 30), hills[1], haze=0.15, ybottom=hz + 1)
            self.ground_y = self._ridge(self.shore, rng.uniform(2, 6), 40)
            self._fill(self.ground_y, m["ground"], cell=(4, 3))
        else:
            self.shore = None
            if self.subject != "train" and rng.random() < 0.35:
                self._peaks(hz, hills[0])
            else:
                self._fill(self._ridge(hz, rng.uniform(14, 30), 70), hills[0], haze=0.35, bushy=False)
            n = len(hills) - 1
            span = int(H * 0.8) - hz
            for i, cols in enumerate(hills[1:]):
                base = hz + int(span * (i + 0.6) / (n + 0.6))
                ridge = self._ridge(base, rng.uniform(8, 20), rng.uniform(40, 80))
                self._fill(ridge, cols, haze=0.25 * (n - i - 1) / n)
                if rng.random() < 0.7:
                    for x in rng.choice(W, size=int(rng.integers(3, 12)), replace=False):
                        r = int(rng.integers(2, 4 + i))
                        if self.season == "winter":
                            self._tree(int(x), int(ridge[x]) + 1, r, tuple(self.hx(c) for c in SNOW_PINE), pine=True)
                        elif rng.random() < 0.8:
                            self._tree(int(x), int(ridge[x]) + 1, r, self._canopy(cols))
                        else:
                            self._tree(int(x), int(ridge[x]) + 1, r, cols, pine=True)
            self.ground_y = self._ridge(int(H * 0.82), rng.uniform(2, 6), 50)
            self._fill(self.ground_y, m["ground"], cell=(4, 3))
        # grass blades and flowers on the ground
        base, dark, light = (rgb(c) for c in m["ground"])
        if self.season == "winter":  # a few dry stalks poking through the snow
            dark = light = rgb(self.hx("#8a7a60"))
        blades = {"winter": 0.3, "monsoon": 3.0, "spring": 2.6}.get(self.season, 2.2)
        for _ in range(int(W * blades)):
            x = int(rng.integers(0, W))
            y0 = int(rng.integers(self.ground_y[x], H))
            h = int(rng.integers(1, 4))
            c = light if rng.random() < 0.5 else dark
            for k in range(h):
                y = y0 - k
                if 0 <= y < H:
                    self.fg[y, x, :3] = c
                    self.fg[y, x, 3] = 255
        if self.season == "autumn":  # fallen leaves
            for _ in range(int(W * 0.5)):
                x = int(rng.integers(0, W))
                y = int(rng.integers(self.ground_y[x] + 1, H))
                self.fg[y, x, :3] = rgb(self.hx(AUTUMN_LEAVES[int(rng.integers(0, 3))][int(rng.integers(0, 3))]))
        flowers = {"spring": 0.7, "summer": 0.25, "monsoon": 0.15, "autumn": 0.05, "winter": 0.0}.get(self.season, 0.25)
        if not m["night"]:
            fl = [rgb(c) * self.tint for c in ("#fff6e0", "#f6d860", "#f2a6c0", "#c8b8f0")]
            for _ in range(int(W * flowers)):
                x = int(rng.integers(0, W))
                y = int(rng.integers(self.ground_y[x] + 2, H))
                self.fg[y, x, :3] = fl[int(rng.integers(0, len(fl)))]

    # ----------------------------------------------------------------- sprites
    def _put(self, y, x, c):
        if 0 <= x < W and 0 <= y < self.H:
            self.fg[y, x, :3] = np.clip(c, 0, 255)
            self.fg[y, x, 3] = 255

    def _rect(self, x0, y0, x1, y1, c):
        x0, x1 = max(x0, 0), min(x1, W)
        y0, y1 = max(y0, 0), min(y1, self.H)
        if x1 > x0 and y1 > y0:
            self.fg[y0:y1, x0:x1, :3] = np.clip(c, 0, 255)
            self.fg[y0:y1, x0:x1, 3] = 255

    def _ascii(self, art, colors, x0, yb, scale=1):
        h = len(art) * scale
        for j, row in enumerate(art):
            for i, ch in enumerate(row):
                if ch in colors:
                    self._rect(x0 + i * scale, yb - h + j * scale, x0 + (i + 1) * scale, yb - h + (j + 1) * scale, colors[ch])

    def _lit(self):
        return self.mood in ("sunset", "dusk", "night") or self.m["night"]

    def _window(self, x, y, w=3, h=3):
        rng = self.rng
        frame = rgb("#2e2426") * self.tint
        if self._lit() and rng.random() < 0.85:
            glow = rgb("#ffcf6a")
            self._rect(x - 1, y - 1, x + w + 1, y + h + 1, frame)
            self._rect(x, y, x + w, y + h, glow)
            self._put(y, x, rgb("#fff0b0"))
        else:
            self._rect(x - 1, y - 1, x + w + 1, y + h + 1, frame)
            self._rect(x, y, x + w, y + h, rgb("#5b7088") * self.tint)
            self._put(y, x, rgb("#a8c0d8") * self.tint)

    def _house(self, x0, yb, small=False):
        rng, t = self.rng, self.tint
        w = int(rng.integers(24, 30)) if small else int(rng.integers(40, 50))
        h = int(rng.integers(12, 15)) if small else int(rng.integers(17, 21))
        wall = rgb("#a0684a" if small else "#ead6c0") * t
        wall_sh = rgb("#7a4a34" if small else "#c4ab98") * t
        roof, roof_hi = rgb("#2a2230") * t, rgb("#4a3c4c") * t
        if self.season == "winter":  # snow on the roof
            roof, roof_hi = rgb(self.hx("#e8eef4")), rgb(self.hx("#a8b4c4"))
        x1, ytop = x0 + w, yb - h
        split = x0 + int(w * 0.68)
        self._rect(x0, ytop, split, yb, wall)
        self._rect(split, ytop, x1, yb, wall_sh)
        rh = int(h * (0.9 if small else 0.7))
        for i in range(rh):
            l, r = x0 - 2 + i, x1 + 2 - i
            if l >= r:
                break
            self._rect(l, ytop - 1 - i, r, ytop - i, roof_hi if i == 0 else roof)
        self._rect(x1 - 8, ytop - rh, x1 - 5, ytop - rh + 5, rgb("#5a3a30") * t)
        if small:
            self._window(x0 + 4, ytop + 3)
            self._rect(x0 + w // 2 + 1, yb - 6, x0 + w // 2 + 4, yb, rgb("#3a2418") * t)
        else:
            for row in (ytop + 3, ytop + 9):
                for cx in range(x0 + 3, split - 3, 6):
                    if row > ytop + 6 and abs(cx - (x0 + split) // 2) < 3:
                        continue
                    self._window(cx, row)
                for cx in range(split + 3, x1 - 3, 6):
                    self._window(cx, row)
            dx = (x0 + split) // 2 - 1
            self._rect(dx, yb - 6, dx + 4, yb, rgb("#3a2a22") * t)
        return w

    def _lighthouse(self, x, yb):
        t = self.tint
        rock, rock_d = rgb("#4a4650") * t, rgb("#33303a") * t
        for i in range(8):
            self._rect(x - 10 + i // 2, yb - 8 + i, x + 14 - i // 2, yb - 7 + i, rock if i < 4 else rock_d)
        base = yb - 8
        hgt = 42
        for i in range(hgt):
            half = 4 - (i * 2) // hgt
            stripe = (i // 7) % 2 == 0
            c = rgb("#f2ece4") if stripe else rgb("#c23a34")
            y = base - i
            self._rect(x - half, y, x + half + 1, y + 1, c * t)
            self._put(y, x + half, c * t * 0.75)
        top = base - hgt
        self._rect(x - 4, top - 1, x + 5, top, rgb("#22202a") * t)
        lamp = rgb("#ffe28a") if self._lit() else rgb("#b8d0e0") * t
        self._rect(x - 2, top - 5, x + 3, top - 1, lamp)
        for k in range(3):
            self._rect(x - 2 + k, top - 6 - k, x + 3 - k, top - 5 - k, rgb("#22202a") * t)
        self.beam = (x, top - 3) if self._lit() else None

    def _boat(self, x, y):
        t = self.tint
        hull = rgb("#4a2e22") * t
        for i in range(3):
            self._rect(x + i, y + i, x + 16 - i, y + i + 1, hull)
        self._rect(x + 7, y - 13, x + 8, y, rgb("#3a2a20") * t)
        sail = rgb("#efe4d0") * t
        for i in range(11):
            self._rect(x + 8, y - 12 + i, x + 9 + int(i * 0.6), y - 11 + i, sail)

    def _fence(self, x_post, top):
        t = self.tint
        wood, wood_d, wood_l = rgb("#7a5634") * t, rgb("#54381f") * t, rgb("#9a7248") * t
        H = self.H
        # foreground post
        self._rect(x_post, top, x_post + 8, H, wood)
        self._rect(x_post + 6, top, x_post + 8, H, wood_d)
        self._rect(x_post, top, x_post + 2, H, wood_l)
        for y in range(top + 4, H, 9):
            self._put(y, x_post + 4, wood_d)
        # receding posts and wires toward the right
        gy = int(np.median(self.ground_y))
        far_x, far_y = W + 10, gy - 22
        pts = []
        for k in range(1, 6):
            f = k / 6
            px = int(x_post + 8 + (far_x - x_post) * f ** 0.8)
            py = int(top + (far_y - top) * f ** 0.8)
            ph = int((H - top) * (1 - f) * 0.45) + 4
            self._rect(px, py, px + max(1, int(4 * (1 - f)) + 1), py + ph, wood_d)
            pts.append((px, py))
        wire = rgb("#3a3a3a") * t
        for off in (6, 16):
            prev = (x_post + 8, top + off)
            for k, (px, py) in enumerate(pts):
                o = int(off * (1 - (k + 1) / 6))
                x0, y0 = prev
                x1, y1 = px, py + o
                for s in range(max(1, x1 - x0)):
                    f = s / max(1, x1 - x0)
                    sag = math.sin(f * math.pi) * 2
                    self._put(int(y0 + (y1 - y0) * f + sag), x0 + s, wire)
                prev = (x1, y1)

    def _subject(self):
        rng, H, s = self.rng, self.H, self.subject
        self.beam = None
        fox_cols = {k: rgb(v) * self.tint for k, v in FOX_COLORS.items()}
        side = rng.choice([0.2, 0.5, 0.7])
        x = int(W * side)
        gy = int(self.ground_y[min(max(x, 0), W - 1)])
        self.focus = (x, gy) if s != "none" else (W // 2, self.horizon)
        if s == "house":
            self._house(max(4, min(x - 22, W - 56)), gy + 10)
        elif s == "cabin":
            self._house(max(4, min(x - 12, W - 34)), gy + 8, small=True)
        elif s == "fox":
            self._ascii(FOX, fox_cols, max(2, min(x - 10, W - 24)), gy + 14)
        elif s == "fox_fence":
            top = int(H * 0.66)
            post_x = int(W * rng.uniform(0.3, 0.45))
            self._fence(post_x, top)
            self._ascii(FOX, fox_cols, post_x - 6, top + 1)
        elif s == "lighthouse":
            lx = int(W * rng.choice([0.2, 0.78]))
            self.focus = (lx, self.horizon - 20)
            self._lighthouse(lx, self.horizon + 6)
        elif s == "boat":
            bx_, by_ = int(W * rng.uniform(0.2, 0.65)), self.horizon + int((self.shore - self.horizon) * 0.5)
            self._boat(bx_, by_)
            self.focus = (bx_ + 8, by_)
        elif s in ("tree_figure", "figure"):
            hill = tuple(rgb(c) * 1.25 for c in self.m["hills"][-2])
            if s == "tree_figure":
                tx = x + 14
                tx = min(tx, W - 24)
                tb = int(self.ground_y[min(tx, W - 1)]) + 12
                self._rect(tx - 2, tb - 34, tx + 2, tb + 1, rgb("#4a3424") * self.tint)
                hill = self._canopy(hill)
                for dx, dy, r in ((0, -44, 17), (-14, -36, 12), (14, -38, 12), (-6, -56, 11), (8, -54, 11)):
                    self._blob(tx + dx, tb + dy, r, hill)
            fig = {"H": rgb("#2a2024") * self.tint, "S": rgb(rng.choice(["#6a4a7a", "#3f5f8a", "#8a4a3a"])) * self.tint}
            self._ascii(FIGURE, fig, max(2, min(x - 7, W - 16)), gy + 12, scale=2)
        elif s == "windmill":
            self._windmill(max(12, min(x, W - 30)), gy + 10)
        elif s == "bridge":
            self._bridge()
        elif s == "pier":
            self._pier()
        elif s == "tent":
            self._tent(max(18, min(x, W - 20)), gy + 10)
        elif s == "train":
            self._train()
        elif s == "bench":
            self._bench(max(20, min(x, W - 40)), gy + 12)
        elif s == "castle":
            self._castle(int(W * rng.uniform(0.3, 0.7)), self.horizon + int(rng.integers(6, 14)))
        elif s == "sword_stone":
            self._sword_stone(max(20, min(x, W - 20)), gy + 14)

    # ----------------------------------------------------------------- newer scenes
    def _peaks(self, hz, cols):
        """Far mountains with snowy tops instead of soft hills."""
        rng = self.rng
        ridge = self._ridge(hz + 2, rng.uniform(38, 62), rng.uniform(16, 30))
        self._fill(ridge, cols, haze=0.35, bushy=False)
        if self.season == "winter" or rng.random() < 0.6:
            snow = rgb(self.m["sky"][-1]) * 0.35 + rgb(self.hx("#f6f8fb")) * 0.65
            line = hz - rng.uniform(18, 30)
            for x in range(W):
                top = int(ridge[x])
                if top < line:
                    depth = int((line - top) * 0.6) + int(rng.integers(0, 2))
                    self.fg[top:top + depth, x, :3] = snow.astype(np.uint8)

    @staticmethod
    def _px(f, x, y, col, a=1.0):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < f.shape[1] and 0 <= y < f.shape[0]:
            f[y, x] = f[y, x] * (1 - a) + col * a

    def _windmill(self, x, yb):
        rng, t = self.rng, self.tint
        body, body_d = rgb("#e8dcc8") * t, rgb("#b0a088") * t
        h = 36
        for i in range(h):
            half = 7 - (i * 3) // h
            self._rect(x - half, yb - i, x + 1, yb - i + 1, body)
            self._rect(x + 1, yb - i, x + half + 1, yb - i + 1, body_d)
        top = yb - h
        cap = rgb(self.hx("#eef2f6")) if self.season == "winter" else rgb("#6a3a2a") * t
        for i in range(6):
            self._rect(x - 5 + i, top - i, x + 6 - i, top - i + 1, cap)
        self._rect(x - 1, yb - 7, x + 2, yb, rgb("#3a2a20") * t)
        self._window(x - 1, yb - 24, 2, 3)
        hub = (x, top - 3)
        spin, ph = rng.uniform(0.5, 0.9) * rng.choice([-1, 1]), rng.uniform(0, 6.3)
        arm, sail, dark = rgb("#4a3424") * t, rgb("#efe6d6") * t, rgb("#2a2020") * t
        self.focus = (x, top)

        def draw(f, tt):
            a0 = ph + tt * spin
            for k in range(4):
                a = a0 + k * math.pi / 2
                ca, sa = math.cos(a), math.sin(a)
                for r in range(2, 23):
                    px, py = hub[0] + ca * r, hub[1] + sa * r
                    self._px(f, px, py, arm)
                    if r > 6:
                        for w in (1, 2, 3, 4):
                            self._px(f, px - sa * w, py + ca * w, sail if (r + w) % 3 else arm, 0.9)
            self._px(f, hub[0], hub[1], dark)
        self.anims.append(draw)

    def _bridge(self):
        """An old stone arch bridge across the river."""
        rng, t = self.rng, self.tint
        hz, sh = self.horizon, self.shore
        dy = hz + int((sh - hz) * rng.uniform(0.22, 0.38))
        if rng.random() < 0.5:
            x0, x1 = -4, int(W * rng.uniform(0.62, 0.95))
        else:
            x0, x1 = int(W * rng.uniform(0.05, 0.38)), W + 4
        stone, stone_d, stone_l = rgb("#8a8078") * t, rgb("#5e564f") * t, rgb("#aaa096") * t
        depth, span = 11, 30
        for y in range(dy - 5, dy + depth):
            for x in range(max(0, x0), min(W, x1)):
                if y >= dy:
                    cx = x0 + span // 2 + ((x - x0) // span) * span
                    u = (x - cx) / (span * 0.42)
                    if abs(u) < 1 and y > dy + depth - 1 - (depth - 3) * math.sqrt(1 - u * u):
                        continue  # under an arch: water shows through
                if y < dy - 3:
                    if (x // 3) % 4 == 3:
                        continue  # gaps in the parapet
                    c = stone_l
                elif y == dy - 3:
                    c = stone_l
                else:
                    c = stone_d if (x + 2 * (y // 3)) % 7 == 0 or y % 3 == 0 else stone
                self._put(y, x, c)
        if self.season == "winter":
            self._rect(max(0, x0), dy - 6, min(W, x1), dy - 5, rgb(self.hx("#f4f7fa")))
        self.focus = ((max(0, x0) + min(W, x1)) // 2, dy)

    def _pier(self):
        """A wooden jetty running out from the bank into the water."""
        rng, t = self.rng, self.tint
        hz, sh = self.horizon, self.shore
        cx0 = int(W * rng.uniform(0.35, 0.65))
        y0, y1 = self.H - 1, hz + int((sh - hz) * rng.uniform(0.25, 0.45))
        wood, wood_d, wood_l = rgb("#8a6440") * t, rgb("#5a3e26") * t, rgb("#a87c50") * t
        if self.season == "winter":
            wood, wood_l = rgb(self.hx("#e4eaf0")), rgb(self.hx("#f6f9fb"))
        drift = rng.uniform(-0.25, 0.25)
        for y in range(y1, y0 + 1):
            f = (y - y1) / max(1, y0 - y1)
            half = 3 + f * 16
            cx = cx0 + drift * (y0 - y)
            c = wood_l if int(f * 40) % 2 == 0 else wood
            self._rect(int(cx - half), y, int(cx + half) + 1, y + 1, c)
            self._put(y, int(cx - half), wood_d)
            self._put(y, int(cx + half), wood_d)
            if y < sh + 4 and int(f * 30) % 5 == 0:  # posts down into the water
                for px in (int(cx - half), int(cx + half)):
                    self._rect(px, y + 1, px + 1, y + 2 + int(1 + f * 4), wood_d)
        ex = int(cx0 + drift * (y0 - y1))
        self._rect(ex + 3, y1 - 7, ex + 4, y1, wood_d)  # mooring post with a lantern
        lamp = rgb("#ffd070") if self._lit() else rgb("#a8b8c8") * t
        self._rect(ex + 2, y1 - 10, ex + 5, y1 - 7, lamp)
        self.focus = (ex, y1)

    def _tent(self, x, yb):
        rng, t = self.rng, self.tint
        col = rgb(str(rng.choice(["#d8743a", "#5a8a4a", "#3f6a9a", "#c8a040"])))
        lit, shade = col * t, col * t * 0.68
        h = 18
        for i in range(h):
            half = (i * 15) // h
            y = yb - h + i
            self._rect(x - half, y, x, y + 1, lit)
            self._rect(x, y, x + half + 1, y + 1, shade)
            if i > h // 3:
                d = (i - h // 3) * 5 // h
                glow = rgb("#ffc860") if self._lit() else rgb("#2a2024") * t
                self._rect(x - d, y, x + d + 1, y + 1, glow)
        if self.season == "winter":
            for i in range(4):
                self._rect(x - i * 15 // h, yb - h + i, x + i * 15 // h + 1, yb - h + i + 1, rgb(self.hx("#f4f7fa")))
        self._rect(x, yb - h - 3, x + 1, yb - h, rgb("#3a2a20") * t)
        self.focus = (x, yb - h)

    def _train(self):
        """A little train crossing the far hills, with smoke (lit windows at night)."""
        rng, t = self.rng, self.tint
        yt = self.horizon + int(rng.integers(6, 14))
        self._rect(0, yt + 1, W, yt + 3, rgb(self.m["hills"][1][1]) * 0.8)  # embankment
        self._rect(0, yt, W, yt + 1, rgb("#2a2428") * t)
        body = rgb(str(rng.choice(["#8a2a2a", "#2a4a6a", "#3a5a3a", "#6a4a2a"]))) * t
        roof, win = body * 0.55, (rgb("#ffd890") if self._lit() else rgb("#b8d0e0") * t)
        smoke = rgb("#e8e4e0") * t
        cars = int(rng.integers(4, 7))
        d = 1 if rng.random() < 0.5 else -1
        speed = rng.uniform(13, 19)
        start = -8 if d > 0 else W + 8
        self.focus = (W // 2, yt)

        def head(tt):
            return start + d * speed * tt

        def draw(f, tt):
            hx = head(tt)
            for k in range(cars + 1):
                x_end = hx - d * k * 12  # each car 11 px with a 1 px gap
                xa, xb = sorted((x_end, x_end - d * 11))
                for x in range(int(xa), int(xb)):
                    if not 0 <= x < W:
                        continue
                    for y in range(yt - 6, yt):
                        c = roof if y == yt - 6 else body
                        if k and y in (yt - 4, yt - 3) and (x - int(xa)) % 3 == 1:
                            c = win
                        f[y, x] = c
            cx = hx - d * 3
            for p in range(9):  # smoke puffs drift up and fade
                age = ((tt * 2.2 + p) % 9) / 2.2
                px = head(tt - age) - d * 3 - d * age * 2
                py = yt - 8 - age * 5
                r = 1 + age * 0.5
                a = max(0.0, 0.75 - age / 5.5)
                for oy in range(-int(r), int(r) + 1):
                    for ox in range(-int(r), int(r) + 1):
                        if ox * ox + oy * oy <= r * r:
                            self._px(f, px + ox, py + oy, smoke, a)
            self._px(f, cx, yt - 7, roof)
        self.anims.append(draw)

    def _castle(self, cx, yb):
        """A castle on the far hills: curtain wall, towers, a keep, flags in the wind, lit windows at night."""
        rng, t = self.rng, self.tint
        stone, stone_d = rgb("#9a94a4") * t, rgb("#6a6476") * t
        roof = rgb(self.hx("#eef2f6")) if self.season == "winter" else rgb(str(rng.choice(["#5a2a3a", "#2a3a5a", "#3a3046"]))) * t
        haze = rgb(self.m["sky"][-1])
        stone, stone_d = stone * 0.8 + haze * 0.2, stone_d * 0.8 + haze * 0.2

        def block(x0, x1, top, bot, merlons=True):
            self._rect(x0, top, x1, bot, stone)
            self._rect(x1 - max(1, (x1 - x0) // 3), top, x1, bot, stone_d)
            if merlons:
                for mx in range(x0, x1, 3):
                    self._rect(mx, top - 2, mx + 2, top, stone)

        def window(x, y):
            if self._lit() and rng.random() < 0.7:
                self._rect(x, y, x + 1, y + 2, rgb("#ffcf6a"))
            else:
                self._rect(x, y, x + 1, y + 2, rgb("#2a2430") * t)

        w = int(rng.integers(44, 62))
        x0, x1 = cx - w // 2, cx + w // 2
        block(x0, x1, yb - 12, yb)
        self._rect(cx - 3, yb - 7, cx + 3, yb, rgb("#1e1a22") * t)  # gate
        self._rect(cx - 2, yb - 8, cx + 2, yb - 7, rgb("#1e1a22") * t)
        kw = int(rng.integers(12, 18))
        block(cx - kw // 2, cx + kw // 2, yb - 30, yb - 12)
        for k in range(3):
            window(cx - kw // 2 + 3 + k * 4, yb - 24)
        self.flags = []
        for tx in (x0 - 2, x1 - 7):
            th = int(rng.integers(22, 30))
            block(tx, tx + 9, yb - th, yb, merlons=False)
            for k in range(6):  # pointed roof
                self._rect(tx - 1 + k, yb - th - k, tx + 10 - k, yb - th - k + 1, roof)
            window(tx + 4, yb - th + 6)
            self._rect(tx + 4, yb - th - 11, tx + 5, yb - th - 5, rgb("#2a2024") * t)
            self.flags.append((tx + 5, yb - th - 11))
        self._rect(cx, yb - 40, cx + 1, yb - 30, rgb("#2a2024") * t)
        self.flags.append((cx + 1, yb - 40))
        flag = rgb(str(rng.choice(["#c0302a", "#e0c040", "#2a5ac0"])))
        self.focus = (cx, yb - 20)

        def draw(f, tt):
            for k, (fx, fy) in enumerate(self.flags):
                for i in range(5):
                    for j in range(3):
                        wave = math.sin(tt * 6 + i * 0.9 + k) * (i / 5) * 1.2
                        self._px(f, fx + i, fy + j + wave, flag * (0.85 if j == 2 else 1))
        self.anims.append(draw)

    def _sword_stone(self, x, gy):
        """A sword stuck in a stone, with light running down the blade."""
        t = self.tint
        rock, rock_d, rock_l = rgb("#7a7680") * t, rgb("#54505c") * t, rgb("#9a96a2") * t
        for k in range(12):
            half = 9 + k * 0.9 - (3 - k) * 0.8 if k < 3 else 9 + k * 0.9
            self._rect(int(x - half), gy - 12 + k, int(x + half), gy - 11 + k, rock if k < 6 else rock_d)
        self._rect(x - 8, gy - 12, x + 6, gy - 11, rock_l)
        if self.season == "winter":
            self._rect(x - 9, gy - 13, x + 9, gy - 11, rgb(self.hx("#f4f7fa")))
        self._rect(x - 1, gy - 36, x + 1, gy - 12, rgb("#d8dce8"))
        self._rect(x, gy - 36, x + 1, gy - 12, rgb("#a8acb8"))
        for k in range(6):  # guard swept down in a V, so it never reads as a cross
            self._rect(x - 1 - k, gy - 38 + k // 2, x - k, gy - 36 + k // 2, rgb("#c8a040"))
            self._rect(x + k, gy - 38 + k // 2, x + 1 + k, gy - 36 + k // 2, rgb("#c8a040"))
        self._rect(x - 1, gy - 44, x + 1, gy - 38, rgb("#5a3a22"))
        self._rect(x - 2, gy - 46, x + 2, gy - 44, rgb("#d8b040"))
        self.focus = (x, gy - 24)

        def draw(f, tt):
            gy0 = gy - 36 + ((tt * 0.45) % 1.6) * 24
            for j in range(-2, 3):
                if gy0 + j < gy - 12:
                    self._px(f, x, gy0 + j, np.array([255, 255, 255], np.float32), 0.9 - abs(j) * 0.3)
        self.anims.append(draw)

    def _bench(self, x, gy):
        """An empty park bench under a big tree."""
        t = self.tint
        tx = min(x + 12, W - 20)
        self._rect(tx - 2, gy - 34, tx + 2, gy + 1, rgb("#4a3424") * t)
        crown = self._canopy(tuple(rgb(c) * 1.2 for c in self.m["hills"][-2]))
        for dx, dy, r in ((0, -44, 17), (-14, -36, 12), (14, -38, 12), (-6, -56, 11), (8, -54, 11)):
            self._blob(tx + dx, gy + dy, r, crown)
        wood, iron = rgb("#7a5234") * t, rgb("#2a2428") * t
        bx = x - 14
        self._rect(bx, gy - 7, bx + 24, gy - 5, wood)
        self._rect(bx, gy - 13, bx + 24, gy - 11, wood)
        self._rect(bx + 1, gy - 11, bx + 2, gy - 7, iron)
        self._rect(bx + 22, gy - 11, bx + 23, gy - 7, iron)
        for lx in (bx + 2, bx + 21):
            self._rect(lx, gy - 5, lx + 1, gy, iron)
        if self.season == "winter":
            self._rect(bx, gy - 8, bx + 24, gy - 7, rgb(self.hx("#f4f7fa")))
            self._rect(bx, gy - 14, bx + 24, gy - 13, rgb(self.hx("#f4f7fa")))
        self.focus = (bx + 12, gy - 10)

    def _birds(self):
        rng = self.rng
        self.birds = []
        if not self.m["night"] and rng.random() < 0.6:
            n = int(rng.integers(2, 6))
            bx, by = rng.uniform(-40, W * 0.5), rng.uniform(self.H * 0.12, self.horizon * 0.7)
            for _ in range(n):
                self.birds.append((bx + rng.uniform(-14, 14), by + rng.uniform(-8, 8), rng.uniform(5, 8), rng.uniform(0, 6.3)))

    # ----------------------------------------------------------------- render
    def render(self, t: float = 0.0) -> np.ndarray:
        H = self.H
        f = self.sky.copy()
        for x, y, b, sp, ph in self.stars:
            v = b * (0.55 + 0.45 * math.sin(t * sp + ph))
            f[y, x] = f[y, x] * (1 - v) + np.array([250, 246, 230]) * v
        off = int(self.cloud_speed * t) % 80
        tone = self.cloud_tone[:, off:off + W]
        reg = f[self.cloud_top:self.cloud_top + tone.shape[0]]
        for k in (1, 2, 3):
            reg[tone == k] = self.cloud_cols[k]
        if self.shore is not None:
            hz = self.horizon
            water = rgb(self.m["water"])
            for y in range(hz, min(self.shore + 8, H)):
                src = max(0, 2 * hz - y)
                f[y] = f[src] * 0.55 + water * 0.45
            rng = np.random.default_rng(int(t * 4))
            hl = rgb(self.m["sun"] or self.m["cloud"][0])
            for _ in range(40):
                y = int(rng.integers(hz + 1, self.shore + 4))
                near = abs(rng.normal(self.sun_x, 30))
                x = int(np.clip(near, 0, W - 6))
                ln = int(rng.integers(2, 6))
                if y < H:
                    f[y, x:x + ln] = f[y, x:x + ln] * 0.5 + hl * 0.5
        a = self.fg[..., 3:4] / 255.0
        f = f * (1 - a) + self.fg[..., :3] * a
        if self.beam and int(t * 2) % 4 != 3:
            bx, by = self.beam
            dirn = -1 if bx > W / 2 else 1
            for i in range(1, 60):
                spread = i // 6
                x = bx + dirn * i
                if 0 <= x < W:
                    for y in range(by - spread, by + spread + 1):
                        if 0 <= y < H and bayer(4, 4)[y % 4, x % 4] > 0.35 + i / 120:
                            f[y, x] = f[y, x] * 0.7 + rgb("#ffe7a0") * 0.3
        for fn in self.anims:
            fn(f, t)
        for bx, by, sp, ph in self.birds:
            x = int(bx + sp * t)
            y = int(by + math.sin(t * 1.3 + ph) * 2)
            flap = int(t * 6 + ph) % 2
            col = rgb("#2a2430") * self.tint
            for dx, dy in ((-2, -flap), (-1, 0), (0, 1), (1, 0), (2, -flap)):
                if 0 <= x + dx < W and 0 <= y + dy < H:
                    f[y + dy, x + dx] = col
        return np.clip(f, 0, 255).astype(np.uint8)


def upscale(low: np.ndarray) -> np.ndarray:
    return np.repeat(np.repeat(low, SCALE, 0), SCALE, 1)
