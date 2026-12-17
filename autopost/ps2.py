"""Low-poly 3D scenes with an early-2000s console look (PS2 style).

A tiny numpy software rasterizer: Gouraud lighting, perspective-correct
low-res textures (nearest sampling), z-buffer, distance fog. Rendered at
360 px wide, colour-quantized with ordered dithering, upscaled 3x and softened.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageFilter

from .art import bayer, noise

LOW_W = 540  # internal width; frames are upscaled 2x to 1080


def nrm(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)


def c(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def roty(a):
    ca, sa = math.cos(a), math.sin(a)
    return np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])


def rotx(a):
    ca, sa = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])


def rotz(a):
    ca, sa = math.cos(a), math.sin(a)
    return np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])


# ------------------------------------------------------------------ primitives (V, F)
def sphere(seg=8, rings=6):
    V = [(0, 1, 0)]
    for r in range(1, rings):
        th = math.pi * r / rings
        for s in range(seg):
            ph = 2 * math.pi * s / seg
            V.append((math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)))
    V.append((0, -1, 0))
    F = []
    for s in range(seg):
        F.append((0, 1 + (s + 1) % seg, 1 + s))
    for r in range(rings - 2):
        a, b = 1 + r * seg, 1 + (r + 1) * seg
        for s in range(seg):
            s2 = (s + 1) % seg
            F += [(a + s, a + s2, b + s), (a + s2, b + s2, b + s)]
    last = len(V) - 1
    base = 1 + (rings - 2) * seg
    for s in range(seg):
        F.append((base + s, base + (s + 1) % seg, last))
    return np.array(V, float), np.array(F)


def cone(seg=6):
    V = [(0, 1, 0)] + [(math.cos(2 * math.pi * s / seg), 0, math.sin(2 * math.pi * s / seg)) for s in range(seg)] + [(0, 0, 0)]
    F = [(0, 1 + (s + 1) % seg, 1 + s) for s in range(seg)] + [(seg + 1, 1 + s, 1 + (s + 1) % seg) for s in range(seg)]
    return np.array(V, float), np.array(F)


def cylinder(seg=6):
    V = [(math.cos(2 * math.pi * s / seg), y, math.sin(2 * math.pi * s / seg)) for y in (0, 1) for s in range(seg)]
    F = []
    for s in range(seg):
        s2 = (s + 1) % seg
        F += [(s, s2, seg + s), (s2, seg + s2, seg + s)]
    for s in range(1, seg - 1):
        F += [(0, s, s + 1), (seg, seg + s + 1, seg + s)]
    return np.array(V, float), np.array(F)


def box():
    V = np.array([(x, y, z) for x in (-1, 1) for y in (0, 1) for z in (-1, 1)], float)
    F = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
                  (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return V, F


def rbox(e=0.35):
    """Rounded box spanning x,z in [-1,1] and y in [0,1] (a squashed superellipsoid)."""
    V, F = sphere(12, 8)
    V = np.sign(V) * np.abs(V) ** e
    V[:, 1] = (V[:, 1] + 1) / 2
    return V, F


def head():
    """Sphere shaped into a head: narrower jaw, slight chin, flatter back."""
    V, F = sphere(18, 14)
    V = V.copy()
    y = V[:, 1]
    low = np.clip(-y, 0, 1)
    V[:, 0] *= 1 - 0.32 * low ** 1.4
    V[:, 2] *= np.where(V[:, 2] > 0, 0.95, 1 - 0.12 * low ** 2)
    V[:, 1] *= np.where(y < 0, 1.08, 1.0)
    return V, F


def torso():
    """Rounded torso: narrower waist, broader chest, sloped shoulders, slight chest curve."""
    V, F = rbox(0.42)
    V = V.copy()
    y = V[:, 1]
    V[:, 0] *= 0.8 + 0.2 * np.clip(y / 0.75, 0, 1) - 0.12 * np.clip((y - 0.85) / 0.15, 0, 1)
    V[:, 2] *= 0.88 + 0.12 * np.sin(np.pi * np.clip(y * 1.1, 0, 1))
    return V, F


def rhead():
    """Rounded cylinder (a toy-figure head): circular in plan, flat-ish top and bottom."""
    V, F = sphere(20, 12)
    V = V.copy()
    th = np.arccos(np.clip(V[:, 1], -1, 1))
    hr = np.abs(np.sin(th)) ** 0.28
    yy = np.sign(np.cos(th)) * np.abs(np.cos(th)) ** 0.28
    d = V[:, [0, 2]]
    n = np.linalg.norm(d, axis=1, keepdims=True)
    d = np.where(n > 1e-9, d / np.maximum(n, 1e-9), 0)
    V[:, 0], V[:, 2], V[:, 1] = d[:, 0] * hr, d[:, 1] * hr, yy
    return V, F


PRIMS = {"rhead": rhead(), "bbox": rbox(0.14), "torso": torso(), "head": head(), "sphere": sphere(), "sphere_lo": sphere(6, 4), "sphere_hi": sphere(16, 12), "cone": cone(),
         "cone8": cone(8), "cyl": cylinder(), "cyl12": cylinder(12), "box": box(), "rbox": rbox(),
         "rbox_soft": rbox(0.6)}

# ------------------------------------------------------------------ moods
MOODS = {
    "golden": dict(zen="#3f73c4", hor="#f2c48c", sun=(0.9, 0.22), sun_col=(1.05, 0.88, 0.62), amb="#6f7590",
                   fog=(30, 120), grass="#5e8f34", grass2="#7aa63e", cloud="#fff1dc", trees="round"),
    "sunset": dict(zen="#3b3168", hor="#ff9a5a", sun=(0.15, 0.07), sun_col=(1.1, 0.62, 0.38), amb="#6a5272",
                   fog=(25, 110), grass="#4d6e2e", grass2="#6b8436", cloud="#ffb98a", trees="mixed"),
    "foggy": dict(zen="#97a7b4", hor="#d4d8d8", sun=(0.6, 0.5), sun_col=(0.55, 0.55, 0.55), amb="#a6aab0",
                  fog=(4, 42), grass="#557a4c", grass2="#6a8c58", cloud="#e6e8e8", trees="pine"),
    "night": dict(zen="#050a1e", hor="#1c2a52", sun=(-0.4, 0.5), sun_col=(0.38, 0.48, 0.75), amb="#1f2848",
                  fog=(18, 90), grass="#2e4a3a", grass2="#3a5a44", cloud="#3a4a72", trees="pine", moon=True),
    "snow": dict(zen="#6f8fbf", hor="#e4e8f0", sun=(1.2, 0.35), sun_col=(1.0, 0.97, 0.92), amb="#8a96b0",
                 fog=(20, 100), grass="#e6eaf2", grass2="#ffffff", cloud="#ffffff", trees="pine", snow=True),
    "spring": dict(zen="#2f6fd6", hor="#bfe0f4", sun=(-0.8, 0.6), sun_col=(1.05, 1.0, 0.9), amb="#7a8aa0",
                   fog=(35, 140), grass="#5f9c33", grass2="#86c04a", cloud="#ffffff", trees="round", flowers=True),
    "autumn": dict(zen="#5a8ad0", hor="#f2cc9c", sun=(0.7, 0.25), sun_col=(1.05, 0.86, 0.62), amb="#7a7286",
                   fog=(28, 120), grass="#8a8436", grass2="#a89a44", cloud="#fff0dc", trees="autumn", leaves=True),
    "rain": dict(zen="#3e4854", hor="#76828c", sun=(0.4, 0.8), sun_col=(0.42, 0.45, 0.5), amb="#7c8590",
                 fog=(8, 55), grass="#46663a", grass2="#557544", cloud="#5d6670", trees="mixed", rain=True),
    "room_day": dict(zen="#7aa8e0", hor="#cfe2f2", sun=(-1.2, 0.5), sun_col=(0.75, 0.7, 0.6), amb="#9a948c",
                     fog=(60, 200), grass="#5f9c33", grass2="#86c04a", cloud="#ffffff", trees="round", indoor=True),
    "room_night": dict(zen="#06091a", hor="#18234a", sun=(-1.2, 0.5), sun_col=(0.12, 0.14, 0.22), amb="#2e3048",
                       fog=(60, 200), grass="#2e4a3a", grass2="#3a5a44", cloud="#3a4a72", trees="pine", indoor=True, moon=True),
}


class World:
    def __init__(self):
        self.P, self.N, self.C, self.UV, self.T, self.E = [], [], [], [], [], []

    def add(self, V, F, col, smooth=True, tex=-1, uv=None, emit=False):
        """V (n,3) world verts, F (m,3); col: rgb, (n,3) per vertex or (m,3) per face."""
        V = np.asarray(V, float)
        F = np.asarray(F)
        tri = V[F]
        fn = nrm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))
        if smooth:
            vn = np.zeros_like(V)
            for k in range(3):
                np.add.at(vn, F[:, k], fn)
            n = nrm(vn)[F]
        else:
            n = np.repeat(fn[:, None], 3, 1)
        col = np.asarray(col, float)
        if col.ndim == 1:
            cc = np.broadcast_to(col, (len(F), 3, 3))
        elif len(col) == len(V) and len(col) != len(F):
            cc = col[F]
        else:
            cc = np.repeat(col[:, None], 3, 1)
        if uv is None:
            uvs = np.zeros((len(F), 3, 2))
        else:
            uvs = np.asarray(uv, float)[F]
        self.P.append(tri)
        self.N.append(n)
        self.C.append(cc)
        self.UV.append(uvs)
        self.T.append(np.full(len(F), tex))
        self.E.append(np.full(len(F), emit))

    def prim(self, name, pos, scale, col, rot=None, smooth=True, tex=-1, emit=False, uv=None):
        V0, F = PRIMS[name]
        V = V0 * np.asarray(scale, float)
        if rot is not None:
            V = V @ rot.T
        V = V + np.asarray(pos, float)
        if callable(uv):  # uv from the primitive's own (unit) coordinates, e.g. a face map
            uv = uv(V0)
        if uv is None and tex >= 0:
            uv = np.stack([V[:, 0] + V[:, 2], V[:, 1]], 1) * (12 if tex == 5 else 2)
        self.add(V, F, col, smooth, tex, uv, emit)

    def arrays(self):
        return (np.concatenate(self.P), np.concatenate(self.N), np.concatenate(self.C),
                np.concatenate(self.UV), np.concatenate(self.T), np.concatenate(self.E))


def make_textures(rng):
    tex = []
    for cx, cy, lo, hi, oc in ((6, 6, 0.72, 1.2, 3), (5, 5, 0.68, 1.2, 3), (16, 2, 0.74, 1.14, 2),
                               (8, 1.5, 0.88, 1.1, 2), (2, 2, 0.9, 1.06, 2)):
        n = noise(rng, 32, 32, cx, cy, octaves=oc)
        tex.append(lo + (hi - lo) * n)
    # heathered grey with uneven darker stripes (like the reference jacket)
    stripes = 0.86 + 0.2 * noise(rng, 32, 32, 10, 3, octaves=2)
    for r0, wd, dk in ((1, 2, 0.55), (6, 1, 0.68), (11, 3, 0.5), (17, 1, 0.65), (21, 2, 0.55), (27, 2, 0.6)):
        stripes[r0:r0 + wd] *= dk + 0.12 * noise(rng, 32, wd, 4, 2, octaves=1)
    tex.append(stripes)
    tex.append(0.93 + 0.07 * noise(rng, 32, 32, 6, 6, octaves=2))
    hair = 0.75 + 0.5 * noise(rng, 32, 32, 24, 1.5, octaves=2)
    tex.append(hair)
    from .ps2_face import blocky_face_texture, face_texture
    tex.append(face_texture())
    tex.append(blocky_face_texture())
    return tex  # 0 grass, 1 rock, 2 wood/bark, 3 water, 4 fur, 5 jacket stripes, 6 plaster, 7 hair, 8 face (RGB), 9 blocky face (RGB)


# ------------------------------------------------------------------ renderer
def render(world, cam, W, H, mood, textures, rng, t=0.0, dyn=None):
    if not hasattr(world, "_sky"):
        world._sky = dict(cl=noise(rng, 256, 256, 9, 9, octaves=5), seed=int(rng.integers(1 << 30)))
        world._arr = world.arrays()
    srng = np.random.default_rng(world._sky["seed"])
    m = MOODS[mood]
    eye, target, fov = cam
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    fwd = nrm(target - eye)
    right = nrm(np.cross([0, 1, 0], fwd))
    up = np.cross(fwd, right)
    fy = (H / 2) / math.tan(math.radians(fov) / 2)

    # --- sky
    ys, xs = np.mgrid[0:H, 0:W] + 0.5
    d = nrm(fwd[None, None] + ((xs - W / 2) / fy)[..., None] * right - ((ys - H / 2) / fy)[..., None] * up)
    el = np.clip(d[..., 1], -1, 1)
    zen, hor = c(m["zen"]), c(m["hor"])
    tg = np.clip(el / 0.55, 0, 1) ** 0.6
    img = hor * (1 - tg[..., None]) + zen * tg[..., None]
    az, se = m["sun"]
    sdir = nrm(np.array([math.sin(az) * math.cos(se), math.sin(se), math.cos(az) * math.cos(se)]))
    cosang = d @ sdir
    if m.get("moon"):
        img += (cosang > 0.9992)[..., None] * (c("#f2ecd4") - img)
        st = (srng.random((H, W)) < 0.004) & (el > 0.05)
        tw = srng.uniform(0.3, 1, (H, W)) * (0.75 + 0.25 * np.sin(t * srng.uniform(1, 4, (H, W)) + srng.uniform(0, 6, (H, W))))
        img[st] = c("#f4f0ff") * tw[st][:, None]
    else:
        glow = np.clip((cosang - 0.9) / 0.1, 0, 1) ** 3
        img = img + glow[..., None] * (np.array(m["sun_col"]) * 0.5)
        img[cosang > 0.9985] = np.clip(np.array(m["sun_col"]) * 1.1, 0, 1)
    cl = world._sky["cl"]
    ue = np.maximum(el, 0.04)
    fu = (d[..., 0] / ue * 34 + t * 1.2) % 256
    fv = (d[..., 2] / ue * 34) % 256
    u0, v0 = fu.astype(int), fv.astype(int)
    du, dv = fu - u0, fv - v0
    u1, v1 = (u0 + 1) % 256, (v0 + 1) % 256
    samp = (cl[v0, u0] * (1 - du) + cl[v0, u1] * du) * (1 - dv) + (cl[v1, u0] * (1 - du) + cl[v1, u1] * du) * dv
    dens = np.clip((samp - 0.55) / 0.07, 0, 1) * np.clip((el - 0.03) / 0.1, 0, 1)
    core = np.clip((samp - 0.6) / 0.2, 0, 1)  # thicker middles read darker underneath: gives clouds volume
    shade = (1.0 - 0.22 * core + 0.12 * np.clip(cosang, 0, 1))[..., None]
    cloud_col = np.clip(c(m["cloud"]) * shade + hor * 0.08 * core[..., None], 0, 1)
    img = img * (1 - dens[..., None] * 0.95) + cloud_col * dens[..., None] * 0.95
    fog_col = hor * 0.75 + zen * 0.1 + 0.15 * c(m["cloud"])
    if mood == "foggy":
        fog_col = hor

    # --- geometry
    P, N, C, UV, T, E = world._arr
    if dyn is not None and dyn.P:
        P, N, C, UV, T, E = (np.concatenate([a, b]) for a, b in zip((P, N, C, UV, T, E), dyn.arrays()))
    # two-sided lighting: flip normals that face away from the camera
    N = N * np.sign(np.sum(N * (eye - P), -1, keepdims=True) + 1e-9)
    sun_col = np.array(m["sun_col"])
    amb = c(m["amb"])
    diff = np.clip(N @ sdir, 0, 1)[..., None]
    hemi = (0.8 + 0.3 * N[..., 1:2])
    lit = C * (amb * hemi + diff * sun_col)
    for lp, lc, lr in getattr(world, "lights", []):
        L = np.asarray(lp) - P
        dist = np.linalg.norm(L, axis=-1, keepdims=True)
        lam = np.clip(np.sum(N * L, -1, keepdims=True) / (dist + 1e-9), 0, 1) * 0.6 + 0.4
        lit = lit + C * np.asarray(lc) * lam * np.clip(1 - dist / lr, 0, 1) ** 2
    V = nrm(eye - P)
    Hv = nrm(V + sdir)
    spec = np.clip(np.sum(N * Hv, -1, keepdims=True), 0, 1) ** 28 * 0.22
    rim = (1 - np.clip(np.sum(N * V, -1, keepdims=True), 0, 1)) ** 3
    lit = lit + spec * sun_col + rim * (0.25 * hor + 0.12 * sun_col) * (0.4 + 0.6 * C.mean(-1, keepdims=True))
    lit = np.where(E[:, None, None], C, lit)
    rel = P - eye
    VV = np.stack([rel @ right, rel @ up, rel @ fwd], -1)  # view space (T,3,3)
    near = 0.05
    inside = VV[..., 2] > near
    full = inside.all(1)
    part = inside.any(1) & ~full
    ev, ec, eu, et = [], [], [], []
    for i in np.nonzero(part)[0]:  # clip triangles crossing the near plane
        poly = []
        for a_ in range(3):
            b_ = (a_ + 1) % 3
            za, zb_ = VV[i, a_, 2], VV[i, b_, 2]
            if za > near:
                poly.append((VV[i, a_], lit[i, a_], UV[i, a_]))
            if (za > near) != (zb_ > near):
                f = (near + 1e-4 - za) / (zb_ - za)
                poly.append((VV[i, a_] + (VV[i, b_] - VV[i, a_]) * f, lit[i, a_] + (lit[i, b_] - lit[i, a_]) * f,
                             UV[i, a_] + (UV[i, b_] - UV[i, a_]) * f))
        for k in range(1, len(poly) - 1):
            tri = (poly[0], poly[k], poly[k + 1])
            ev.append([q[0] for q in tri])
            ec.append([q[1] for q in tri])
            eu.append([q[2] for q in tri])
            et.append(T[i])
    VV, lit, UV, T = VV[full], lit[full], UV[full], T[full]
    if ev:
        VV = np.concatenate([VV, np.array(ev)])
        lit = np.concatenate([lit, np.array(ec)])
        UV = np.concatenate([UV, np.array(eu)])
        T = np.concatenate([T, np.array(et)])
    vx, vy, vz = VV[..., 0], VV[..., 1], VV[..., 2]
    sx = W / 2 + vx / vz * fy
    sy = H / 2 - vy / vz * fy
    ok = (sx.max(1) >= 0) & (sx.min(1) < W) & (sy.max(1) >= 0) & (sy.min(1) < H)
    zbuf = np.full((H, W), np.inf)
    for i in np.nonzero(ok)[0]:
        x0, x1 = max(int(sx[i].min()), 0), min(int(sx[i].max()) + 1, W - 1)
        y0, y1 = max(int(sy[i].min()), 0), min(int(sy[i].max()) + 1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        ax, bx, cx = sx[i]
        ay, by, cy = sy[i]
        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(area) < 1e-9:
            continue
        w0 = ((cx - bx) * (Y - by) - (cy - by) * (X - bx)) / area
        w1 = ((ax - cx) * (Y - cy) - (ay - cy) * (X - cx)) / area
        w2 = 1 - w0 - w1
        msk = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not msk.any():
            continue
        z0, z1, z2 = vz[i]
        iz = w0 / z0 + w1 / z1 + w2 / z2
        z = 1 / iz
        zb = zbuf[y0:y1 + 1, x0:x1 + 1]
        msk &= z < zb
        if not msk.any():
            continue
        a, b, cc = lit[i]
        col = (w0[..., None] * a / z0 + w1[..., None] * b / z1 + w2[..., None] * cc / z2) * z[..., None]
        if T[i] >= 0:
            tx = textures[T[i]]
            u = (w0 * UV[i, 0, 0] / z0 + w1 * UV[i, 1, 0] / z1 + w2 * UV[i, 2, 0] / z2) * z
            v = (w0 * UV[i, 0, 1] / z0 + w1 * UV[i, 1, 1] / z1 + w2 * UV[i, 2, 1] / z2) * z
            th, tw = tx.shape[:2]
            k = 8 if th == 32 else th  # 32 px textures tile; bigger ones map uv 0..1 once
            smp = tx[(v * k).astype(int) % th, (u * k).astype(int) % tw]
            col = col * (smp if smp.ndim == 3 else smp[..., None])
        reg = img[y0:y1 + 1, x0:x1 + 1]
        reg[msk] = col[msk]
        zb[msk] = z[msk]
    f0, f1 = m["fog"]
    if mood not in ("foggy", "rain"):
        f0, f1 = f0 * 1.6, f1 * 1.5
    fogf = np.clip((zbuf - f0) / (f1 - f0), 0, 1)[..., None] ** 1.2
    fogf = np.where(np.isfinite(zbuf)[..., None], fogf, 0)
    img = img * (1 - fogf) + fog_col * fogf
    world._z = zbuf
    return np.clip(img, 0, 1)


def _blur(a, r):
    if r <= 0:
        return a
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


def cinematic_grade(img, grade=None, W=540, bloom=1.0):
    """Film-style colour: bloom with red halation, filmic (ACES-like) tone curve, teal shadows and warm
    highlights, gentle highlight desaturation, lifted blacks and a soft vignette."""
    H = img.shape[0]
    Y = np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum = img @ Y
    hi = img * np.clip((lum - 0.6) / 0.4, 0, 1)[..., None]
    img = img + (_blur(hi, W / 60) * 0.18 + _blur(hi, W / 22) * np.array([0.1, 0.035, 0.01], np.float32)) * bloom
    # filmic tone curve (ACES fit) with exposure so mid-tones stay where they were
    x = np.maximum(img, 0) * 0.95
    img = np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1)
    # film contrast: deeper shadows, a steeper mid-tone slope, highlights roll off softly
    img = np.clip(img, 0, 1) ** 1.15
    img = img * img * (3 - 2 * img) * 0.55 + img * 0.45
    lum = (img @ Y)[..., None]
    # split toning: cool teal shadows, warm highlights; the mood grade sets the highlight warmth
    warm = np.array(grade or (1.04, 1.0, 0.94), np.float32)
    teal = np.array([0.9, 1.0, 1.06], np.float32)
    wsh = np.clip(1 - lum * 2.2, 0, 1)
    whi = np.clip((lum - 0.45) * 1.8, 0, 1)
    img = img * (1 + (teal - 1) * wsh * 0.8 + (warm - 1) * whi * 1.3)
    # saturation: richer mid-tones, softer in the brightest highlights
    lum = (img @ Y)[..., None]
    sat = 1.22 - 0.3 * np.clip((lum - 0.75) / 0.25, 0, 1)
    img = lum + (img - lum) * sat
    img = 0.008 + img * 0.99  # lifted, slightly milky blacks like film stock
    yy, xx = np.mgrid[0:H, 0:W]
    r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    return img * (1 - 0.3 * np.clip(r2 - 0.3, 0, 1) ** 1.2)[..., None]


def ps2_post(img, scale=None, seed=0, depth=None, focus=None, grade=None):
    """Finish a low-res frame: depth of field, bloom, colour grade, vignette,
    light dither, 2x upscale with soft filtering and faint analog noise."""
    H, W, _ = img.shape
    scale = scale if scale and W * scale >= 1000 else max(1, round(1080 / W))
    rng = np.random.default_rng(seed)
    img = img.astype(np.float32)
    if depth is not None and focus:
        z = np.where(np.isfinite(depth), depth, 1e4)
        coc = np.clip(np.abs(1 / focus - 1 / np.maximum(z, 0.05)) * focus * 0.45, 0, 0.6)[..., None]
        b1, b2 = _blur(img, 1.0), _blur(img, 2.0)
        img = np.where(coc < 0.5, img * (1 - coc * 2) + b1 * coc * 2, b1 * (2 - coc * 2) + b2 * (coc * 2 - 1))
    img = cinematic_grade(img, grade, W)
    b = bayer(H, W)[..., None]
    q = np.floor(np.clip(img, 0, 1) * 63 + b) / 63
    q = np.clip(q * 255, 0, 255).astype(np.uint8)
    im = Image.fromarray(q).resize((W * scale, H * scale), Image.BICUBIC)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=2))
    a = np.asarray(im).astype(np.float32)
    g = rng.normal(0, 1.0, a.shape[:2])
    g = (g + np.roll(g, 1, 0) + np.roll(g, 1, 1)) / 1.7  # slightly clumped film grain, stronger in mid-tones
    a += (g * (3.2 - 2.4 * np.abs(a.mean(2) / 127.5 - 1)))[..., None]
    return np.clip(a, 0, 255).astype(np.uint8)


def weather(img, kind, t, seed):
    """2D particles drawn on the low-res frame: rain streaks, snowflakes or falling leaves."""
    if not kind:
        return img
    H, W, _ = img.shape
    rng = np.random.default_rng(seed)
    out = img.copy()
    if kind == "rain":
        n = 260
        x0, y0, sp = rng.uniform(0, W, n), rng.uniform(0, H, n), rng.uniform(260, 380, n)
        for x, y, v in zip(x0, y0, sp):
            yy = (y + v * t) % (H + 20) - 10
            xx = (x - 0.18 * v * t) % W
            for k in range(7):
                py, px = int(yy + k), int(xx - k * 0.18)
                if 0 <= py < H and 0 <= px < W:
                    out[py, px] = out[py, px] * 0.55 + np.array([0.78, 0.82, 0.88]) * 0.45
    elif kind in ("snow", "leaves"):
        n = 120 if kind == "snow" else 45
        x0, y0 = rng.uniform(0, W, n), rng.uniform(0, H, n)
        sp, ph, sz = rng.uniform(14, 34, n), rng.uniform(0, 6.3, n), rng.integers(1, 3, n)
        cols = ([np.array([1, 1, 1])] if kind == "snow" else
                [c("#d8642a"), c("#e8a030"), c("#b8401e"), c("#c8902a")])
        for i in range(n):
            yy = (y0[i] + sp[i] * t * (1 if kind == "snow" else 1.4)) % H
            xx = (x0[i] + 6 * math.sin(t * 1.3 + ph[i]) + (8 * t if kind == "leaves" else 0)) % W
            col = cols[i % len(cols)]
            out[int(yy):int(yy) + sz[i], int(xx):int(xx) + sz[i] + (kind == "leaves")] = col
    return out
