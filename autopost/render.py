"""Turn a quote into a finished post image (JPEG 1080x1350) or reel (MP4 1080x1920),
using low-poly 3D scenes with a PS2-era look."""
from __future__ import annotations

import multiprocessing as mp
import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from . import audio, overlay
from .ps2_scene import build

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24

# the quote bank's moods were written for the pixel style; map them to 3D moods
MOOD_MAP = {"golden": ["golden", "spring"], "sunset": ["sunset"], "dusk": ["sunset", "night"],
            "night": ["night"], "dawn": ["foggy", "spring"], "overcast": ["foggy", "rain", "snow"],
            "autumn": ["autumn"]}
SUBJECT_HINT = {"fox": "pet_fox", "fox_fence": "pet_fox", "boat": "feed_ducks", "lighthouse": "sit_grass",
                "house": "window_drink", "cabin": "window_drink", "figure": "walk", "tree_figure": "bench"}
# which of his activities fit each weather
FITS = {
    "golden": ["walk", "bench", "bench_drink", "pet_cat", "pet_fox", "feed_ducks", "birdwatch", "drink", "sit_grass"],
    "spring": ["walk", "bench", "pet_cat", "pet_fox", "feed_ducks", "birdwatch", "sit_grass", "drink"],
    "sunset": ["walk", "bench", "bench_drink", "sit_grass", "drink", "pet_fox", "feed_ducks", "window_drink"],
    "autumn": ["walk", "bench_drink", "pet_cat", "pet_fox", "birdwatch", "drink", "sit_grass"],
    "foggy": ["walk", "bench", "drink", "pet_fox", "feed_ducks", "window_drink"],
    "night": ["walk", "bench", "sit_grass", "computer", "computer", "window_drink"],
    "snow": ["walk", "bench", "bench_drink", "drink", "pet_fox", "window_drink", "computer"],
    "rain": ["walk", "drink", "window_drink", "window_drink", "computer"],
}


def pick(quote: dict, seed: int):
    rng = np.random.default_rng(seed)
    moods = [m for q in (quote.get("moods") or ["golden"]) for m in MOOD_MAP.get(q, ["golden"])]
    mood = str(rng.choice(moods))
    hints = [SUBJECT_HINT[s] for s in quote.get("subjects") or [] if s in SUBJECT_HINT]
    hints = [h for h in hints if h in FITS[mood]]
    if hints and rng.random() < 0.5:
        activity = str(rng.choice(hints))
    else:
        activity = str(rng.choice(FITS[mood]))
    return mood, activity


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    mood, activity = pick(quote, seed)
    sc = build(seed, H, mood, activity)
    img = overlay.compose(sc.frame(0, seed), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


def reel_duration(text: str) -> float:
    return float(np.clip(2.5 + len(text) / 16 + 4.0, 9, 16))


# ---- parallel frame rendering (each worker builds the same deterministic scene)
_SC = None


HOOK_DUR = 2.6  # seconds of opening hook before the quote starts typing


def _init(seed, mood, activity):
    global _SC
    _SC = build(seed, REEL_SIZE[1], mood, activity)
    _SC.intro = HOOK_DUR + 0.6


def _frame(args):
    i, seed = args
    return _SC.frame(i / FPS, seed + i)


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    mood, activity = pick(quote, seed)
    text = quote["text"]
    hook = quote.get("hook", "")
    lead = HOOK_DUR if hook else 0.0
    dur = reel_duration(text) + lead
    frames = int(dur * FPS)
    type_start, cps = 0.8 + lead, 17.0
    hook_words = hook.split()
    wm = overlay.watermark_layer(handle, W, H, True)
    indoor_mood = ("room_night" if mood in ("night", "sunset", "rain", "foggy") else "room_day") \
        if activity in ("computer", "window_drink") else mood

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        audio.soundtrack(wav, dur + 0.2, seed, indoor_mood, activity, type_start + len(text) / cps, library_chance,
                         hook_at=0.05 if hook else None)
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(wav), "-map", "0:v", "-map", "1:a", "-t", f"{dur:.2f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last_n, txt, last_h, hl = -1, None, None, None
        workers = max(1, (os.cpu_count() or 2))
        with mp.get_context("spawn").Pool(workers, _init, (seed, mood, activity)) as pool:
            for i, base in enumerate(pool.imap(_frame, [(i, seed) for i in range(frames)], chunksize=4)):
                t = i / FPS
                n = min(int(max(0, t - type_start) * cps), len(text))
                if n != last_n:
                    txt = overlay.text_layer(text, W, H, True, visible=n) if n else None
                    last_n = n
                layers = [wm] + ([txt] if txt else [])
                if hook and t < HOOK_DUR:
                    per = 0.16  # each word lands 0.16 s after the last
                    nw = min(len(hook_words), int(t / per) + 1)
                    pop = min(1.0, (t - (nw - 1) * per) / 0.09) if nw < len(hook_words) or t < len(hook_words) * per else 1.0
                    alpha = min(1.0, (HOOK_DUR - t) / 0.35)
                    key = (nw, round(pop, 1), round(alpha, 2))
                    if key != last_h:
                        hl, last_h = overlay.hook_layer(hook, W, H, nw, alpha, pop), key
                    layers.append(hl)
                frame = overlay.compose(base, layers)
                p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str, hook: bool = True) -> int:
    return int((reel_duration(text) + (HOOK_DUR if hook else 0) - 1.5) * 1000)


# ---- renderer switch: config.toml `renderer = "2d"` (pixel landscapes, no character) or "3d"
def _renderer():
    try:
        import tomllib
        cfg = tomllib.loads((Path(__file__).resolve().parent.parent / "config.toml").read_text("utf8"))
        return cfg.get("renderer", "2d")
    except Exception:
        return "2d"


if _renderer() == "2d":
    from .render2d import cover_offset_ms, reel_duration, render_post, render_reel  # noqa: F401,F811
