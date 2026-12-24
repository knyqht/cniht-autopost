"""How the land is painted (a mixin for art.Scene, same pixel size and palettes as everything else):
hills lit from one side with mist at their feet, woods of small trees, mountains with snow and shadow, water that
mirrors the land, and a foreground of grass, flowers, stones and bushes that move in the wind.

And the richer places: a waterfall, ruins, a great old tree hung with lanterns, a flower field, a village,
paper lanterns rising over a lake.
"""
from __future__ import annotations

import math

import numpy as np

from .pixels import W, bayer, noise, rgb, shift

AUTUMN_LEAVES = [("#d8803a", "#b05e26", "#f0a050"), ("#c0402a", "#902e1e", "#e0603a"), ("#e0b030", "#b08420", "#f4d060")]
BLOSSOM = ("#f0b0c8", "#cf86a2", "#ffdce8")
SNOW_PINE = ("#3c6650", "#284a3a", "#eef4f8")
SNOW_TREE = ("#e8eef4", "#c4d0dc", "#ffffff")
FLOWERS = [("#f6f0e0", "#f2c84a"), ("#e8483c", "#3a1a1c"), ("#a888e8", "#f0e0a0"), ("#f2a6c0", "#fff0c0"),
           ("#f6d040", "#a86a20"), ("#6c9cf0", "#fff4d0")]
FIELDS = {"lavender": ["#8a68d0", "#a888e8"], "tulips": ["#e04848", "#f0c040", "#f088a8", "#f4ece0", "#c050b0"],
          "sunflowers": ["#f0b828", "#f8d850"], "poppies": ["#e03c30", "#f06048"]}


def ramp5(base, dark, light):
    return np.stack([dark * 0.82, dark, (dark + base) / 2, base, (base + light) / 2, light])


class Nature:
    # ------------------------------------------------------------ land
    def _ridge(self, base, amp, cell):
        n = noise(self.rng, W, 4, cell, 4, octaves=3)[1]
        return (base - amp * n).astype(int)

    @property
    def side(self):
        """Where the light comes from: 1 right, -1 left."""
        return 1 if self.m["sun"] and self.sun_x > W / 2 else -1

    def _paint(self, mask, col):
        self.fg[mask, :3] = np.clip(col[mask], 0, 255).astype(np.uint8)
        self.fg[mask, 3] = 255

    def _fill(self, ridge, cols, haze=0.0, bushy=True, ybottom=None, foot=0.0, cell=(40, 15)):
        """A hill below its ridge: folds lit from the side, a bright crest, and mist (foot) gathering lower down."""
        H, rng, s = self.H, self.rng, self.side
        mist = rgb(self.m["sky"][-1])
        base, dark, light = (rgb(x) * (1 - haze) + mist * haze for x in cols)
        d = np.arange(H)[:, None] - ridge[None, :]
        mask = d >= 0
        if ybottom is not None:
            mask &= np.arange(H)[:, None] < ybottom
        b = bayer(H, W)
        n = noise(rng, W, H, *cell, octaves=4)[np.clip(d, 0, H - 1), np.arange(W)[None, :]]  # folds follow the ridge
        g = n - shift(n, -3 * s) + (shift(n, 0, 2) - n) * 0.5
        v = 0.5 + g * 2.0 + 0.28 * np.exp(-np.maximum(d, 0) / 7.0) - 0.12 * np.clip(d / 70, 0, 1) + (b - 0.5) * 0.2
        if bushy:
            v = v + (noise(rng, W, H, 4, 3, octaves=2) - 0.5) * 0.26
        col = ramp5(base, dark, light)[np.clip((v * 6).astype(int), 0, 5)]
        if foot:
            a = np.floor(foot * np.clip((d - 6) / 55, 0, 1) ** 1.2 * 6 + b) / 6
            col = col * (1 - a[..., None]) + mist * a[..., None]
        self._paint(mask, col)

    def _sprites(self, cols, size, pine, haze=0.0):
        """A handful of small trees to scatter, as (colour, mask) pictures standing on their bottom row."""
        rng, s = self.rng, self.side
        mist = rgb(self.m["sky"][-1])
        base, dark, light = ((rgb(c) if isinstance(c, str) else c) * (1 - haze) + mist * haze for c in cols)
        tones = np.stack([dark * 0.72, dark, base, light])
        trunk = rgb("#4a3628") * self.tint * (1 - haze) + mist * haze
        out = []
        for _ in range(5):
            r = max(size * rng.uniform(0.75, 1.25), 1.2)
            if pine:
                h, half = int(r * 3.4) + 2, int(r * 1.05) + 1
                yy, xx = np.mgrid[0:h, -half:half + 1].astype(np.float32)
                u = yy / h
                tier = (u * max(2, min(5, int(r)))) % 1
                w = (0.18 + 0.82 * u) * (0.62 + 0.38 * tier) * half
                m = np.abs(xx) <= w + 0.2
                q = 1.6 + s * xx / (half + 0.1) * 1.3 - (tier - 0.4) * 1.1 + rng.uniform(-0.5, 0.5, m.shape)
                m[-1] = np.abs(xx[-1]) < 0.6
                col = tones[np.clip(q.astype(int), 0, 3)]
                col[-1] = trunk
            else:
                th = max(1, int(r * 0.7))
                R = int(r * 1.35) + 1
                h = 2 * R + th
                yy, xx = np.mgrid[0:h, -R:R + 1].astype(np.float32)
                cy = R
                dist = np.full(xx.shape, 9.0)
                for _ in range(4 if r > 2 else 1):
                    ox, oy = (rng.uniform(-0.5, 0.5) * r, rng.uniform(-0.35, 0.3) * r) if r > 2 else (0, 0)
                    dist = np.minimum(dist, np.hypot(xx - ox, (yy - cy - oy) * 1.1) / (r * 0.82))
                m = dist + rng.uniform(-0.1, 0.1, dist.shape) < 1
                q = 1.75 + (s * xx * 0.6 - (yy - cy) * 0.95) / r * 1.1 + rng.uniform(-0.6, 0.6, m.shape)
                col = tones[np.clip(q.astype(int), 0, 3)]
                tm = (np.abs(xx) <= (0.6 if r < 5 else 1.2)) & (yy > cy) & ~m
                col[tm] = trunk
                m |= tm
            out.append((col, m))
        return out

    def _paste(self, col, m, x, yb):
        h, w = m.shape
        x0, y0 = int(x) - w // 2, int(yb) - h + 1
        X0, X1, Y0, Y1 = max(x0, 0), min(x0 + w, W), max(y0, 0), min(y0 + h, self.H)
        if X1 <= X0 or Y1 <= Y0:
            return
        s = (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))
        self.fg[Y0:Y1, X0:X1, :3][m[s]] = np.clip(col[s][m[s]], 0, 255)
        self.fg[Y0:Y1, X0:X1, 3][m[s]] = 255

    def _forest(self, ridge, cols, size, count, depth, haze=0.0, below=None):
        """Woods in clumps down from a ridge, small at the crest and larger lower down."""
        rng = self.rng
        if self.season == "winter":
            kinds = [self._sprites([self.hx(c) for c in SNOW_PINE], size, True, haze)] * 2 + \
                    [self._sprites([self.hx(c) for c in SNOW_TREE], size * 0.8, False, haze)]
        elif self.season == "autumn":
            kinds = [self._sprites([self.hx(c) for c in leaf], size, False, haze) for leaf in AUTUMN_LEAVES] + \
                    [self._sprites([rgb(c) * 0.8 for c in cols], size, True, haze)]
        else:
            leaf = [rgb(c) * 0.86 for c in cols]
            kinds = [self._sprites(leaf, size, False, haze), self._sprites([c * 0.86 for c in leaf], size, True, haze)]
            if rng.random() < 0.5:
                kinds.append(self._sprites([np.minimum(c * np.array([1.12, 1.04, 0.8]), 255) for c in leaf], size, False, haze))
            if self.season == "spring":
                kinds.append(self._sprites([self.hx(c) for c in BLOSSOM], size, False, haze))
        clump = noise(rng, W, depth + 2, 34, 12, octaves=2)
        mix = noise(rng, W, depth + 2, 46, 20, octaves=1)
        pts = [(int(rng.integers(0, W)), int(rng.random() ** 1.5 * depth)) for _ in range(count * 3)]
        pts = sorted((p for p in pts if clump[p[1], p[0]] > 0.52), key=lambda p: p[1])[:count * 2]
        for x, dy in pts:
            y = int(ridge[x]) + 1 + dy
            if below is None or y < below:
                k = min(int((mix[dy, x] * 1.5 - 0.25 + rng.uniform(-0.2, 0.2)) * len(kinds)), len(kinds) - 1)
                self._paste(*kinds[max(k, 0)][int(rng.integers(0, 5))], x, y)

    def _peaks(self, hz, cols, haze=0.28):
        """Far mountains: sharp ridges, one side in the light, snow lying down their gullies."""
        rng, H, s = self.rng, self.H, self.side
        a, c = noise(rng, W, 4, rng.uniform(44, 70), 4, 3)[1], noise(rng, W, 4, 15, 4, 3)[1]
        prof = 0.74 * (1 - np.abs(2 * a - 1)) ** 1.1 + 0.26 * c
        ridge = (hz - 6 - rng.uniform(46, 74) * prof).astype(int)
        d = np.arange(H)[:, None] - ridge[None, :]
        mask, b = d >= 0, bayer(H, W)
        n = noise(rng, W, H, 15, 34, octaves=4)
        gx = np.gradient(np.convolve(np.pad(ridge.astype(np.float32), 3, "edge"), np.ones(7) / 7, "valid"))
        v = 0.48 + 0.3 * np.tanh(s * gx)[None, :] * np.exp(-np.maximum(d, 0) / 40) + (n - shift(n, -3 * s)) * 2.4 + (b - 0.5) * 0.14
        mist = rgb(self.m["sky"][-1])
        rock = ramp5(*(rgb(x) * (1 - haze) + mist * haze for x in cols))
        col = rock[np.clip((v * 6).astype(int), 0, 5)]
        if self.season == "winter" or rng.random() < 0.75:
            lit, shade = rgb(self.hx("#f8fafd")), rgb(self.hx("#a8b8d4"))
            snow = np.stack([shade * 0.9, shade, shade * 0.6 + lit * 0.4, lit * 0.85 + shade * 0.15, lit, lit]) * 0.86 + mist * 0.14
            line = hz - (6 if self.season == "winter" else rng.uniform(20, 34))
            cap = (line - np.arange(H))[:, None] + (n - 0.5) * 34 > 0
            col = np.where(cap[..., None], snow[np.clip((v * 6).astype(int), 0, 5)], col)
        f = np.floor(0.5 * np.clip((d - 14) / 60, 0, 1) * 6 + b) / 6
        self._paint(mask, col * (1 - f[..., None]) + mist * f[..., None])

    def _land(self):
        m, rng, H = self.m, self.rng, self.H
        hz, hills = self.horizon, m["hills"]
        if self.water:
            self.shore = hz + int((H - hz) * rng.uniform(0.5, 0.68))
            if rng.random() < 0.5:
                self._peaks(hz, hills[0])
            else:
                self._fill(self._ridge(hz + 1, rng.uniform(14, 34), 60), hills[0], haze=0.3, bushy=False, foot=0.35)
            far = self._ridge(hz + 1, rng.uniform(5, 13), 34)
            self._fill(far, hills[1], haze=0.16, foot=0.2)
            self._forest(far, hills[1], 1.9, 90, 12, haze=0.16, below=hz + 1)
            self.fg[hz + 1:, :, 3] = 0
            self.ground_y = self._ridge(self.shore, rng.uniform(2, 6), 40)
        else:
            self.shore = None
            if self.subject != "train" and rng.random() < 0.5:
                self._peaks(hz, hills[0])
            else:
                self._fill(self._ridge(hz, rng.uniform(16, 34), 70), hills[0], haze=0.35, bushy=False, foot=0.4)
            n = len(hills) - 1
            span = int(H * 0.8) - hz
            for i, cols in enumerate(hills[1:]):
                base = hz + int(span * (i + 0.6) / (n + 0.6))
                ridge = self._ridge(base, rng.uniform(8, 20), rng.uniform(40, 80))
                haze = 0.25 * (n - i - 1) / n
                self._fill(ridge, cols, haze=haze, foot=0.5 - 0.17 * i)
                if self.subject not in ("flower_field", "train") or i < 1:
                    self._forest(ridge, cols, 1.7 + i * 1.5, int(rng.integers(30, 80)) // (1 + i), 14 + 5 * i, haze=haze)
            self.ground_y = self._ridge(int(H * 0.82), rng.uniform(2, 6), 50)
        self._fill(self.ground_y, m["ground"], cell=(26, 10))
        self.near = []
        if self.subject != "flower_field" or self.season == "winter":
            self._foreground()

    # ------------------------------------------------------------ foreground
    def _depth(self, x, y):
        """0 at the back of the ground, 1 at the bottom of the picture."""
        g = self.ground_y[min(max(int(x), 0), W - 1)]
        return min(max((y - g) / max(self.H - g, 1), 0.0), 1.0)

    def _foreground(self):
        rng, H, m = self.rng, self.H, self.m
        base, dark, light = (rgb(c) for c in m["ground"])
        winter = self.season == "winter"
        if rng.random() < 0.3 and self.shore is None:
            self._path()
        for _ in range(int(rng.integers(2, 6))):
            x = int(rng.integers(0, W))
            y = int(rng.integers(self.ground_y[x] + 8, H - 6))
            self._rock(x, y, 2.5 + 6 * self._depth(x, y) * rng.uniform(0.6, 1.1))
        # grass: tufts that grow taller and darker toward us
        if winter:
            stalk = rgb(self.hx("#8a7a60"))
            grass = [stalk, stalk * 0.8]
            n = 26
        else:
            grass = [dark * 0.8, dark, base, light]
            n = {"monsoon": 480, "spring": 430}.get(self.season, 380)
        pts = [(int(rng.integers(0, W)), rng.random() ** 0.8) for _ in range(n)]
        for x, u in sorted(pts, key=lambda p: p[1]):
            y = int(self.ground_y[x] + 2 + u * (H - self.ground_y[x] - 2))
            self._tuft(x, y, 1.6 + 6.0 * u, grass, rng)
        if not winter:
            self._flowers()
        if self.season == "autumn":
            leaves = [rgb(self.hx(c)) for leaf in AUTUMN_LEAVES for c in leaf]
            for _ in range(int(W * 0.7)):
                x = int(rng.integers(0, W))
                y = int(rng.integers(self.ground_y[x] + 1, H))
                c = leaves[int(rng.integers(0, len(leaves)))]
                self._put(y, x, c)
                if self._depth(x, y) > 0.5:
                    self._put(y, x + 1, c * 0.85)
        # a dark bush in a bottom corner, so the picture has something close to us
        if rng.random() < 0.6 and self.subject != "tent":
            cx = W + 2 if rng.random() < 0.5 else -2
            leaf = [c * 0.55 for c in (base, dark, light)] if not winter else [rgb(self.hx(c)) * 0.72 for c in SNOW_PINE]
            for _ in range(6):
                self._blob(cx + rng.uniform(-16, 16), H + rng.uniform(-14, 4), rng.uniform(9, 16), leaf)
        # the nearest blades, drawn again in every frame because the wind moves them
        near = [stalk * 0.7] if winter else [dark * 0.42, dark * 0.55, base * 0.6]
        for _ in range(9 if winter else 46):
            self.near.append((rng.uniform(-4, W + 4), H + rng.uniform(0, 5), rng.uniform(9, 22), rng.uniform(-0.25, 0.25),
                              rng.uniform(0, 6.3), near[int(rng.integers(0, len(near)))]))

    def _tuft(self, x, y, h, cols, rng):
        for q in range(int(rng.integers(2, 5))):
            lean = rng.uniform(-0.45, 0.45)
            ln = max(1, int(h * rng.uniform(0.6, 1.15)))
            c = cols[int(rng.integers(0, len(cols)))]
            for k in range(ln):
                self._put(y - k, int(x + q - 1 + lean * k * k / max(ln, 1)), c * (0.82 + 0.26 * k / ln))

    def _flowers(self):
        """Drifts of one or two kinds, with stems; small and far at the back, open at the front."""
        rng, H = self.rng, self.H
        n = int(W * {"spring": 1.0, "summer": 0.5, "monsoon": 0.3, "autumn": 0.12}.get(self.season, 0.4) * (0.6 if self.m["night"] else 1))
        drift = noise(rng, W, H, 30, 14, octaves=2)
        kinds = rng.choice(len(FLOWERS), 2, replace=False)
        lit = np.maximum(self._light, 0.34)
        stem = rgb(self.m["ground"][1]) * 0.8
        for _ in range(n * 3):
            x = int(rng.integers(0, W))
            y = int(rng.integers(self.ground_y[x] + 3, H))
            if drift[y, x] < 0.6:
                continue
            petal, eye = (rgb(c) * lit for c in FLOWERS[int(kinds[0 if drift[y, x] < 0.8 else 1])])
            u = self._depth(x, y)
            top = y - 1 - int(4 * u * rng.uniform(0.6, 1.3))
            for k in range(top, y):
                self._put(k, x, stem)
            if u < 0.4:
                self._put(top, x, petal)
            elif u < 0.72:
                self._put(top, x, petal)
                self._put(top, x + 1, petal * 0.84)
                self._put(top - 1, x, petal)
            else:
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    self._put(top + dy, x + dx, petal * (0.86 if dy > 0 else 1))
                self._put(top, x, eye)

    def _rock(self, x, y, r):
        rng, s = self.rng, self.side
        tones = [rgb(self.hx(c)) for c in ("#4a4a50", "#66666c", "#86868a", "#a8a8a6")]
        cap = rgb(self.hx("#f4f7fa")) if self.season == "winter" else rgb(self.m["ground"][0]) * 0.92
        R = int(r) + 2
        yy, xx = np.mgrid[-R:R + 1, -int(1.6 * R):int(1.6 * R) + 1].astype(np.float32)
        n = noise(rng, xx.shape[1], xx.shape[0], 4, 4, 2) - 0.5
        m = np.hypot(xx / 1.5, yy) + n * r * 0.5 < r * 0.92
        m &= yy < r * 0.45
        q = 1.6 + (s * xx * 0.5 - yy * 0.9) / r * 1.3 + n * 1.6
        col = np.stack(tones)[np.clip(q.astype(int), 0, 3)]
        top = m & ~np.roll(m, 1 + (self.season == "winter"), 0) & (n > (-0.5 if self.season == "winter" else 0.0))
        col[top] = cap
        self._paste(col, m, x, y + R)

    def _path(self):
        """A worn track winding away from us."""
        rng, H = self.rng, self.H
        earth = [rgb(self.hx(c)) for c in (("#d0d6de", "#b4bcc8", "#e8edf2") if self.season == "winter" else ("#a88860", "#8a6c48", "#c4a478"))]
        x0, x1, ph = rng.uniform(0.25, 0.75) * W, rng.uniform(0.3, 0.7) * W, rng.uniform(0, 6)
        top = int(self.ground_y.min())
        for y in range(top, H):
            u = (y - top) / (H - top)
            cx = x0 + (x1 - x0) * u + math.sin(u * 4 + ph) * 20 * (1 - 0.4 * u)
            half = 1.5 + 13 * u ** 1.2
            for x in range(int(cx - half - 1), int(cx + half + 2)):
                if 0 <= x < W and y > self.ground_y[x]:
                    e = abs(x - cx) / half + rng.uniform(-0.18, 0.18)
                    if e < 1:
                        self._put(y, x, earth[1] if e > 0.74 else earth[2] if rng.random() < 0.12 else earth[0])

    # ------------------------------------------------------------ what moves
    def _mirror(self, f, t):
        """The lake: the sky and the far shore upside down, broken by ripples that widen toward us."""
        hz, H = self.horizon, self.H
        water = rgb(self.m["water"])
        end = min(int(self.shore) + 8, H)
        for y in range(hz + 1, end):
            u = (y - hz) / max(end - hz, 1)
            k = math.sin(y * 1.1 + t * 2.3) * (0.5 + 2.2 * u) + math.sin(y * 0.37 - t * 1.4) * (0.4 + 1.6 * u)
            row = np.roll(f[max(0, 2 * hz - y)], int(round(k)), 0)
            f[y] = row * (0.66 - 0.16 * u) + water * (0.34 + 0.12 * u)
        rng = np.random.default_rng(int(t * 5))
        hl = rgb(self.m["sun"] or self.m["cloud"][0])
        for _ in range(46):  # glints, thickest under the sun or moon
            y = int(rng.integers(hz + 1, end))
            u = (y - hz) / max(end - hz, 1)
            x = int(np.clip(rng.normal(self.sun_x, 10 + 26 * u), 0, W - 6))
            f[y, x:x + int(rng.integers(2, 4 + int(4 * u)))] *= 0.5
            f[y, x:x + int(rng.integers(2, 4 + int(4 * u)))] += hl * 0.5

    def _wind(self, f, t):
        for x, y, h, lean, ph, c in self.near:
            bend = lean + 0.16 * math.sin(t * 1.5 + ph + x * 0.03) + 0.07 * math.sin(t * 3.7 + ph * 2)
            for k in range(int(h)):
                u = k / h
                yy, xx = int(y - k), int(round(x + bend * h * u * u))
                if 0 <= yy < self.H and 0 <= xx < W:
                    f[yy, xx] = c * (0.8 + 0.5 * u)
                    if u < 0.45 and xx + 1 < W:
                        f[yy, xx + 1] = c * (0.7 + 0.5 * u)

    # ------------------------------------------------------------ places
    def _waterfall(self):
        rng, H, hz = self.rng, self.H, self.horizon
        d = int(rng.choice([-1, 1]))  # which edge the cliff stands on: -1 left
        base, top = hz + int((self.shore - hz) * 0.34), hz - int(rng.integers(62, 84))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        e = xx if d < 0 else W - 1 - xx  # distance from that edge
        u = np.clip((yy - top) / (base - top), 0, 1)
        n = noise(rng, W, H, 26, 12, 4)
        rim = noise(rng, W, 4, 26, 4, 3)[1]
        m = (e < 58 + 34 * u + (n - 0.5) * 22) & (yy > top - rim[None, :] * 14 + np.clip(e - 40, 0, 60) * 0.5) & (yy < base + (n - 0.5) * 5)
        facet = noise(rng, W, H, 9, 30, 4)
        g = facet - shift(facet, -3 * self.side)
        tones = np.stack([rgb(self.hx(c)) for c in ("#3c4048", "#545860", "#70747a", "#8e9294", "#aeb0ac")])
        moss = np.stack([rgb(c) for c in (self.m["hills"][2][1], self.m["hills"][2][0], self.m["hills"][2][2])])
        v = 0.45 + g * 2.0 + (n - 0.5) * 0.3 - 0.18 * u + (bayer(H, W) - 0.5) * 0.16
        col = tones[np.clip((v * 5).astype(int), 0, 4)]
        green = (n + (1 - u) * 0.36 + (bayer(H, W) - 0.5) * 0.12) > 0.92
        col[green] = moss[np.clip((v * 3).astype(int), 0, 2)][green]
        self._paint(m, col)
        rows = [int(np.argmax(m[:, x])) if m[:, x].any() else 10 ** 6 for x in range(W)]
        crest = np.array(rows)
        trees = self._sprites([rgb(c) * 0.9 for c in self.m["hills"][2]] if self.season != "winter" else [self.hx(c) for c in SNOW_PINE], 4.4, True)
        c0 = 34 if d < 0 else W - 35
        for q in rng.uniform(0, 74, 13):
            x = int(q if d < 0 else W - 1 - q)
            if abs(x - c0) > 8 and crest[x] < H:
                self._paste(*trees[int(rng.integers(0, 5))], x, crest[x] + 2)
        lip = int(crest[max(c0 - 5, 0):c0 + 6].max()) + 1
        width, tex = 13, noise(rng, 24, 256, 2.2, 30, 3)
        white, blue = rgb(self.hx("#f4faff")), rgb(self.hx("#8ab4d8"))
        puffs = [(rng.uniform(-13, 13), rng.uniform(0, 6.3), rng.uniform(3, 7)) for _ in range(12)]
        self.focus = (c0, base)

        def draw(f, t):
            for y in range(lip, base + 1):
                q = (y - lip) / (base - lip)
                w = int(width * (0.62 + 0.38 * q))
                x0 = c0 - w // 2 + int(math.sin(y * 0.11) * 1.3)
                a = np.clip(tex[int(y - t * (62 + 30 * q)) % 256, :w] * 1.5 - 0.2, 0, 1)[:, None]
                f[y, x0:x0 + w] = white * a + blue * (1 - a)
            for px, ph, r in puffs:  # spray where it lands
                k = (t * 0.5 + ph) % 1.0
                cx, cy, r = c0 + px * (0.6 + k * 0.7), base + 1 - k * 9, r * (0.6 + 0.8 * k)
                for yy in range(int(cy - r), int(cy + r) + 1):
                    for x in range(int(cx - r), int(cx + r) + 1):
                        if 0 <= x < W and 0 <= yy < H and (x - cx) ** 2 + (yy - cy) ** 2 < r * r and bayer(4, 4)[yy % 4, x % 4] > 0.35 + k * 0.5:
                            f[yy, x] = f[yy, x] * 0.45 + white * 0.55
        self.anims.append(draw)
        self.sounds.append((None, "waterfall"))

    def _ruins(self):
        """What is left of a colonnade: broken columns, one arch still standing, ivy."""
        rng, s = self.rng, self.side
        tones = [rgb(self.hx(c)) for c in ("#6c6860", "#8e887c", "#b0a898", "#d0c8b4")]
        ivy = [rgb(self.hx(c)) for c in (("#8a3a24", "#b85a30") if self.season == "autumn" else ("#dfe6ee", "#ffffff") if self.season == "winter" else ("#3e6e30", "#5c9444"))]

        def block(x0, x1, y0, y1):
            for y in range(int(y0), int(y1)):
                for x in range(int(x0), int(x1)):
                    u = (x - x0) / max(x1 - x0 - 1, 1) - 0.5
                    q = 1.7 + s * u * 2.6 + rng.uniform(-0.45, 0.45)
                    self._put(y, x, tones[int(np.clip(q, 0, 3))] * (0.82 if (y - int(y0)) % 9 == 8 else 1))

        def column(x, yb, h, w=8, broken=True):
            for k in range(w):
                cut = int(rng.integers(0, 6)) if broken else 0
                block(x + k, x + k + 1, yb - h + cut, yb)
            for y in range(yb - h, yb):  # round, not flat
                for k in range(w):
                    if self.fg[y, min(max(x + k, 0), W - 1), 3] and 0 <= x + k < W:
                        q = 1.6 + s * ((k + 0.5) / w - 0.5) * 3.4 + (0.5 if k % 3 == 0 else -0.2)
                        if y >= yb - h + 6 or not broken:
                            self._put(y, x + k, tones[int(np.clip(q, 0, 3))])
            block(x - 2, x + w + 2, yb - 3, yb + 1)
            if not broken:
                block(x - 2, x + w + 2, yb - h - 3, yb - h)
            for _ in range(int(h * 1.6)):
                a = rng.random()
                if a > 0.35 or rng.random() < 0.3:
                    self._put(int(yb - h + a * h), int(x + rng.uniform(-1, w)), ivy[int(rng.integers(0, 2))])
        x0 = int(rng.uniform(0.14, 0.4) * W)
        gy = int(self.ground_y[min(x0 + 25, W - 1)]) + 12
        gap, h = int(rng.integers(30, 38)), int(rng.integers(44, 58))
        column(x0, gy, h, broken=False)
        column(x0 + gap, gy, h, broken=False)
        cx, r = x0 + gap / 2 + 3.5, gap / 2 + 5
        for y in range(int(gy - h - 3 - r), gy - h - 2):
            for x in range(int(cx - r), int(cx + r) + 1):
                q = math.hypot(x - cx, y - (gy - h - 3))
                if r - 8 < q <= r:
                    seam = abs((math.atan2(y - (gy - h - 3), x - cx) * 5) % 1) < 0.14
                    self._put(y, x, tones[int(np.clip(1.4 + (r - 4 - q) * -0.25 + s * (x - cx) / r + rng.uniform(-0.4, 0.4), 0, 3))] * (0.74 if seam else 1))
                    if rng.random() < 0.13 and y > gy - h - r * 0.7:
                        self._put(y, x, ivy[int(rng.integers(0, 2))])
        for k, frac in enumerate(rng.uniform(0.25, 0.8, 3)):
            x = x0 + gap + 26 + k * int(rng.integers(20, 28))
            if x < W - 6:
                column(x, gy + int(rng.integers(-5, 9)), int(h * frac))
        for _ in range(4):
            x = int(rng.uniform(0.1, 0.9) * W)
            self._rock(x, gy + int(rng.integers(8, 26)), rng.uniform(3, 6))
        self.focus = (int(cx), gy)

    def _great_tree(self):
        """One old tree with its roots showing; lanterns in the branches after sunset, a swing by day."""
        rng, H = self.rng, self.H
        cx = int(W * rng.choice([0.3, 0.68]))
        yb = int(self.ground_y[cx]) + 14
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        b, tex = bayer(H, W), noise(rng, W, H, 5, 22, 3)
        up = np.clip((yb - yy) / 74, 0, 1.2)
        half = 9.5 - 4.5 * up + 15 * np.exp(-(yb + 2 - yy) / 7.0) * (0.55 + 0.45 * np.sin(xx * 0.55)) + (tex - 0.5) * 3
        off = (xx - cx - np.sin(yy * 0.045) * 4) / np.maximum(half, 1)
        trunk = (np.abs(off) < 1) & (yy < yb + 3) & (yy > yb - 88)
        for sx, ln in ((-1, 40), (1, 44)):  # two great limbs
            u = np.clip((xx - cx) * sx / ln, 0, 1)
            trunk |= (np.abs(yy - (yb - 48 - 34 * u ** 0.7)) < 4.6 - 3.2 * u) & ((xx - cx) * sx > 0) & (u < 1)
        bark = np.stack([rgb(self.hx(c)) for c in ("#33261f", "#4c392b", "#6a523c", "#8a6e50")])
        q = np.clip(1.6 + self.side * off * 1.5 + (tex - 0.5) * 3 + (b - 0.5) * 0.7, 0, 3).astype(int)
        self._paint(trunk, bark[q])
        n = noise(rng, W, H, 15, 13, 4)
        cy = yb - 98
        r = np.hypot((xx - cx) / 70, (yy - cy) / 37) + (n - 0.5) * 0.72
        cols = [rgb(c) for c in self.m["hills"][-2]]
        cols = self._canopy([np.minimum(c * (1.9 if self.m["night"] else 1.45 if self._lit() else 1.05), 255) for c in cols])
        base, dark, light = (rgb(c) if isinstance(c, str) else c for c in cols)
        g = n - shift(n, -3 * self.side, 3)
        v = 0.52 + g * 1.7 + (cy - yy) / 110 + self.side * (xx - cx) / 260 + (b - 0.5) * 0.2
        self._paint((r < 0.9) & ~((n < 0.16) & (r > 0.45)), ramp5(base, dark, light)[np.clip((v * 6).astype(int), 0, 5)])
        self.focus = (cx, yb)
        if self._lit():
            lamps = [(cx + q, cy + 20 + rng.uniform(0, 10), rng.uniform(9, 28), rng.uniform(0, 6.3)) for q in np.linspace(-52, 52, 8) + rng.uniform(-4, 4, 8)]
            warm, hot = rgb("#ffae48"), rgb("#ffe8a8")

            def draw(f, t):
                for x, y, ln, ph in lamps:
                    a = 0.1 * math.sin(t * 1.1 + ph)
                    lx, ly = x + math.sin(a) * ln, y + ln
                    for k in range(int(ln)):
                        self._px(f, x + (lx - x) * k / ln, y + k, bark[0], 0.8)
                    self._glow(f, lx, ly - 6, 34, warm, 0.36 + 0.03 * math.sin(t * 5 + ph))
                    self._glow(f, lx, ly + 2, 13, warm, 0.5 + 0.06 * math.sin(t * 5 + ph))
                    for dy in range(5):
                        for dx in range(-1 - (0 < dy < 4), 2 + (0 < dy < 4)):
                            self._px(f, lx + dx, ly + dy, hot if abs(dx) < 1 else warm)
            self.anims.append(draw)
        else:
            sx = cx + (26 if cx < W / 2 else -26)
            rope, seat = rgb(self.hx("#6a5236")), rgb(self.hx("#8a5c34"))

            def draw(f, t):
                a = 0.26 * math.sin(t * 1.25)
                for o in (-4, 4):
                    for k in range(58):
                        self._px(f, sx + o + math.sin(a) * k, cy + 26 + math.cos(a) * k, rope)
                for o in range(-6, 7):
                    self._px(f, sx + o + math.sin(a) * 58, cy + 26 + math.cos(a) * 58, seat)
                    self._px(f, sx + o + math.sin(a) * 58, cy + 27 + math.cos(a) * 58, seat * 0.7)
            self.anims.append(draw)

    @staticmethod
    def _glow(f, x, y, r, col, a):
        """A soft round light."""
        x0, x1, y0, y1 = max(int(x - r), 0), min(int(x + r) + 1, f.shape[1]), max(int(y - r), 0), min(int(y + r) + 1, f.shape[0])
        if x1 > x0 and y1 > y0:
            yy, xx = np.mgrid[y0:y1, x0:x1]
            k = (np.clip(1 - np.hypot(xx - x, yy - y) / r, 0, 1) ** 2 * a)[..., None]
            f[y0:y1, x0:x1] += (col - f[y0:y1, x0:x1] * 0.3) * k

    def _flower_field(self):
        """Rows of flowers running to the hills, with the wind passing over them."""
        rng, H = self.rng, self.H
        kind = str(rng.choice(list(FIELDS)))
        cols = [rgb(self.hx(c)) for c in FIELDS[kind]]
        green = [rgb(c) * 0.8 for c in self.m["ground"]]
        vx, y0 = rng.uniform(0.25, 0.75) * W, int(H * 0.755)
        edge = self._ridge(y0, 5, 60)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        w = np.clip((yy - y0 + 8) / (H - y0), 0.02, 2)
        u = (xx - vx) / (w * 34)
        row, fr = np.floor(u), u - np.floor(u)
        bump = np.abs(fr - 0.5) * 2
        tex = noise(rng, W, H, 3, 2, 2) + (bayer(H, W) - 0.5) * 0.3
        col = np.stack(cols)[(row.astype(int) * 7) % len(cols)]
        shade = 0.66 + 0.4 * (1 - bump) + (tex - 0.5) * 0.5
        img = col * shade[..., None]
        leaf = np.stack(green)[np.clip((tex * 3).astype(int), 0, 2)]
        img = np.where(((bump > 0.74 - 0.12 * w) | (tex < 0.2))[..., None], leaf * (0.65 + 0.35 * (1 - bump))[..., None], img)
        mask = yy >= edge[None, :]
        self._paint(mask, img)
        self.ground_y = np.maximum(edge, 0)
        dots = [(int(rng.integers(0, W)), int(rng.integers(int(H * 0.86), H - 2))) for _ in range(150)]
        for x, y in sorted(dots, key=lambda p: p[1]):  # heads you can tell apart, close to us
            if bump[y, x] < 0.62:
                c = cols[int(row[y, x] * 7) % len(cols)]
                k = 1 + int(2.2 * (y - H * 0.86) / (H * 0.14))
                for dx in range(-k, k + 1):
                    for dy in range(-k, k + 1):
                        if abs(dx) + abs(dy) <= k:
                            self._put(y + dy, x + dx, c * (1.14 if dy < 0 else 0.86))
                if kind == "sunflowers":
                    self._rect(x - k // 2, y - k // 2, x + k // 2 + 1, y + k // 2 + 1, rgb(self.hx("#5a3414")))
        far = np.where(mask, w, 0)

        def draw(f, t):  # gusts
            k = np.sin(xx * 0.035 / np.maximum(w, 0.2) + yy * 0.05 - t * 1.7)
            f += (np.where(mask, np.clip(k - 0.55, 0, 1), 0) * (30 + 26 * np.minimum(far, 1)))[..., None] * self._light
        self.anims.append(draw)
        self.focus = (W // 2, int(H * 0.8))

    def _village(self):
        """Small roofs on the slope, windows lit in the evening, smoke from the chimneys."""
        rng, H = self.rng, self.H
        y0 = self.horizon + int((int(H * 0.8) - self.horizon) * 0.52)
        cx = W * rng.uniform(0.35, 0.65)
        walls = [rgb(self.hx(c)) for c in ("#e8dcc4", "#d8c4a4", "#c8b8a8", "#e0ccb8")]
        roofs = [rgb(self.hx(c)) for c in (("#f0f4f8", "#e4eaf2", "#ffffff") if self.season == "winter" else ("#a8483a", "#8c5a3a", "#6a5a68"))]
        smoke = []
        spots = sorted(((cx + rng.normal(0, 40), y0 + rng.uniform(-14, 20)) for _ in range(12)), key=lambda p: p[1])
        s = self.side
        for i, (x, y) in enumerate(spots):
            k = 0.75 + 0.5 * (y - y0 + 14) / 34
            w, h, rh = int(rng.integers(9, 14) * k), int(rng.integers(6, 9) * k), int(rng.integers(5, 8) * k)
            tower = i == 5
            if tower:
                w, h, rh = int(7 * k), int(24 * k), int(12 * k)
            x, y = int(x), int(y)
            wall, roof = walls[int(rng.integers(0, 4))], roofs[int(rng.integers(0, 3))]
            for yy in range(y - h, y + 1):
                for q in range(w):
                    self._put(yy, x + q, wall * (0.78 if (q < w // 2) == (s > 0) else 1.0))
            for j in range(rh):
                half = (w / 2 + 1.5) * (j + 1) / rh
                for q in range(int(-half), int(half) + 1):
                    self._put(y - h - rh + j, x + w // 2 + q, roof * (0.74 if (q < 0) == (s > 0) else 1.0) * (0.9 if j % 3 == 2 else 1))
            glow = self._lit() and rng.random() < 0.85
            pane = rgb("#ffcf6a") if glow else rgb("#4a5a6c") * self.tint
            for q in ((w // 4, 3 * w // 4) if w > 8 else (w // 2,)):
                for r in ((h // 2, 2 * h // 3 + 1) if not tower else (h // 4, h // 2)):
                    self._put(y - r, x + q, pane)
                    self._put(y - r, x + q + 1, pane * 0.9)
            if not tower and rng.random() < 0.6:
                self._rect(x + w - 4, y - h - rh, x + w - 2, y - h - rh // 2, rgb(self.hx("#7a5a4c")))
                smoke.append((x + w - 3, y - h - rh, rng.uniform(0, 6.3)))
        grey = rgb(self.m["cloud"][1])

        def draw(f, t):
            for x, y, ph in smoke:
                for k in range(16):
                    u = ((t * 0.16 + k / 16 + ph) % 1.0)
                    px, py = x + math.sin(u * 5 + ph + t * 0.4) * 5 * u + u * 9, y - u * 34
                    r = 0.6 + 2.6 * u
                    for dy in range(int(-r), int(r) + 1):
                        for dx in range(int(-r), int(r) + 1):
                            if dx * dx + dy * dy <= r * r:
                                self._px(f, px + dx, py + dy, grey, 0.34 * (1 - u))
        self.anims.append(draw)
        self.focus = (int(cx), y0)

    def _lanterns(self):
        """Paper lanterns let go over the water, each with its light below it."""
        rng, hz = self.rng, self.horizon
        ups = [(rng.uniform(0, W), rng.uniform(-30, hz + 26), rng.uniform(0.5, 1.6) ** 1.4, rng.uniform(0, 6.3)) for _ in range(34)]
        ups.sort(key=lambda p: p[2])
        warm, hot = rgb("#ff9c3c"), rgb("#ffe6a0")
        end = min(int(self.shore) + 2, self.H)

        def draw(f, t):
            for x, y, k, ph in ups:
                y = (y + 40 - t * (2.2 + 2.6 * k)) % (hz + 70) - 40
                x = x + math.sin(t * 0.5 + ph) * 5 * k + t * 0.9 * k
                a = 0.8 + 0.2 * math.sin(t * 4 + ph)
                if y > hz - 2:
                    continue
                my = 2 * hz - y  # its light on the lake
                if hz < my < end:
                    for q in range(int(4 * k) + 1):
                        self._px(f, x + math.sin(my * 1.1 + t * 2.3 + q) * 2, my + q * 1.6, warm, 0.5 * a)
                self._glow(f, x, y, 11 * k + 3, warm, 0.42 * a)
                w, h = 1.4 * k, 3.6 * k
                for dy in range(int(-h), int(h * 0.7) + 1):
                    q = 1 - max(0.0, dy / h) * 0.35
                    for dx in range(int(-w * q), int(w * q) + 1):
                        u = (dy + h) / (1.7 * h)
                        self._px(f, x + dx, y + dy, warm * (1 - u) * 0.9 + hot * u)
        self.anims.append(draw)
        self.focus = (W // 2, hz)
