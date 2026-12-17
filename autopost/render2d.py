"""2D pixel-art posts and reels (no people): pixel landscapes that always carry some life (an animal,
birds, fireflies...) and often an expressive natural event (shooting stars, aurora, lightning, a
rainbow, sun rays, a campfire), or now and then a cozy room at night with a window and a desktop.
Weather, a film-style grade, mood-matched music and ambient sound."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from . import audio, overlay
from .art import SCALE, Scene, upscale
from .living import Life
from .ps2 import cinematic_grade, weather
from .room2d import Room

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24
ROOM_CHANCE = 0.22

SOUND_MOOD = {"golden": "golden", "sunset": "sunset", "dusk": "sunset", "night": "night", "dawn": "spring",
              "overcast": "foggy", "autumn": "autumn"}
GRADE = {"golden": (1.06, 1.0, 0.9), "sunset": (1.08, 0.97, 0.9), "dusk": (1.02, 0.97, 1.02),
         "night": (0.95, 0.98, 1.08), "dawn": (1.04, 0.99, 0.96), "overcast": (0.98, 1.0, 1.03),
         "autumn": (1.06, 0.99, 0.9)}

# what can live in each mood: (animals, small life, events/props)
LIFE = {
    "golden": (["cat", "rabbit", "deer"], ["butterflies", "birds"], ["sunrays", "blossom", "rainbow", None]),
    "dawn": (["deer", "rabbit", "cat"], ["birds", "butterflies"], ["sunrays", "blossom", None]),
    "sunset": (["deer", "cat", "rabbit"], ["birds"], ["sunrays", "campfire", None]),
    "autumn": (["deer", "rabbit", "cat"], ["birds"], ["sunrays", None]),
    "overcast": (["deer", "rabbit"], ["birds"], ["lightning", "lightning", "rainbow", None]),
    "dusk": (["deer", "owl", "cat"], ["fireflies"], ["shooting_stars", "campfire", "lamppost"]),
    "night": (["owl", "owl", "cat"], ["fireflies"], ["shooting_stars", "aurora", "campfire", "lamppost"]),
}


def make_scene(quote: dict, seed: int, height: int):
    rng = np.random.default_rng(seed)
    if rng.random() < ROOM_CHANCE:
        sc = Room(seed, height)
        sc.life = None
        return sc
    mood = str(rng.choice(quote.get("moods") or ["golden"]))
    subjects = [s for s in (quote.get("subjects") or []) if s not in ("figure", "tree_figure")]
    subject = str(rng.choice(subjects)) if subjects and rng.random() < 0.5 else \
        str(rng.choice(["house", "cabin", "fox_fence", "fox", "lighthouse", "boat", "none", "none", "none"]))
    sc = Scene(seed, height, mood=mood, subject=subject)
    animals, small, events = LIFE.get(mood, LIFE["golden"])
    kinds = []
    if sc.shore is not None and rng.random() < 0.6:
        kinds.append("ducks")
    if "fox" not in subject and (not kinds or rng.random() < 0.4):
        kinds.append(str(rng.choice(animals)))
    if rng.random() < 0.75:
        kinds.append(str(rng.choice(small)))
    ev = rng.choice(events)
    if ev:
        kinds.append(str(ev))
    sc.weather = {"overcast": rng.choice(["rain", "snow", None]), "autumn": "leaves"}.get(mood)
    if "lightning" in kinds:
        sc.weather = "rain"
    if "rainbow" in kinds and sc.weather in ("rain", "snow"):
        sc.weather = None
    if mood == "night" and sc.weather is None and "aurora" not in kinds and rng.random() < 0.2:
        sc.weather = "snow"
    sc.life = Life(sc, rng, kinds)
    return sc


def finish(scene, low, t, seed):
    """Life, weather and grade on the low-res frame, then a crisp pixel upscale."""
    f = low.astype(np.float32) / 255
    if scene.life:
        f = scene.life.draw(f, t)
    if scene.weather:
        f = weather(f, scene.weather, t, seed)
    f = cinematic_grade(f, GRADE.get(scene.mood), f.shape[1], bloom=0.3)
    return upscale(np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8))


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    img = overlay.compose(finish(sc, sc.render(1.0), 1.0, seed), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


def reel_duration(text: str) -> float:
    return float(np.clip(2.5 + len(text) / 16 + 4.0, 9, 16))


def _sound(sc):
    if isinstance(sc, Room):
        return "room_night", "none", [(None, "rain")] if sc.raining else []
    smood = SOUND_MOOD.get(sc.mood, "golden")
    if sc.weather in ("rain", "snow"):
        smood = sc.weather
    events = [e for e in sc.life.events if not (e == (None, "rain") and smood == "rain")]
    water = sc.shore is not None and "ducks" not in sc.life.kinds
    return smood, "water" if water else "none", events


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    text = quote["text"]
    dur = reel_duration(text)
    frames = int(dur * FPS)
    type_start, cps = 0.8, 17.0
    wm = overlay.watermark_layer(handle, W, H, True)
    smood, act, events = _sound(sc)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        audio.soundtrack(wav, dur + 0.2, seed, smood, act, type_start + len(text) / cps, library_chance,
                         hook_fx=events)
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
            base = finish(sc, sc.render(t), t, seed)
            p.stdin.write(overlay.compose(base, [wm] + ([txt] if txt else [])).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str, hook: bool = True) -> int:
    return int((reel_duration(text) - 1.5) * 1000)
