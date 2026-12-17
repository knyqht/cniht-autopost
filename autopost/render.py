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
from .ps2 import ps2_post
from .ps2_scene import ANIMALS, build

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24

# the quote bank's moods/subjects were written for the pixel style; map them to 3D scenes
MOOD_MAP = {"golden": ["golden", "spring"], "sunset": ["sunset"], "dusk": ["sunset", "night"],
            "night": ["night"], "dawn": ["foggy", "spring"], "overcast": ["foggy", "snow"],
            "autumn": ["golden", "sunset"]}
SUBJECT_MAP = {"house": "cabin", "cabin": "cabin", "fox": "fox", "fox_fence": "fox", "lighthouse": "lake",
               "boat": "ducks", "tree_figure": "deer", "figure": "meadow"}


def pick(quote: dict, seed: int):
    rng = np.random.default_rng(seed)
    moods = [m for q in (quote.get("moods") or ["golden"]) for m in MOOD_MAP.get(q, ["golden"])]
    mood = str(rng.choice(moods))
    subs = [SUBJECT_MAP[s] for s in quote.get("subjects") or [] if s in SUBJECT_MAP]
    if subs and rng.random() < 0.5:
        subject = str(rng.choice(subs))
    elif rng.random() < 0.75:
        subject = str(rng.choice(ANIMALS))
    else:
        subject = str(rng.choice(["cabin", "lake", "meadow"]))
    return mood, subject


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    mood, subject = pick(quote, seed)
    sc = build(seed, H, mood, subject)
    img = overlay.compose(ps2_post(sc.render(0), 3, seed), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


def reel_duration(text: str) -> float:
    return float(np.clip(2.5 + len(text) / 16 + 4.0, 9, 16))


# ---- parallel frame rendering (each worker builds the same deterministic scene)
_SC = None


def _init(seed, mood, subject):
    global _SC
    _SC = build(seed, REEL_SIZE[1], mood, subject)


def _frame(args):
    i, seed = args
    return ps2_post(_SC.render(i / FPS), 3, seed + i)


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    rng = np.random.default_rng(seed + 7)
    mood, subject = pick(quote, seed)
    text = quote["text"]
    dur = reel_duration(text)
    frames = int(dur * FPS)
    type_start, cps = 0.8, 17.0
    wm = overlay.watermark_layer(handle, W, H, True)

    with tempfile.TemporaryDirectory() as tmp:
        tracks = audio.library_tracks()
        if tracks and rng.random() < library_chance:
            track = tracks[int(rng.integers(0, len(tracks)))]
            start = rng.uniform(0, max(0.0, 55 - dur))  # library clips are ~60 s
            a_in = ["-ss", f"{start:.1f}", "-i", str(track)]
        else:
            track = audio.synth(Path(tmp) / "a.wav", dur + 0.5, seed, mood)
            a_in = ["-i", str(track)]
        af = f"afade=t=in:d=1,afade=t=out:st={dur - 1.8:.2f}:d=1.8,aresample=48000"
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               *a_in, "-map", "0:v", "-map", "1:a", "-af", af, "-t", f"{dur:.2f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last_n, txt = -1, None
        workers = max(1, (os.cpu_count() or 2))
        with mp.get_context("spawn").Pool(workers, _init, (seed, mood, subject)) as pool:
            for i, base in enumerate(pool.imap(_frame, [(i, seed) for i in range(frames)], chunksize=4)):
                t = i / FPS
                n = min(int(max(0, t - type_start) * cps), len(text))
                if n != last_n:
                    txt = overlay.text_layer(text, W, H, True, visible=n) if n else None
                    last_n = n
                frame = overlay.compose(base, [wm] + ([txt] if txt else []))
                p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str) -> int:
    return int((reel_duration(text) - 1.5) * 1000)
