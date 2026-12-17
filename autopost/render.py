"""Turn a quote into a finished post image (JPEG 1080x1350) or reel (MP4 1080x1920)."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from . import audio, overlay
from .art import Scene, upscale

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24


def make_scene(quote: dict, seed: int, height: int) -> Scene:
    rng = np.random.default_rng(seed)
    mood = rng.choice(quote.get("moods") or ["golden"])
    subjects = quote.get("subjects")
    subject = rng.choice(subjects) if subjects and rng.random() < 0.7 else None
    return Scene(seed, height, mood=str(mood), subject=subject and str(subject))


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    scene = make_scene(quote, seed, H // 5)
    img = overlay.compose(upscale(scene.render(0)), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


def reel_duration(text: str) -> float:
    return float(np.clip(2.5 + len(text) / 16 + 4.0, 9, 16))


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    rng = np.random.default_rng(seed + 7)
    scene = make_scene(quote, seed, H // 5)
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
            track = audio.synth(Path(tmp) / "a.wav", dur + 0.5, seed, scene.mood)
            a_in = ["-i", str(track)]
        af = f"afade=t=in:d=1,afade=t=out:st={dur - 1.8:.2f}:d=1.8,aresample=48000"
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               *a_in, "-map", "0:v", "-map", "1:a", "-af", af, "-t", f"{dur:.2f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last_n, txt = -1, None
        for i in range(frames):
            t = i / FPS
            n = int(max(0, t - type_start) * cps)
            n = min(n, len(text))
            if n != last_n:
                txt = overlay.text_layer(text, W, H, True, visible=n) if n else None
                last_n = n
            layers = [wm] + ([txt] if txt else [])
            frame = overlay.compose(upscale(scene.render(t)), layers)
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str) -> int:
    return int((reel_duration(text) - 1.5) * 1000)
