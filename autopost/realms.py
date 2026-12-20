"""Game-like worlds, drawn as original pixel art with the same interface as art.Scene (render(t) -> uint8 frame):

  Dungeon  a torch-lit stone hall in one-point perspective with an arched doorway (dark stairs, a swirling
           portal or treasure light), banners, chains, and a sword in a stone, a chest or a knight on guard.
  Duel     two knights sword-fighting on a hill (silhouettes against a sunset or in colour), with clashes,
           sparks and a castle behind; or a lone knight with his sword planted, cape in the wind.
  Realm    abstract other-worlds: floating islands under a ringed planet, a portal among ruined pillars,
           or a neon grid world with turning wireframe shapes.

Each world lists its sounds as (time, kind) events and picks a sound mood for the soundtrack.
"""
from __future__ import annotations

import math

import numpy as np

from .art import SEASONS, W, Scene, bayer, noise, rgb

TAU = 2 * math.pi


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _px(f, x, y, col, a=1.0):
    x, y = int(round(x)), int(round(y))
    if 0 <= x < f.shape[1] and 0 <= y < f.shape[0]:
        f[y, x] = f[y, x] * (1 - a) + col * a


def _rect(f, x0, y0, x1, y1, col, a=1.0):
    x0, x1 = max(int(x0), 0), min(int(x1), f.shape[1])
    y0, y1 = max(int(y0), 0), min(int(y1), f.shape[0])
    if x1 > x0 and y1 > y0:
        f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a


def _line(f, x0, y0, x1, y1, col, a=1.0):
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for i in range(n + 1):
        u = i / n
        _px(f, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, col, a)


def _gradient(H, cols, top=0, bottom=None):
    """Dithered vertical gradient through a list of hex colours."""
    bottom = bottom or H
    c = np.stack([rgb(x) for x in cols])
    n = len(cols) - 1
    y = np.clip((np.arange(H, dtype=np.float32)[:, None] - top) / max(1, bottom - top), 0, 1) * n
    i = np.minimum(y.astype(int), n - 1)
    pick = np.where(y - i > bayer(H, W), i + 1, i)
    return c[np.minimum(pick, n)].astype(np.float32)


class World:
    """Common attributes the renderer and soundtrack expect from a scene."""
    life = None
    weather = None
    shore = None
    season = "summer"

    def __init__(self, seed: int, height: int, mood: str):
        self.rng = np.random.default_rng(seed + 9001)
        self.seed, self.H, self.mood = seed, height, mood
        self.tint = np.ones(3, np.float32)
        self.horizon = int(height * 0.55)
        self.ground_y = np.full(W, int(height * 0.8))
        self.focus = (W // 2, int(height * 0.6))
        self.fx: list[str] = []
        self.events: list[tuple] = []
        self.sound = "realm"
        self.subject = type(self).__name__.lower()


# =========================================================================== knights
KNIGHT_COLS = [  # armour, armour dark, plume, shield, emblem
    ("#b8bcc8", "#7c8090", "#c0302a", "#2a4a8a", "#e8c040"),
    ("#a8a29a", "#6e685e", "#2a5ac0", "#8a2a2a", "#f0e0c0"),
    ("#8a9098", "#585e68", "#e0c040", "#2a6a3a", "#f0f0f0"),
    ("#3a3a44", "#22222a", "#8a1a1a", "#1a1a22", "#c0a040"),
]


def draw_knight(f, x, y, d, angle, cols, sil=None, t=0.0, lean=0.0, stride=0.0, cape=None, shield=True, scale=2):
    """A knight standing at feet (x, y), facing d (+1 right, -1 left), drawn at 1x then scaled up so he
    reads on a phone (about 60 px tall at scale 2). angle is the sword arm (0 = straight ahead,
    negative = raised, +pi/2 = pointing down)."""
    cw, ch, ox, oy = 72, 56, 36, 50
    can = np.full((ch, cw, 3), -1.0, np.float32)  # -1 marks empty pixels
    _knight(can, ox, oy, d, angle, cols, sil, t, lean, stride, cape, shield)
    m = can[..., 0] >= 0
    big = np.repeat(np.repeat(can, scale, 0), scale, 1)
    mb = np.repeat(np.repeat(m, scale, 0), scale, 1)
    gx, gy = int(round(x - ox * scale)), int(round(y - oy * scale))
    H, Wf = f.shape[:2]
    x0, y0 = max(0, gx), max(0, gy)
    x1, y1 = min(Wf, gx + cw * scale), min(H, gy + ch * scale)
    if x1 <= x0 or y1 <= y0:
        return
    sub_m = mb[y0 - gy:y1 - gy, x0 - gx:x1 - gx]
    region = f[y0:y1, x0:x1]
    region[sub_m] = big[y0 - gy:y1 - gy, x0 - gx:x1 - gx][sub_m]


def _knight(f, x, y, d, angle, cols, sil=None, t=0.0, lean=0.0, stride=0.0, cape=None, shield=True):
    """The knight itself, about 30 px tall at 1x."""
    arm, arm_d, plume, shield_c, emblem = (rgb(c) for c in cols)
    blade, hilt = rgb("#e8ecf4"), rgb("#6a4a2a")
    cape_c = rgb(cape) if cape else None
    if sil is not None:  # silhouette against a bright sky: one dark colour, the blade catches the light
        arm = arm_d = plume = shield_c = emblem = hilt = sil
        cape_c = sil if cape_c is not None else None
        blade = blade * 0.55 + sil * 0.45
    x = x + lean * d
    X = lambda dx: x + dx * d  # noqa: E731 - mirror for facing
    # cape flowing behind
    if cape_c is not None:
        for k in range(16):
            yy = y - 19 + k
            wave = math.sin(t * 3 + k * 0.4) * (k / 16) * 2.5
            w = 2 + k // 4
            for j in range(w):
                _px(f, X(-3 - j - k * 0.15 + wave * -1), yy, cape_c * (0.85 if j else 1))
    # legs
    s = stride
    for lx, c in ((-3 - s, arm_d), (1 + s, arm)):
        xa, xb = sorted((X(lx), X(lx + 2.5)))
        _rect(f, xa, y - 9, xb + 1, y + 1, c)
    # torso
    xa, xb = sorted((X(-4), X(5)))
    _rect(f, xa, y - 20, xb, y - 9, arm)
    xa, xb = sorted((X(-4), X(-1)))
    _rect(f, xa, y - 20, xb, y - 9, arm_d)
    xa, xb = sorted((X(-4), X(5)))
    _rect(f, xa, y - 11, xb, y - 10, hilt * 0.8)  # belt
    # helmet with a visor slit and a plume
    xa, xb = sorted((X(-3), X(4)))
    _rect(f, xa, y - 27, xb, y - 20, arm)
    xa, xb = sorted((X(1), X(4)))
    _rect(f, xa, y - 25, xb, y - 24, rgb("#101014") if sil is None else sil * 0.6)
    for k in range(5):
        _px(f, X(-k * 0.9) + math.sin(t * 4 + k) * 0.4 * k / 4 * -d, y - 28 - (2 - abs(k - 2)) * 0.6, plume)
        _px(f, X(-k * 0.9), y - 27 - (2 - abs(k - 2)) * 0.6, plume)
    # sword arm and sword
    sx, sy = X(1), y - 18
    ca, sa = math.cos(angle), math.sin(angle)
    hx, hy = sx + ca * 6 * d, sy + sa * 6
    _line(f, sx, sy, hx, hy, arm_d)
    _line(f, hx - sa * 2 * d, hy + ca * 2, hx + sa * 2 * d, hy - ca * 2, hilt)  # crossguard
    _line(f, hx, hy, hx + ca * 17 * d, hy + sa * 17, blade)
    _px(f, hx - ca * 2 * d, hy - sa * 2, hilt)
    # shield on the front
    if shield:
        for k in range(10):
            half = 3 if k < 6 else 3 - (k - 5) * 0.7
            xa, xb = sorted((X(4 - half), X(4 + half)))
            _rect(f, xa, y - 20 + k, xb + 1, y - 19 + k, shield_c)
        xa, xb = sorted((X(4), X(5)))
        _rect(f, xa, y - 19, xb, y - 12, emblem)
        xa, xb = sorted((X(2), X(7)))
        _rect(f, xa, y - 17, xb, y - 16, emblem)


# =========================================================================== dungeon
DUNGEON_STYLES = {
    "crypt": dict(stone=("#4a4656", "#34313e", "#5e5a6c"), mortar="#1c1a22", floor=("#403c4a", "#2e2b36", "#524e5e"),
                  torch="#ffb050", amb=(0.36, 0.34, 0.42)),
    "moss": dict(stone=("#4a5446", "#343e30", "#5c6a56"), mortar="#161c14", floor=("#424a3c", "#30382a", "#525e4c"),
                 torch="#ffb050", amb=(0.32, 0.38, 0.34)),
    "sand": dict(stone=("#8e7656", "#6a5640", "#a48a66"), mortar="#2e2418", floor=("#7a6448", "#5a4834", "#8e7858"),
                 torch="#ffc070", amb=(0.38, 0.33, 0.28)),
    "ice": dict(stone=("#5a6c84", "#40506a", "#7a8ea8"), mortar="#1a2230", floor=("#4e5e74", "#36445a", "#66788e"),
                torch="#7ad0ff", amb=(0.32, 0.38, 0.5)),
}


class Dungeon(World):
    def __init__(self, seed: int, height: int):
        super().__init__(seed, height, "dungeon")
        rng, H = self.rng, height
        self.sound = "dungeon"
        self.style = str(rng.choice(list(DUNGEON_STYLES)))
        st = DUNGEON_STYLES[self.style]
        self.door = str(rng.choice(["dark", "portal", "light", "portal"]))
        self.prop = str(rng.choice(["sword_stone", "chest", "knight", "sword_stone", "none"]))
        self.bx0, self.bx1 = int(W * 0.3), int(W * 0.7)
        self.by0, self.by1 = int(H * 0.36), int(H * 0.66)
        self.ground_y = np.full(W, self.by1)
        self.horizon = self.by1
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.alb = self._paint(st, xx, yy)
        self.emit = np.zeros((H, W, 3), np.float32)
        # lights: two torches on the side walls, plus the doorway
        tx = int(self.bx0 * 0.55)
        ty = int(self._top(tx) + (self._bot(tx) - self._top(tx)) * 0.38)
        self.torches = [(tx, ty), (W - 1 - tx, ty)]
        self.torch_col = rgb(st["torch"]) / 255
        self.tmaps = [np.clip(1 - np.hypot(xx - x, (yy - y) * 1.1) / 110, 0, 1) ** 1.6 for x, y in self.torches]
        for x, y in self.torches:  # iron brackets
            self.alb[y + 1:y + 7, x - 1:x + 2] = rgb("#2a2622")
            self.alb[y:y + 2, x - 2:x + 3] = rgb("#3a3430")
        self.dcx, self.dw = W // 2, int((self.bx1 - self.bx0) * 0.46)
        self.dh = int((self.by1 - self.by0) * 0.74)
        self.door_col = {"dark": rgb("#000000"), "portal": rgb(str(rng.choice(["#9a5aff", "#3ae0c8", "#ff5a8a"]))),
                         "light": rgb("#ffd070")}[self.door] / 255
        dcy = self.by1 - self.dh * 0.5
        self.dmap = np.clip(1 - np.hypot(xx - self.dcx, (yy - dcy) * 0.8) / 140, 0, 1) ** 1.8
        r = self.dw / 2
        top = self.by1 - self.dh + r
        inside = ((np.abs(xx - self.dcx) < r) & (yy >= top) & (yy < self.by1)) | \
                 (np.hypot(xx - self.dcx, yy - top) < r) & (yy < top)
        self.dmask = inside & (yy < self.by1)
        self.dang = np.arctan2(yy - dcy, xx - self.dcx)
        self.drad = np.hypot(xx - self.dcx, (yy - dcy) * 0.85)
        frame = (np.hypot(xx - self.dcx, yy - top) < r + 2) & (yy < top) | \
                ((np.abs(xx - self.dcx) < r + 2) & (yy >= top) & (yy < self.by1))
        self.alb[frame & ~self.dmask] = rgb(st["stone"][2]) * 1.1
        if self.door == "dark":  # stairs going down into the dark
            self.alb[self.dmask] = 0
            for k in range(6):
                y = self.by1 - 3 - k * 5
                m = self.dmask & (yy >= y) & (yy < y + 2)
                self.alb[m] = rgb(st["stone"][1]) * (0.5 - k * 0.07)
        self._props(st, rng)
        self.fx = ["motes", "embers"] if rng.random() < 0.5 else ["motes"]
        if self.prop == "sword_stone":
            self.fx.append("rays")
        if self.prop == "chest" or self.door == "light":
            self.fx.append("sparkles")
        self.focus = (W // 2, self.by1)
        self.events = [(None, "crackle"), (None, "drone")] + \
            [(float(t), "drip") for t in sorted(rng.uniform(0.5, 24, int(rng.integers(5, 10))))]
        if self.door == "portal":
            self.events.append((None, "hum"))
        self.ph = rng.uniform(0, 6.3, 4)

    # wall edges in perspective
    def _top(self, x):
        d = x / self.bx0 if x < self.bx0 else (W - 1 - x) / (W - self.bx1)
        return self.by0 * min(d, 1)

    def _bot(self, x):
        d = x / self.bx0 if x < self.bx0 else (W - 1 - x) / (W - self.bx1)
        return self.H - (self.H - self.by1) * min(d, 1)

    def _paint(self, st, xx, yy):
        H, rng = self.H, self.rng
        bx0, bx1, by0, by1 = self.bx0, self.bx1, self.by0, self.by1
        stone = np.stack([rgb(c) for c in st["stone"]])
        floor = np.stack([rgb(c) for c in st["floor"]])
        mortar = rgb(st["mortar"])
        tex = noise(rng, W, H, 6, 6, octaves=2)
        img = np.zeros((H, W, 3), np.float32)
        left, right = xx < bx0, xx >= bx1
        d = np.where(left, xx / bx0, np.where(right, (W - 1 - xx) / (W - bx1), 1.0))
        top = by0 * d
        bot = H - (H - by1) * d
        back = ~left & ~right & (yy >= by0) & (yy < by1)
        side = (left | right) & (yy >= top) & (yy < bot)
        ceil = yy < np.where(left | right, top, by0)
        flo = yy >= np.where(left | right, bot, by1)

        def bricks(u, v, rows, cols):
            row = np.floor(v * rows)
            cu = u * cols + 0.5 * (row % 2)
            col = np.floor(cu)
            h = ((row * 7919 + col * 104729) % 97) / 97
            shade = stone[np.clip((h * 3).astype(int), 0, 2)] * (0.9 + 0.2 * tex[..., None])
            line = (v * rows - row < 0.14) | (cu - col < 0.07)
            return np.where(line[..., None], mortar, shade)

        bk = bricks((xx - bx0) / (bx1 - bx0), (yy - by0) / (by1 - by0), 16, 6)
        img[back] = bk[back]
        z = d / (1.02 - d * 0.75)
        v = (yy - top) / np.maximum(bot - top, 1)
        sk = bricks(z * 0.9, v, 16, 4) * (0.75 + 0.25 * d[..., None])
        img[side] = sk[side]
        # floor flagstones
        w = np.clip((yy - by1) / (H - by1), 0.001, 1)
        half = (bx1 - bx0) / 2 + (W / 2 + 40 - (bx1 - bx0) / 2) * w
        u = (xx - W / 2) / half
        zf = 1 / (0.12 + w)
        row = np.floor(zf * 1.1)
        cu = u * 3 + 0.5 * (row % 2)
        h = ((row * 7919 + np.floor(cu) * 104729) % 89) / 89
        fl = floor[np.clip((h * 3).astype(int), 0, 2)] * (0.85 + 0.25 * tex[..., None])
        fline = (zf * 1.1 - row < 0.1 * (1 + w)) | (cu - np.floor(cu) < 0.05)
        fl = np.where(fline[..., None], mortar, fl)
        img[flo] = fl[flo]
        # ceiling: dark vault with arch ribs
        cl = stone[1] * 0.55 * (0.85 + 0.3 * tex[..., None])
        rib = (np.abs(((1 / (0.15 + yy / max(by0, 1))) * 1.3) % 1 - 0.5) < 0.05)
        cl = np.where(rib[..., None], stone[2] * 0.6, cl)
        img[ceil] = cl[ceil]
        return img

    def _props(self, st, rng):
        H, a = self.H, self.alb
        bx0, bx1, by0, by1 = self.bx0, self.bx1, self.by0, self.by1
        # banners either side of the door
        ban = rgb(str(rng.choice(["#8a2028", "#203a7a", "#2a5a2a", "#5a2a6a"])))
        gold = rgb("#d8b040")
        for cx in (bx0 + (bx1 - bx0) * 0.13, bx1 - (bx1 - bx0) * 0.13):
            x0 = int(cx) - 5
            y0 = by0 + 6
            a[y0 - 1:y0, x0 - 1:x0 + 12] = rgb("#3a2a1a")
            a[y0:y0 + 26, x0:x0 + 11] = ban
            a[y0:y0 + 26, x0 + 8:x0 + 11] = ban * 0.75
            for k in range(4):  # swallowtail
                a[y0 + 26 + k, x0:x0 + 5 - k] = ban
                a[y0 + 26 + k, x0 + 6 + k:x0 + 11] = ban * 0.8
            a[y0 + 8:y0 + 15, x0 + 5] = gold
            a[y0 + 11, x0 + 2:x0 + 9] = gold
        # chains hanging from the vault
        for cx in rng.uniform(bx0 - 20, bx1 + 20, 3):
            ln = int(rng.integers(14, 40))
            for k in range(0, ln, 2):
                y = by0 - ln + k + 6
                if 0 <= y < H:
                    a[y, int(cx)] = rgb("#5a5660") if k % 4 else rgb("#36343c")
        # the centre piece on the floor
        cx, fy = W // 2, int(by1 + (H - by1) * 0.5)
        self.glint = None
        if self.prop == "sword_stone":
            rock, rock_d = rgb("#6a6670"), rgb("#4a4650")
            for k in range(11):
                half = 14 - abs(k - 2) * 0.8 if k < 3 else 14 + (k - 3) * 0.6
                a[fy - 11 + k, int(cx - half):int(cx + half)] = rock if k < 5 else rock_d
            a[fy - 11, cx - 10:cx + 10] = rgb("#8a8690")
            a[fy - 34:fy - 11, cx - 1:cx + 1] = rgb("#d8dce8")
            a[fy - 34:fy - 11, cx] = rgb("#a8acb8")
            a[fy - 36:fy - 34, cx - 5:cx + 5] = rgb("#c8a040")
            a[fy - 42:fy - 36, cx - 1:cx + 1] = rgb("#5a3a22")
            a[fy - 44:fy - 42, cx - 2:cx + 2] = rgb("#d8b040")
            self.glint = (cx, fy - 34, fy - 11)
        elif self.prop == "chest":
            wood, wood_d, band = rgb("#7a4a24"), rgb("#55321a"), rgb("#c8a040")
            a[fy - 12:fy, cx - 13:cx + 13] = wood
            a[fy - 12:fy, cx + 6:cx + 13] = wood_d
            a[fy - 12:fy - 10, cx - 13:cx + 13] = band
            a[fy - 12:fy, cx - 2:cx + 2] = band
            for k in range(7):  # open lid, tilted back
                a[fy - 13 - k, cx - 13 + k // 3:cx + 13 - k // 3] = wood_d if k < 6 else band
            self.emit[fy - 14:fy - 11, cx - 11:cx + 11] = rgb("#ffd870") / 255 * 1.2
        elif self.prop == "knight":
            f = a.copy()
            draw_knight(f, cx, fy, int(rng.choice([-1, 1])), math.pi / 2, KNIGHT_COLS[int(rng.integers(0, 4))],
                        cape="#5a1a1a" if rng.random() < 0.6 else None)
            self.alb = f
            return
        self.alb = a

    def render(self, t: float = 0.0) -> np.ndarray:
        amb = np.array(DUNGEON_STYLES[self.style]["amb"], np.float32)
        light = np.broadcast_to(amb, self.alb.shape).copy()
        for k, m in enumerate(self.tmaps):
            fl = 0.82 + 0.12 * math.sin(t * 13 + self.ph[k]) * math.sin(t * 7.7 + self.ph[k]) + 0.06 * math.sin(t * 23)
            light += m[..., None] * self.torch_col * 1.7 * fl
        if self.door != "dark":
            pulse = 0.8 + 0.2 * math.sin(t * 1.6)
            light += self.dmap[..., None] * self.door_col * 1.1 * pulse
        f = self.alb / 255 * light + self.emit
        # the doorway
        if self.door == "portal":
            sw = np.sin(self.dang * 3 + self.drad * 0.28 - t * 2.4) * 0.5 + 0.5
            core = np.clip(1 - self.drad / (self.dw * 0.9), 0, 1)
            col = self.door_col * (0.35 + 0.65 * sw[..., None]) + core[..., None] * 0.6
            f[self.dmask] = col[self.dmask]
        elif self.door == "light":
            g = np.clip(1 - self.drad / (self.dw * 1.2), 0, 1)[..., None]
            f[self.dmask] = (self.door_col * (0.7 + 0.5 * g) * (0.9 + 0.1 * math.sin(t * 2)))[self.dmask]
        # torch flames
        for k, (x, y) in enumerate(self.torches):
            for dx in range(-2, 3):
                h = (6 - abs(dx) * 1.8) * (0.75 + 0.35 * math.sin(t * 11 + dx * 1.7 + k) * math.sin(t * 5.3 + dx))
                for j in range(int(max(0, h))):
                    u = j / max(h, 1)
                    c = np.array([1, 0.95, 0.7]) if u < 0.35 and abs(dx) < 1 else self.torch_col * (1.2 - u * 0.4)
                    _px(f, x + dx + math.sin(t * 9 + j) * 0.5 * u, y - j - 1, c)
        if self.glint:  # light running down the blade
            gx, y0, y1 = self.glint
            gy = y0 + ((t * 0.5) % 1.6) * (y1 - y0)
            for j in range(-2, 3):
                _px(f, gx, gy + j, np.array([1, 1, 1], np.float32), 0.9 - abs(j) * 0.3)
        return np.clip(f * 255, 0, 255).astype(np.uint8)


# =========================================================================== duel
class Duel(World):
    def __init__(self, seed: int, height: int, mood: str, season: str = "summer"):
        super().__init__(seed, height, mood)
        rng = self.rng
        self.season = season
        self.sound = "battle"
        backdrop = str(rng.choice(["castle", "castle", "none", "windmill"]))
        self.bg = Scene(seed, height, mood=mood, subject=backdrop, season=season)
        self.horizon, self.ground_y, self.shore = self.bg.horizon, self.bg.ground_y, None
        self.tint = self.bg.tint
        gy = int(np.median(self.bg.ground_y))
        self.fy = gy + int((height - gy) * 0.55)
        self.lone = rng.random() < 0.3
        self.sil = rgb("#16121c") if mood in ("sunset", "dusk", "night") else None
        i, j = rng.choice(len(KNIGHT_COLS), 2, replace=False)
        self.cols = (KNIGHT_COLS[i], KNIGHT_COLS[j])
        self.capes = (str(rng.choice(["#6a1a1a", "#1a2a5a", "#3a3a3a"])), None)
        self.cx = int(W * rng.uniform(0.4, 0.6))
        self.P = rng.uniform(3.2, 3.8)  # length of one exchange of blows
        self.focus = (self.cx, self.fy - 30)
        self.fx = ["embers"] if mood in ("sunset", "night", "dusk") and rng.random() < 0.6 else \
            (["fog"] if mood in ("overcast", "dawn") else ["motes"])
        if self.lone:
            self.events = []
            return
        self.clashes, t = [], 0.0
        while t < 26:
            self.clashes.append(t + 0.38 * self.P)
            self.clashes.append(t + 0.86 * self.P)
            t += self.P
        self.events = [(c, "clang") for c in self.clashes] + [(c - 0.16, "whoosh") for c in self.clashes] + \
            [(c + 0.05, "step") for c in self.clashes]

    def _pose(self, t):
        """Sword angles, lunges and leans for both knights at time t."""
        ph = (t % self.P) / self.P
        guard = -0.75

        def attack(p, start):  # wind-up, strike, recover
            u = (p - start) / 0.3
            if u < 0 or u > 1:
                return guard, 0.0
            if u < 0.55:
                return guard + (-2.4 - guard) * _ease(u / 0.55), 0.0
            if u < 0.7:
                return -2.4 + (0.35 + 2.4) * _ease((u - 0.55) / 0.15), 3.0 * _ease((u - 0.55) / 0.15)
            return 0.35 + (guard - 0.35) * _ease((u - 0.7) / 0.3), 3.0 * (1 - _ease((u - 0.7) / 0.3))

        def block(p, start):
            u = (p - start) / 0.3
            if 0.4 < u < 0.85:
                k = _ease(min(1, (u - 0.4) / 0.15)) * (1 - _ease(max(0, (u - 0.7) / 0.15)))
                return guard + (-1.45 - guard) * k, -2.0 * k
            return guard, 0.0

        a1, l1 = attack(ph, 0.08)
        b2, m2 = block(ph, 0.08)
        a2, l2 = attack(ph, 0.56)
        b1, m1 = block(ph, 0.56)
        A = (a1 if 0.08 <= ph < 0.38 else b1, l1 + m1)
        B = (a2 if 0.56 <= ph < 0.86 else b2, l2 + m2)
        return A, B

    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.bg.render(t).astype(np.float32)
        bob = math.sin(t * 2.2) * 0.6
        if self.lone:
            d = 1 if self.cx < W / 2 else -1
            draw_knight(f, self.cx, self.fy, d, math.pi / 2 - 0.1, self.cols[0], self.sil, t, cape=self.capes[0])
            return np.clip(f, 0, 255).astype(np.uint8)
        (aA, lA), (aB, lB) = self._pose(t)
        sway = math.sin(t * TAU / (self.P * 2)) * 3
        xA, xB = self.cx - 27 + sway * 2, self.cx + 27 + sway * 2
        draw_knight(f, xA, self.fy + bob * 0.3, 1, aA, self.cols[0], self.sil, t, lean=lA, stride=1 + bob,
                    cape=self.capes[0])
        draw_knight(f, xB, self.fy - bob * 0.3, -1, aB, self.cols[1], self.sil, t + 1, lean=lB, stride=1 - bob)
        for c in self.clashes:  # sparks and a flash where the blades meet
            dt = t - c
            if 0 <= dt < 0.45:
                px, py = (xA + xB) / 2, self.fy - 50
                rng = np.random.default_rng(int(c * 100))
                for _ in range(16):
                    ang, sp = rng.uniform(0, TAU), rng.uniform(14, 40)
                    x = px + math.cos(ang) * sp * dt
                    y = py + math.sin(ang) * sp * dt + 30 * dt * dt
                    _px(f, x, y, np.array([255, 236, 160], np.float32), max(0.0, 1 - dt / 0.45))
                if dt < 0.07:
                    f = f * 0.85 + 255 * 0.15
                    for k in range(-3, 4):
                        _px(f, px + k, py, np.array([255, 255, 255], np.float32))
                        _px(f, px, py + k, np.array([255, 255, 255], np.float32))
        return np.clip(f, 0, 255).astype(np.uint8)


# =========================================================================== realms
REALM_SKIES = [
    ["#0e0a26", "#24164e", "#4e2a72", "#9a4a86", "#f0a07a"],
    ["#04141e", "#0c3444", "#1a6266", "#4ea082", "#d0e49a"],
    ["#140818", "#3a1238", "#7a2048", "#d0504a", "#ffc070"],
    ["#060c1e", "#101e46", "#24407a", "#4a7ab0", "#b0d8f0"],
]


class Realm(World):
    def __init__(self, seed: int, height: int):
        super().__init__(seed, height, "realm")
        rng, H = self.rng, height
        self.kind = str(rng.choice(["islands", "portal", "grid"]))
        self.sound = "realm"
        sky = REALM_SKIES[int(rng.integers(0, len(REALM_SKIES)))]
        self.sky = _gradient(H, sky, 0, int(H * 0.8))
        neb = noise(rng, W, H, 50, 40, octaves=4)
        tint = rgb(str(rng.choice(["#ff70c0", "#60e0ff", "#b080ff"])))
        a = (np.clip((neb - 0.55) * 1.6, 0, 0.45) * (np.arange(H)[:, None] < H * 0.7))[..., None]
        a = np.where(a > bayer(H, W)[..., None] * 0.25, a, 0)
        self.sky = self.sky * (1 - a) + tint * a
        self.stars = [(int(rng.integers(0, W)), int(rng.integers(0, int(H * 0.65))), rng.uniform(0.3, 1),
                       rng.uniform(1, 4), rng.uniform(0, 6.3)) for _ in range(110)]
        self.events = [(None, "drone")] + [(float(t), "chime") for t in sorted(rng.uniform(1, 24, int(rng.integers(5, 9))))]
        getattr(self, "_setup_" + self.kind)()

    # ------------------------------------------------------------ floating islands under a ringed planet
    def _setup_islands(self):
        rng, H = self.rng, self.H
        px, py, r = rng.uniform(0.2, 0.8) * W, rng.uniform(0.1, 0.22) * H, rng.uniform(28, 44)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - px, yy - py)
        disc = d < r
        bands = noise(rng, W, H, 200, 4, octaves=2)
        pc = rgb(str(rng.choice(["#d89a6a", "#8ab0d8", "#c8b4e8", "#e0c890"])))
        shade = np.clip(0.35 + 0.75 * ((px - xx) * 0.6 + (py - yy) * 0.8) / r, 0.15, 1.1)
        planet = pc * (0.75 + 0.4 * bands[..., None]) * shade[..., None]
        ring = np.abs(np.hypot((xx - px) / 1.0, (yy - py) / 0.28) - r * 1.55) < 2.2
        front = ring & ((yy > py) | ~disc)
        self.sky[disc] = planet[disc]
        self.sky[front] = self.sky[front] * 0.3 + rgb("#f0e0c0") * 0.7
        self.islands = []
        for k in range(int(rng.integers(3, 6))):
            w = int(rng.uniform(18, 46)) if k else int(rng.uniform(46, 64))
            x = int(rng.uniform(10, W - w - 10))
            y = int(H * rng.uniform(0.42, 0.7)) if k else int(H * 0.6)
            self.islands.append((self._island(w, rng), x, y, rng.uniform(0, 6.3), rng.uniform(0.5, 1.0)))
        self.islands.sort(key=lambda i: i[2])
        # a sea of clouds far below
        sea = int(H * 0.8)
        cl = noise(rng, W, H, 34, 9, octaves=3)
        y = np.arange(H)[:, None]
        lit = rgb("#ffffff") * 0.55 + self.sky[sea - 1, W // 2] * 0.45
        shade = rgb("#ffffff") * 0.25 + self.sky[sea - 1, W // 2] * 0.6
        dens = cl + np.clip((y - sea) / (H - sea), 0, 1) * 0.6 - 0.25
        m = (y >= sea - 10) & (dens > 0.45 + bayer(H, W) * 0.06)
        top = (y >= sea - 10) & (dens > 0.45) & (dens < 0.55)
        self.sky[m] = shade
        self.sky[top & m] = lit
        self.sea = sea
        big = self.islands[-1]
        self.fall = (big[1] + int(big[0].shape[1] * rng.uniform(0.25, 0.75)), big[2] + 4)
        self.focus = (big[1] + big[0].shape[1] // 2, big[2])
        self.fx = ["sparkles", "motes"]
        self.events.append((None, "waterfall"))

    def _island(self, w, rng):
        h = int(w * 0.9)
        img = np.zeros((h, w, 4), np.float32)
        top = 4
        grass = rgb(str(rng.choice(["#4a9a3a", "#6a5aa0", "#3a8a7a"])))
        grass_l = grass * 1.3
        rock, rock_d = rgb("#6a5a52"), rgb("#43383a")
        for y in range(h):
            if y < top:
                half = w / 2 - (top - y) * 1.5
                c = grass_l if y == 0 else grass
            else:
                half = (w / 2) * (1 - ((y - top) / (h - top)) ** 0.7) + rng.uniform(-1.2, 1.2)
                c = rock if (y // 3) % 2 else rock_d
            x0, x1 = int(w / 2 - half), int(w / 2 + half)
            if x1 > x0:
                img[y, max(0, x0):min(w, x1), :3] = c
                img[y, max(0, x0):min(w, x1), 3] = 1
                if y >= top:
                    img[y, max(0, x0):max(0, x0) + 2, :3] = c * 1.25
        return img

    def _draw_islands(self, f, t):
        for img, x, y, ph, sp in self.islands:
            yo = y + math.sin(t * sp + ph) * 2.5
            h, w = img.shape[:2]
            y0 = int(round(yo))
            ys, xs = slice(max(0, y0), min(self.H, y0 + h)), slice(max(0, x), min(W, x + w))
            sub = img[ys.start - y0:ys.stop - y0, xs.start - x:xs.stop - x]
            a = sub[..., 3:4]
            f[ys, xs] = f[ys, xs] * (1 - a) + sub[..., :3] * a
            if w > 30:  # a tree on top of the big ones
                cx = x + w // 2 + int(w * 0.15)
                _rect(f, cx, y0 - 8, cx + 2, y0 + 1, rgb("#4a3424"))
                for dx, dy, r in ((0, -12, 6), (-4, -9, 4), (4, -9, 4)):
                    for yy in range(-r, r + 1):
                        for xx in range(-r, r + 1):
                            if xx * xx + yy * yy <= r * r:
                                c = rgb("#5ab048") if yy < 0 and xx < 0 else rgb("#3a8a32")
                                _px(f, cx + 1 + dx + xx, y0 + dy + yy, c)
        fx, fy = self.fall
        big = self.islands[-1]
        fy = int(fy + math.sin(t * big[4] + big[3]) * 2.5) + big[0].shape[0] // 3
        end = self.sea + 2
        for y in range(fy, end):
            for k in range(3):
                v = ((y * 0.35 - t * 9 + k * 2.1) % 4) < 2.2
                c = rgb("#d8f0ff") if v else rgb("#8ac0e8")
                a = 0.85 * (1 - (y - fy) / (end - fy + 1)) ** 0.5
                _px(f, fx + k - 1, y, c, a)

    # ------------------------------------------------------------ a portal among ruined pillars
    def _setup_portal(self):
        rng, H = self.rng, self.H
        hz = int(H * 0.64)
        self.horizon = hz
        ground = noise(rng, W, H, 10, 4, octaves=3)
        gcol = rgb(str(rng.choice(["#2a2236", "#22302e", "#30262a"])))
        yy = np.arange(H)[:, None]
        g = (yy >= hz)
        depth = np.clip((yy - hz) / (H - hz), 0, 1)
        self.sky[g[:, 0]] = (gcol * (0.6 + 0.6 * ground[..., None]) * (0.6 + 0.5 * depth[..., None]))[g[:, 0]]
        self.pcol = rgb(str(rng.choice(["#9a5aff", "#3ae0c8", "#ff7a3a", "#ff5a9a"])))
        self.pc = (W / 2, hz - 34)
        self.pr = 30
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.pang = np.arctan2(yy - self.pc[1], (xx - self.pc[0]) * 1.0)
        self.prad = np.hypot(xx - self.pc[0], (yy - self.pc[1]) * 0.8)
        self.pglow = np.clip(1 - self.prad / 120, 0, 1) ** 2
        stone, stone_d = rgb("#7a7488"), rgb("#4e4a5a")
        for k, s in enumerate((1.0, 0.72, 0.52, 0.38)):  # pillars receding toward the portal
            for side in (-1, 1):
                x = W / 2 + side * (24 + 70 * s)
                base = hz + int(60 * s)
                tall = int(70 * s * (rng.uniform(0.45, 1) if rng.random() < 0.5 else 1))
                pw = max(3, int(9 * s))
                x0 = int(x - pw / 2)
                self.sky[base - tall:base, x0:x0 + pw] = stone * (0.55 + 0.4 * s)
                self.sky[base - tall:base, x0 + pw - max(1, pw // 3):x0 + pw] = stone_d * (0.55 + 0.4 * s)
                self.sky[base - 2:base, x0 - 1:x0 + pw + 1] = stone_d
                if tall > 60 * s * 0.98:
                    self.sky[base - tall - 2:base - tall, x0 - 2:x0 + pw + 2] = stone
        self.runes = [rng.uniform(0, TAU) for _ in range(8)]
        self.focus = (W // 2, int(self.pc[1]))
        self.fx = ["sparkles", "embers"] if rng.random() < 0.5 else ["sparkles"]
        self.events.append((None, "hum"))

    def _draw_portal(self, f, t):
        f += self.pglow[..., None] * self.pcol * (0.5 + 0.12 * math.sin(t * 2))
        m = self.prad < self.pr
        sw = np.sin(self.pang * 4 + self.prad * 0.35 - t * 3) * 0.5 + 0.5
        core = np.clip(1 - self.prad / self.pr, 0, 1)
        col = self.pcol * (0.4 + 0.6 * sw[..., None]) + 255 * core[..., None] ** 2 * 0.7
        f[m] = col[m]
        ring = np.abs(self.prad - self.pr) < 1.4
        f[ring] = np.minimum(255, self.pcol * 1.6 + 60)
        cx, cy = self.pc
        for k, ph in enumerate(self.runes):  # runes circling the portal
            a = ph + t * 0.5
            x, y = cx + math.cos(a) * (self.pr + 9), cy + math.sin(a) * (self.pr + 9) * 0.8
            v = 0.6 + 0.4 * math.sin(t * 3 + k)
            for dx, dy in ((0, -1), (0, 0), (0, 1), (-1, -1 if k % 2 else 1), (1, 0 if k % 3 else -1)):
                _px(f, x + dx, y + dy, np.minimum(255, self.pcol * 1.5 + 40), v)
        for k in range(14):  # motes drawn into the portal
            u = ((t * 0.25 + k / 14) % 1)
            a = k * 2.4 + t * 0.8
            r = (1 - u) * 90 + self.pr
            _px(f, cx + math.cos(a) * r, cy + math.sin(a) * r * 0.8, np.minimum(255, self.pcol * 1.4 + 50), u)

    # ------------------------------------------------------------ neon grid world
    def _setup_grid(self):
        rng, H = self.rng, self.H
        hz = int(H * 0.6)
        self.horizon = hz
        self.sky = _gradient(H, ["#05030f", "#14082e", "#3a0f52", "#8a1a6a", "#ff4a8a"], 0, hz)
        sun_r = rng.uniform(26, 36)
        sx, sy = W / 2 + rng.uniform(-30, 30), hz - sun_r * 0.55
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.hypot(xx - sx, yy - sy)
        sun = (d < sun_r) & (yy < hz)
        u = np.clip((yy - (sy - sun_r)) / (2 * sun_r), 0, 1)
        sc = rgb("#ffe070") * (1 - u[..., None]) + rgb("#ff4a8a") * u[..., None]
        gap = (yy > sy) & (((yy - sy) % 6) < (1 + (yy - sy) / sun_r * 3))
        sun &= ~gap
        self.sky[sun] = sc[sun]
        ridge = hz - (noise(rng, W, 4, 18, 4, octaves=2)[1] * 34).astype(int)
        mount = (yy >= ridge[None, :]) & (yy < hz)
        self.sky[mount] = rgb("#14081e")
        edge = (np.abs(yy - ridge[None, :]) < 1) & (yy < hz)
        self.sky[edge] = rgb("#ff4ad0") * 0.8
        self.sky[yy[:, 0] >= hz] = rgb("#08030f")
        self.line = rgb(str(rng.choice(["#3af0ff", "#ff4ad0", "#9a6aff"])))
        self.shapes = [(rng.uniform(0.2, 0.3) * W, H * rng.uniform(0.3, 0.42), rng.uniform(16, 22), "cube", rng.uniform(0, 6)),
                       (rng.uniform(0.7, 0.8) * W, H * rng.uniform(0.28, 0.4), rng.uniform(18, 24), "octa", rng.uniform(0, 6))]
        self.focus = (W // 2, hz)
        self.fx = ["sparkles"] if rng.random() < 0.5 else []
        self.events.append((None, "hum"))

    def _draw_grid(self, f, t):
        H, hz = self.H, self.horizon
        vx = W / 2
        for k in range(-12, 13):  # lines running to the vanishing point
            _line(f, vx + k * 7, hz, vx + k * 60, H, self.line, 0.55)
        off = (t * 0.9) % 1
        for k in range(1, 16):  # lines rushing toward us
            z = k - off
            if z <= 0.05:
                continue
            y = hz + 110 / z
            if y < H:
                _rect(f, 0, y, W, y + 1, self.line, min(1.0, 0.25 + 0.6 / z))
        for x, y, s, kind, ph in self.shapes:
            a, b = t * 0.6 + ph, t * 0.4 + ph
            if kind == "cube":
                P = [(i, j, k) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
                E = [(p, q) for p in range(8) for q in range(p + 1, 8) if sum(P[p][m] != P[q][m] for m in range(3)) == 1]
            else:
                P = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
                E = [(p, q) for p in range(6) for q in range(p + 1, 6) if p // 2 != q // 2]
            pts = []
            for px_, py_, pz in P:
                x1 = px_ * math.cos(a) - pz * math.sin(a)
                z1 = px_ * math.sin(a) + pz * math.cos(a)
                y1 = py_ * math.cos(b) - z1 * math.sin(b)
                pts.append((x + x1 * s, y + y1 * s + math.sin(t + ph) * 3))
            for p, q in E:
                _line(f, *pts[p], *pts[q], np.minimum(255, self.line * 1.2 + 40))

    # ------------------------------------------------------------ frame
    def render(self, t: float = 0.0) -> np.ndarray:
        f = self.sky.copy()
        for x, y, b, sp, ph in self.stars:
            if f[y, x].sum() < 200:
                v = b * (0.55 + 0.45 * math.sin(t * sp + ph))
                f[y, x] = f[y, x] * (1 - v) + np.array([250, 246, 230]) * v
        getattr(self, "_draw_" + self.kind)(f, t)
        return np.clip(f, 0, 255).astype(np.uint8)


__all__ = ["Dungeon", "Duel", "Realm", "World", "draw_knight", "SEASONS"]
