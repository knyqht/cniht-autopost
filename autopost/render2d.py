"""2D pixel-art posts and reels: pixel landscapes that always carry some life (an animal, birds,
fireflies...) and often an expressive natural event (shooting stars, aurora, lightning, a rainbow, sun
rays, a campfire); a cozy room at night; or game-like worlds (the knight's fights, quiet days and the
princess he cannot stay with, caves of gems and gold, other-worlds). Background effects, weather, a film-style grade, mood-matched music and sound."""
from __future__ import annotations

import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import imageio_ffmpeg
import numpy as np
from PIL import Image

from . import audio, overlay
from .art import SCALE, SEASONS, Scene, upscale
from .effects import Effects
from .living import Life
from .ps2 import cinematic_grade, weather
from .knight_scenes import ENDINGS, Duel, KnightRoom, Rest, Vista
from .knight_tales import Campfire, Farewell, Fishing, LapCat, Stream
from .caves import Cave
from .princess import Balcony, Memory, Parting
from .pixels import W as LOW, fine
from .realms import Realm, World
from .vigils import Butterfly, FarLight, Flower, Oak, Valley
from .visions import Embrace, Mist, Shield, Solace, Tomb
from .room2d import Room

POST_SIZE = (1080, 1350)
REEL_SIZE = (1080, 1920)
FPS = 24
# how often each kind of world comes up when the quote doesn't ask for one (the rest are landscapes)
WORLD_ODDS = {"room": 0.04, "knight": 0.38, "dungeon": 0.06, "realm": 0.06, "castle": 0.05}
# The knight's scene comes from the quote: its "knight" list in quotes.json names the ones that fit what it says.
# Fights by how they end (mercy, win, rise, fists, slain), then his other days, dark and calm.
TALES = {"stream": Stream, "farewell": Farewell, "lapcat": LapCat, "fishing": Fishing, "campfire": Campfire, "rest": Rest,
         "parting": Parting, "balcony": Balcony, "memory": Memory,   # the princess he loves and cannot stay with
         "embrace": Embrace, "mist": Mist, "shield": Shield, "tomb": Tomb, "solace": Solace,   # nights when she is only light, and one when she is not
         "butterfly": Butterfly, "flower": Flower, "farlight": FarLight, "valley": Valley, "oak": Oak}   # him alone
KNIGHT = [*ENDINGS, *TALES, "vista", "knight_room"]

SOUND_MOOD = {"golden": "golden", "sunset": "sunset", "dusk": "sunset", "night": "night", "dawn": "spring",
              "overcast": "foggy", "autumn": "autumn"}
GRADE = {"dungeon": (1.02, 0.99, 0.98), "realm": (1.0, 0.98, 1.05), "golden": (1.06, 1.0, 0.9), "sunset": (1.08, 0.97, 0.9), "dusk": (1.02, 0.97, 1.02),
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


# Indian seasons by month (the account's time zone is India); half the reels follow the real season.
MONTH_SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "summer", 5: "summer", 6: "summer",
                7: "monsoon", 8: "monsoon", 9: "monsoon", 10: "autumn", 11: "autumn"}
NOT_IN = {  # life that doesn't belong in a season
    "winter": {"butterflies", "fireflies", "blossom", "rainbow", "lightning"},
    "autumn": {"blossom", "fireflies"},
    "monsoon": {"butterflies", "blossom"},
    "summer": {"blossom"},
    "spring": set(),
}
SCENERY = ["house", "cabin", "fox_fence", "fox", "lighthouse", "boat", "windmill", "bridge", "pier", "tent",
           "train", "bench", "castle", "sword_stone", "none", "none",
           "waterfall", "ruins", "great_tree", "flower_field", "village", "lanterns"]


def pick_season(rng, mood: str) -> str:
    if mood == "autumn":
        return "autumn"
    if rng.random() < 0.5:
        return MONTH_SEASON[datetime.now(ZoneInfo("Asia/Kolkata")).month]
    return str(rng.choice(SEASONS))


def pick_world(rng, quote: dict) -> str:
    hints = quote.get("worlds") or []
    if hints and rng.random() < 0.6:
        return str(rng.choice(hints))
    r = rng.random()
    for world, p in WORLD_ODDS.items():
        if r < p:
            return world
        r -= p
    return "land"


def make_scene(quote: dict, seed: int, height: int):
    sc = _make_scene(quote, seed, height)
    if not isinstance(sc, Room):
        sc.effects = Effects(sc.fx, height, 216, seed, sc.tint) if sc.fx else None
    return sc


def _make_scene(quote: dict, seed: int, height: int):
    rng = np.random.default_rng(seed)
    mood = str(rng.choice(quote.get("moods") or ["golden"]))
    season = pick_season(rng, mood)
    world = quote.get("force_world") or pick_world(rng, quote)
    if world == "knight":
        world = str(rng.choice(quote.get("knight") or KNIGHT))
    dur = reel_duration(quote["text"]) + 0.2
    if world == "room":
        sc = Room(seed, height, season)
        sc.life, sc.season = None, season
        return sc
    if world == "dungeon":
        return Cave(seed, height, dur)
    if world == "vista":
        return Vista(seed, height, dur)
    if world == "knight_room":
        return KnightRoom(seed, height, season, dur)
    if world in TALES:  # these need open grass or water: no snow, no downpour
        sc = TALES[world](seed, height, "golden" if mood == "overcast" else mood, "autumn" if season in ("winter", "monsoon") else season, dur)
        if world == "farewell" and rng.random() < 0.5:
            sc.weather = "leaves"
        return sc
    if world == "realm":
        return Realm(seed, height, dur)
    if world in ENDINGS:
        if rng.random() < 0.15:
            return Duel(seed, height, "dungeon", season, dur, world)
        sc = Duel(seed, height, "golden" if mood == "autumn" else mood, season, dur, world)
        if season == "winter" and rng.random() < 0.6:
            sc.weather = "snow"
        elif season == "autumn" and rng.random() < 0.6:
            sc.weather = "leaves"
        elif season == "monsoon" and rng.random() < 0.4:
            sc.weather = "rain"
        return sc
    subjects = [s for s in (quote.get("subjects") or []) if s not in ("figure", "tree_figure")]
    if world == "castle":
        subject = str(rng.choice(["castle", "castle", "sword_stone"]))
    else:
        places = [s for s in SCENERY if not (s == "lanterns" and (mood not in ("sunset", "dusk", "night") or season == "monsoon"))
                  and not (s == "flower_field" and season in ("autumn", "winter"))]
        subject = str(rng.choice(subjects)) if subjects and rng.random() < 0.4 else str(rng.choice(places))
    sc = Scene(seed, height, mood=mood, subject=subject, season=season)
    animals, small, events = LIFE.get(mood, LIFE["golden"])
    banned = NOT_IN[season]
    small = [k for k in small if k not in banned]
    events = [e for e in events if e not in banned]
    if season == "spring":
        events = events + ["blossom"]
    if season == "monsoon" and mood in ("overcast", "dusk", "night", "sunset"):
        events = events + ["lightning"]
    if subject == "tent":
        events = ["campfire"]
    elif subject in ("ruins", "great_tree", "flower_field", "village", "lanterns"):  # the place itself is the event
        events = [e for e in events if e not in ("campfire", "lamppost")] or [None]
        animals = [a for a in animals if a != "owl"] or ["cat"]
    kinds = []
    if sc.shore is not None and rng.random() < 0.6:
        kinds.append("ducks")
    if "fox" not in subject and subject != "flower_field" and (not kinds or rng.random() < 0.4):
        kinds.append(str(rng.choice(animals)))
    if small and rng.random() < 0.75:
        kinds.append(str(rng.choice(small)))
    ev = rng.choice(events) if events else None
    if ev:
        kinds.append(str(ev))
    if season == "winter":
        sc.weather = "snow" if rng.random() < (0.8 if mood == "overcast" else 0.5) else None
    elif season == "monsoon":
        sc.weather = "rain" if rng.random() < (0.9 if mood == "overcast" else 0.55) else None
    elif season == "autumn":
        sc.weather = "leaves" if rng.random() < 0.75 else None
    else:
        sc.weather = "rain" if mood == "overcast" and rng.random() < 0.45 else None
    if "lightning" in kinds:
        sc.weather = "rain"
    if "rainbow" in kinds and sc.weather in ("rain", "snow"):
        sc.weather = None
    if sc.weather == "rain":
        kinds = [k for k in kinds if k not in ("butterflies", "fireflies", "shooting_stars", "aurora", "campfire")]
    sc.life = Life(sc, rng, kinds)
    if season == "monsoon" and (mood in ("dusk", "night", "overcast") or sc.weather == "rain"):
        sc.life.events.append((None, "frogs"))
    if subject == "train":
        sc.life.events.append((None, "train"))
    sc.life.events += sc.sounds
    sc.fx = []
    r = rng.random()
    if mood in ("dawn", "overcast") and r < 0.4:
        sc.fx.append("fog")
    elif mood in ("golden", "dawn", "autumn") and r < 0.5 and sc.weather is None:
        sc.fx.append("rays" if r < 0.25 else "motes")
    elif mood in ("night", "dusk") and r < 0.3 and sc.weather is None:
        sc.fx.append("sparkles")
    if "campfire" in kinds or subject == "tent":
        sc.fx.append("embers")
    return sc


def finish(scene, low, t, seed):
    """Life, weather and grade on the low-res frame, then a crisp pixel upscale."""
    f = low.astype(np.float32) / 255
    n = f.shape[1] // LOW
    g0 = f[::n, ::n]                  # what falls or floats through the air keeps the scenery's big pixels
    g = g0.copy()
    if scene.life:
        g = scene.life.draw(g, t)
    if getattr(scene, "effects", None):
        g = scene.effects.draw(g, t)
    if scene.weather:
        g = weather(g, scene.weather, t, seed)
    f = g if n == 1 else f + fine(g - g0)
    f = cinematic_grade(f, GRADE.get(scene.mood), f.shape[1], bloom=0.3)
    return upscale(np.clip(f * 255 + 0.5, 0, 255).astype(np.uint8))


def render_post(quote: dict, seed: int, out: Path, handle: str) -> Path:
    W, H = POST_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    img = overlay.compose(finish(sc, sc.render(1.0), 1.0, seed), [
        overlay.watermark_layer(handle, W, H, False),
        overlay.text_layer(quote["text"], W, H, False),
        overlay.author_layer(quote["text"], quote["author"], W, H, False),
    ])
    Image.fromarray(img).save(out, "JPEG", quality=94, subsampling=0)
    return out


TYPE_START, CPS, HOLD, FADE = 0.25, 18.0, 13.2, 0.5


def reel_duration(text: str) -> float:
    """Text starts at once, then a long hold so the quote and the scene can breathe (17 to 25 s)."""
    return float(np.clip(TYPE_START + len(text) / CPS + HOLD + FADE, 17, 25))


def _sound(sc):
    if isinstance(sc, Room):
        return "room_night", "none", [(None, "rain")] if sc.raining else []
    if isinstance(sc, World):
        events = list(sc.events)
        if sc.weather == "rain":
            events.append((None, "rain"))
        return sc.sound, "none", events
    smood = SOUND_MOOD.get(sc.mood, "golden")
    night = sc.mood in ("night", "dusk")
    if sc.season == "winter":
        smood = "winter_night" if night else "snow"
    elif not night and sc.mood != "sunset":
        smood = {"spring": "spring", "summer": smood, "monsoon": "monsoon", "autumn": "autumn"}[sc.season]
    if sc.weather in ("rain", "snow"):
        smood = sc.weather if not (night and sc.weather == "snow") else "winter_night"
    events = [e for e in sc.life.events if not (e == (None, "rain") and smood == "rain")]
    water = sc.shore is not None and "ducks" not in sc.life.kinds
    return smood, "water" if water else "none", events


def render_reel(quote: dict, seed: int, out: Path, handle: str, library_chance: float = 0.6) -> Path:
    W, H = REEL_SIZE
    sc = make_scene(quote, seed, H // SCALE)
    text = quote["text"]
    dur = reel_duration(text)
    frames = int(dur * FPS)
    type_start, cps = TYPE_START, CPS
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
        author_at = type_start + len(text) / cps + 0.3
        author_full = overlay.author_layer(text, quote.get("author", ""), W, H, True)
        for i in range(frames):
            t = i / FPS
            n = min(int(max(0, t - type_start) * cps), len(text))
            if n != last_n:
                txt = overlay.text_layer(text, W, H, True, visible=n) if n else None
                last_n = n
            fade = float(np.clip((dur - t) / FADE, 0, 1))  # text fades out so the loop restarts cleanly
            if txt is not None and fade < 1:
                txt = txt.copy()
                txt.putalpha(txt.getchannel("A").point(lambda v, k=fade: int(v * k)))
                last_n = -1
            a = float(np.clip((t - author_at) / 0.6, 0, 1)) * fade  # the author fades in once the quote is typed
            auth = None if a <= 0 else author_full if a >= 1 else \
                overlay.author_layer(text, quote.get("author", ""), W, H, True, a)
            base = finish(sc, sc.render(t), t, seed)
            p.stdin.write(overlay.compose(base, [wm] + ([txt] if txt else []) + ([auth] if auth else [])).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return out


def cover_offset_ms(text: str, hook: bool = True) -> int:
    return int((reel_duration(text) - 1.5) * 1000)
