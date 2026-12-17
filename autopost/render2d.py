"""2D pixel-art posts and reels (no character): the pixel landscapes with weather, a cinematic grade,
mood-matched music and ambient sound, and an opening *visual* hook chosen to suit each quote."""
from __future__ import annotations

import math
import subprocess
import tempfile
import zlib
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from . import audio, overlay
from .art import SCALE, W as LW, Scene, upscale
from .ps2 import cinematic_grade, weather

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24
HOOK = 2.4  # seconds of visual hook before the quote starts typing

# pixel moods -> (weather particles, sound mood, colour grade)
WEATHER = {"overcast": ["rain", "snow", None], "autumn": ["leaves"], "dawn": [None], "golden": [None],
           "sunset": [None], "dusk": [None], "night": [None, None, "snow"]}
SOUND_MOOD = {"golden": "golden", "sunset": "sunset", "dusk": "sunset", "night": "night", "dawn": "spring",
              "overcast": "foggy", "autumn": "autumn"}
GRADE = {"golden": (1.06, 1.0, 0.9), "sunset": (1.08, 0.97, 0.9), "dusk": (1.02, 0.97, 1.02),
         "night": (0.95, 0.98, 1.08), "dawn": (1.04, 0.99, 0.96), "overcast": (0.98, 1.0, 1.03),
         "autumn": (1.06, 0.99, 0.9)}

# which visual hook suits a quote, by what it talks about (first match wins)
HOOK_RULES = [
    ("storm", ("abyss", "monster", "chaos", "hatred", "torment", "fury", "violent", "fight", "claws", "blood",
               "frighten", "desperation", "avenging")),
    ("timelapse", ("time", "hour", "river", "stream", "short", "change", "transformation", "ten thousand",
                   "future", "suddenly", "every day", "last", "eternity")),
    ("dawn", ("morning", "dawn", "begin", "journey", "first", "step", "rising", "risest", "work")),
    ("rise", ("heaven", "universe", "infinite", "star", "great", "spaces", "world", "nature", "wild",
              "landscape", "woods")),
    ("pixel", ("thought", "opinion", "judgement", "view", "mind", "imagination", "knows", "know", "reason",
               "learn", "seem", "consisten", "words")),
    ("iris", ("within", "thyself", "yourself", "himself", "alone", "solitude", "examine", "inward", "silent",
              "retire", "withdraw", "soul", "heart", "self")),
]
DEFAULT_HOOKS = ["zoom", "iris", "rise", "zoom"]


def hook_for(quote: dict) -> str:
    if quote.get("hook_fx"):
        return quote["hook_fx"]
    text = quote["text"].lower()
    for name, words in HOOK_RULES:
        if any(w in text for w in words):
            return name
    return DEFAULT_HOOKS[zlib.crc32(quote["id"].encode()) % len(DEFAULT_HOOKS)]


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def scene_time(name: str, t: float) -> float:
    """Timelapse hook: the world runs ~8x fast at first and settles to real time by the end of the hook."""
    if name != "timelapse":
        return t
    s = min(t, HOOK)
    return t + 7 * (HOOK / 3) * (1 - (1 - s / HOOK) ** 3)


def _crop_zoom(f, cx, cy, z):
    """Nearest-neighbour zoom by z about (cx, cy), kept inside the frame (stays crisp pixel art)."""
    if z <= 1.001:
        return f
    H, Wd = f.shape[:2]
    w, h = Wd / z, H / z
    x0 = min(max(cx - w / 2, 0), Wd - w)
    y0 = min(max(cy - h / 2, 0), H - h)
    xs = np.clip((x0 + (np.arange(Wd) + 0.5) / z).astype(int), 0, Wd - 1)
    ys = np.clip((y0 + (np.arange(H) + 0.5) / z).astype(int), 0, H - 1)
    return f[ys][:, xs]


def apply_hook(f, name, t, scene):
    """Visual hook over the first HOOK seconds, on the low-res float frame (0..1)."""
    if t >= HOOK + 0.6:
        return f
    k = ease(t / HOOK)
    H, Wd = f.shape[:2]
    fx, fy = getattr(scene, "focus", (Wd // 2, scene.horizon))
    if name == "zoom":  # start tight on the subject, pull back to the whole landscape
        f = _crop_zoom(f, fx, fy - 10, 1 + 2.2 * (1 - k))
    elif name == "rise":  # start in the sky, sink down to reveal the land
        z = 1 + 1.6 * (1 - k)
        f = _crop_zoom(f, Wd / 2, H * (0.2 + 0.3 * k), z)
    elif name == "iris":  # circle of light opens from the subject
        yy, xx = np.mgrid[0:H, 0:Wd]
        r = (np.hypot(xx - fx, (yy - fy + 10)) / max(H, Wd))
        rad = 0.04 + 1.1 * ease(t / (HOOK * 0.9))
        m = np.clip((rad - r) / 0.015, 0, 1)
        f = f * m[..., None]
    elif name == "pixel":  # the picture resolves from big blocks, like a thought coming into focus
        b = int(round(1 + 23 * (1 - ease(t / (HOOK * 0.85))) ** 1.5))
        if b > 1:
            small = f[b // 2::b, b // 2::b]
            f = np.repeat(np.repeat(small, b, 0), b, 1)[:H, :Wd]
            if f.shape[0] < H or f.shape[1] < Wd:
                f = np.pad(f, ((0, H - f.shape[0]), (0, Wd - f.shape[1]), (0, 0)), mode="edge")
    elif name == "dawn":  # night lifts into the scene: fade up from black with a warm glow
        lift = ease(t / HOOK)
        warm = np.array([1.0, 0.82, 0.62], np.float32)
        f = f * lift * (warm + (1 - warm) * lift)
    elif name == "storm":  # dark, then lightning cracks reveal the scene
        dark = 0.4 + 0.6 * ease((t - 1.3) / 1.0)
        f = f * dark * np.array([0.82, 0.9, 1.08], np.float32)
        for at in (0.15, 0.62, 1.35):
            dt = t - at
            if 0 <= dt < 0.2:  # flash (with a flicker) and a short screen shake
                fl = 1.0 if dt < 0.06 or 0.1 < dt < 0.14 else 0.45
                f = np.clip(f * (1 - 0.6 * fl) + 0.8 * fl, 0, 1)
                f = np.roll(f, (int(3 * math.sin(dt * 90)), int(2 * math.cos(dt * 70))), (0, 1))
    elif name == "timelapse":  # clouds race; a slight push-in as time slows down
        f = _crop_zoom(f, Wd / 2, H / 2, 1 + 0.35 * (1 - k))
    return f


def hook_sounds(name):
    return {"storm": [(0.15, "thunder"), (1.35, "thunder")], "zoom": [(0.0, "whoosh")],
            "rise": [(0.0, "whoosh")], "timelapse": [(0.0, "whoosh")], "pixel": [(1.6, "boom")],
            "iris": [], "dawn": []}.get(name, [])


def make_scene(quote: dict, seed: int, height: int):
    rng = np.random.default_rng(seed)
    mood = str(rng.choice(quote.get("moods") or ["golden"]))
    subjects = [s for s in (quote.get("subjects") or []) if s not in ("figure", "tree_figure")]
    subject = str(rng.choice(subjects)) if subjects and rng.random() < 0.7 else None
    if subject is None:  # no people: pick any landscape subject but the figures
        subject = str(rng.choice(["house", "cabin", "fox_fence", "fox", "lighthouse", "boat", "none", "none"]))
    sc = Scene(seed, height, mood=mood, subject=subject)
    sc.weather = rng.choice(WEATHER.get(mood, [None]))
    return sc


def finish(scene, low, t, seed, hook=None):
    """Weather, grade (and hook) on the low-res frame, then a crisp pixel upscale."""
    f = low.astype(np.float32) / 255
    if scene.weather:
        f = weather(f, scene.weather, t, seed)
    f = cinematic_grade(f, GRADE.get(scene.mood), f.shape[1], bloom=0.3)
    if hook:
        f = apply_hook(f, hook, t, scene)
    return upscale(np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8))


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    img = overlay.compose(finish(sc, sc.render(0), 0.0, seed), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


def reel_duration(text: str) -> float:
    return float(np.clip(2.5 + len(text) / 16 + 4.0, 9, 16)) + HOOK


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    hook = hook_for(quote)
    text = quote["text"]
    dur = reel_duration(text)
    frames = int(dur * FPS)
    type_start, cps = HOOK + 0.4, 17.0
    wm = overlay.watermark_layer(handle, W, H, True)
    smood = SOUND_MOOD.get(sc.mood, "golden")
    if sc.weather == "rain":
        smood = "rain"
    elif sc.weather == "snow":
        smood = "snow"
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        audio.soundtrack(wav, dur + 0.2, seed, smood, "water" if sc.shore is not None else "none",
                         type_start + len(text) / cps, library_chance, hook_fx=hook_sounds(hook))
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(wav), "-map", "0:v", "-map", "1:a", "-t", f"{dur:.2f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last_n, txt = -1, None
        for i in range(frames):
            t = i / FPS
            n = min(int(max(0, t - type_start) * cps), len(text))
            if n != last_n:
                txt = overlay.text_layer(text, W, H, True, visible=n) if n else None
                last_n = n
            base = finish(sc, sc.render(scene_time(hook, t)), t, seed, hook)
            p.stdin.write(overlay.compose(base, [wm] + ([txt] if txt else [])).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str, hook: bool = True) -> int:
    return int((reel_duration(text) - 1.5) * 1000)
