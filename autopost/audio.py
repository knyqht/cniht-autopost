"""Reel soundtrack: music (library track or generated) + scene sound effects + dramatic accents.

Music is a library track or generated with numpy; animal voices come from real recordings in audio/sfx/.
Music styles: lofi (drums, keys, bass), piano, ambient pads, dramatic strings.
Sound effects: wind, rain, thunder, water, campfire, footsteps (synthesized); animal voices (birdsong,
crickets, frogs, owl, ducks, cat meow and purr) only from real recordings in audio/sfx/, never synthesized;
footsteps (grass/snow), computer hum/fan/keyboard/HDD, mug clink and sip,
plus a sub-boom at the start and a reverse swell into the moment the quote finishes.
"""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from .ps2_guy import DRINK_PERIOD, SET_AT, SIP_AT, WALK_HZ, typing_bursts

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "audio" / "library"
SFX = ROOT / "audio" / "sfx"  # real recordings: <kind>-NN.ogg/.mp3/.wav/.flac (see audio/sfx/CREDITS.md)
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".oga")
SR = 48000

PROGRESSIONS = {
    "warm": [[53, 57, 60, 64], [57, 60, 64, 67], [50, 53, 57, 60], [55, 59, 62, 65]],
    "calm": [[48, 52, 55, 59], [45, 48, 52, 55], [53, 57, 60, 64], [55, 59, 62, 67]],
    "wistful": [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 62], [55, 59, 62, 66]],
    "night": [[50, 53, 57, 60], [46, 50, 53, 57], [43, 46, 50, 53], [45, 49, 52, 55]],
}
MOOD_FEEL = {"golden": "warm", "autumn": "wistful", "dawn": "calm", "overcast": "wistful",
             "sunset": "wistful", "dusk": "night", "night": "night", "foggy": "wistful", "snow": "calm",
             "spring": "warm", "rain": "night", "monsoon": "wistful", "dungeon": "night", "battle": "wistful", "vista": "wistful", "rest": "calm", "realm": "calm", "winter_night": "night", "summer": "warm", "room_day": "warm", "room_night": "night"}
MOOD_STYLES = {"golden": ["lofi", "piano"], "spring": ["lofi", "piano"], "sunset": ["piano", "lofi", "dramatic"],
               "autumn": ["piano", "lofi"], "foggy": ["dramatic", "ambient"], "night": ["dramatic", "piano", "ambient"],
               "snow": ["piano", "ambient"], "rain": ["dramatic", "piano"], "monsoon": ["piano", "lofi", "ambient"],
               "winter_night": ["piano", "ambient", "dramatic"], "dungeon": ["dramatic", "ambient"],
               "battle": ["dramatic"], "vista": ["dramatic", "piano"], "rest": ["piano", "lofi"], "realm": ["ambient", "piano", "dramatic"], "summer": ["lofi", "piano"], "room_day": ["lofi"],
               "room_night": ["lofi", "dramatic"]}


# library files are named <style>-NN.mp3; which styles suit which mood
LIBRARY_FITS = {
    "golden": ("lofi", "piano", "ambient"), "spring": ("lofi", "ambient", "piano"),
    "sunset": ("piano", "cinematic", "lofi"), "autumn": ("piano", "lofi", "ambient"),
    "foggy": ("ambient", "cinematic", "piano"), "night": ("cinematic", "ambient", "piano"),
    "snow": ("piano", "ambient"), "rain": ("rain", "cinematic", "piano"),
    "dungeon": ("cinematic", "ambient"), "battle": ("cinematic",), "vista": ("cinematic", "piano"), "rest": ("lofi", "piano", "ambient"), "realm": ("ambient", "cinematic", "piano"),
    "monsoon": ("rain", "piano", "lofi"), "winter_night": ("piano", "ambient", "cinematic"), "summer": ("lofi", "piano", "ambient"),
    "room_day": ("lofi", "piano"), "room_night": ("lofi", "rain", "cinematic"),
}


def library_tracks() -> list[Path]:
    if not LIBRARY.exists():
        return []
    return sorted(p for p in LIBRARY.rglob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac"))


# ------------------------------------------------------------------ helpers
def _hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _t(n):
    return np.arange(n) / SR


def shaped_noise(rng, n, lo=None, hi=None, slope=0.0):
    """White noise band-limited in the frequency domain (fast, no filters needed)."""
    spec = np.fft.rfft(rng.normal(0, 1, n))
    f = np.fft.rfftfreq(n, 1 / SR) + 1
    g = f ** (-slope / 2)
    if lo:
        g *= 1 / (1 + (lo / f) ** 4)
    if hi:
        g *= 1 / (1 + (f / hi) ** 4)
    x = np.fft.irfft(spec * g, n)
    return x / (np.abs(x).max() + 1e-9)


def lowpass(x, hi):
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(spec / (1 + (f / hi) ** 4), len(x))


def smooth_env(rng, n, rate=0.5):
    k = max(2, int(n / SR * rate) + 2)
    pts = rng.uniform(0, 1, k)
    return np.interp(np.linspace(0, k - 1, n), np.arange(k), pts)


def reverb(x, rng, secs=1.6, decay=3.0, wet=0.35):
    L = int(SR * secs)
    ir = rng.normal(0, 1, L) * np.exp(-_t(L) * decay)
    ir[0] = 0
    ir /= np.abs(ir).sum() / 6
    n = len(x)
    size = 1 << int(np.ceil(np.log2(n + L)))
    w = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:n]
    return x * (1 - wet) + w * wet


def place(buf, snd, at, gain=1.0):
    s = int(at * SR)
    if s >= len(buf) or s < 0:
        return
    e = min(len(buf), s + len(snd))
    buf[s:e] += snd[:e - s] * gain


def adsr(n, a=0.01, r=0.3):
    t = _t(n)
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))


# ------------------------------------------------------------------ music
def _keys(m, L, rng, bright=1.0):
    t = _t(L)
    f = _hz(m)
    x = sum(np.sin(2 * np.pi * f * k * t * (1 + rng.uniform(-0.0008, 0.0008))) * (0.6 ** k) * (bright if k > 1 else 1)
            for k in range(1, 6))
    return x * adsr(L, 0.004, 0.9) * (1 + 0.15 * np.sin(2 * np.pi * 5 * t))


def _piano(m, L, rng):
    t = _t(L)
    f = _hz(m)
    x = sum(np.sin(2 * np.pi * f * k * np.sqrt(1 + 0.0004 * k * k) * t) * (0.55 ** k) * np.exp(-t * (1.2 + 0.6 * k))
            for k in range(1, 8))
    return x * np.minimum(1, t / 0.003)


def _string(m, n, rng):
    t = _t(n)
    f = _hz(m)
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t + rng.uniform(0, 6))
    ph = 2 * np.pi * f * np.cumsum(vib) / SR
    return sum(np.sin(k * ph) / k for k in range(1, 9))


def music(style, dur, seed, mood):
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    prog = PROGRESSIONS[MOOD_FEEL.get(mood, "calm")]
    shift = int(rng.integers(-2, 3))
    out = np.zeros(n)
    if style == "lofi":
        bpm = rng.uniform(72, 86)
        beat = 60 / bpm
        bars = int(dur / (4 * beat)) + 1
        kick = np.sin(2 * np.pi * np.cumsum(np.linspace(110, 45, int(0.25 * SR))) / SR) * adsr(int(0.25 * SR), 0.002, 0.12)
        snare = (shaped_noise(rng, int(0.2 * SR), 1500, 7000) * 0.7 +
                 np.sin(2 * np.pi * 190 * _t(int(0.2 * SR))) * 0.4) * adsr(int(0.2 * SR), 0.001, 0.07)
        hat = shaped_noise(rng, int(0.06 * SR), 6000, None) * adsr(int(0.06 * SR), 0.001, 0.02)
        for b in range(bars):
            chord = prog[b % len(prog)]
            t0 = b * 4 * beat
            for m_ in chord:
                place(out, _keys(m_ + shift, int(4 * beat * SR), rng, 0.6), t0 + rng.uniform(0, 0.03), 0.09)
            bass = np.sin(2 * np.pi * _hz(chord[0] + shift - 12) * _t(int(2 * beat * SR))) * adsr(int(2 * beat * SR), 0.01, 0.8)
            place(out, bass, t0, 0.28)
            place(out, bass, t0 + 2.5 * beat, 0.2)
            for k in range(4):
                place(out, kick, t0 + k * beat if k in (0, 2) else t0 + (k + 0.5) * beat * (k == 3), 0.55 if k in (0, 2) else 0.0)
            place(out, kick, t0 + 2.5 * beat, 0.35)
            for k in (1, 3):
                place(out, snare, t0 + k * beat, 0.3)
            for k in range(8):
                swing = 0.08 * beat if k % 2 else 0
                place(out, hat, t0 + k * beat / 2 + swing, 0.12 if k % 2 else 0.18)
        out = lowpass(out, 6000)
    elif style == "piano":
        seg = dur / len(prog)
        for i, chord in enumerate(prog):
            t0 = i * seg
            arp = chord + [chord[1] + 12, chord[2] + 12]
            step = seg / len(arp)
            for k, m_ in enumerate(arp):
                place(out, _piano(m_ + shift, int(3.5 * SR), rng), t0 + k * step + rng.uniform(0, 0.04), 0.16)
            place(out, _piano(chord[0] + shift - 12, int(4 * SR), rng), t0, 0.22)
        out = reverb(out, rng, 2.4, 2.2, 0.45)
    elif style == "dramatic":
        seg = dur / len(prog)
        t = _t(n)
        for i, chord in enumerate(prog):
            env = np.clip(1 - np.abs(t - (i + 0.5) * seg) / (seg * 0.85), 0, 1) ** 0.8
            for m_ in chord[:3]:
                out += env * _string(m_ + shift - 12, n, rng) * 0.05
            out += env * _string(chord[0] + shift - 24, n, rng) * 0.07
        swell = np.clip(t / dur, 0, 1) ** 1.5
        out *= 0.6 + 0.6 * swell
        out = lowpass(out, 3500)
        timp = np.sin(2 * np.pi * np.cumsum(np.linspace(70, 52, int(1.5 * SR))) / SR) * adsr(int(1.5 * SR), 0.003, 0.5)
        place(out, timp, 0.05, 0.8)
        out = reverb(out, rng, 3.0, 1.5, 0.5)
    else:  # ambient
        t = _t(n)
        seg = dur / len(prog)
        for i, chord in enumerate(prog):
            env = np.clip(1 - np.abs(t - (i + 0.5) * seg) / (seg * 0.75), 0, 1) ** 1.2
            for k, m_ in enumerate(chord):
                f = _hz(m_ + shift)
                for det in (-0.0025, 0.0025):
                    out += env * np.sin(2 * np.pi * f * (1 + det) * t + rng.uniform(0, 6)) * (0.11 - k * 0.015)
        out = reverb(out, rng, 2.0, 2.5, 0.4)
    hiss = shaped_noise(rng, n, 2000, 9000) * 0.012 + (rng.random(n) < 0.0003) * rng.normal(0, 0.2, n)
    out += hiss
    return out / (np.abs(out).max() + 1e-9)


def load_track(path, start, dur):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
           "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)
    out = np.zeros(int(dur * SR))
    out[:min(len(x), len(out))] = x[:len(out)]
    return out / (np.abs(out).max() + 1e-9)


# ------------------------------------------------------------------ real recordings
# Animal voices only ever come from real recordings: a synthesized meow or chirp sounds fake, so if
# there is no recording for an animal it stays silent.
def recordings(kind: str) -> list[Path]:
    if not SFX.exists():
        return []
    return sorted(p for p in SFX.glob(f"{kind}-*") if p.suffix.lower() in AUDIO_EXT)


def _duration(path) -> float:
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    for line in err.splitlines():
        if "Duration:" in line:
            h, m, sec = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(sec)
    return 0.0


def _decode(path, start=0.0, dur=None):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-ss", f"{start:.2f}"]
    if dur:
        cmd += ["-t", f"{dur:.2f}"]
    cmd += ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(np.float64)
    return x / (np.abs(x).max() + 1e-9)


def real_bed(kind, rng, n):
    """A looping background recording (birdsong, crickets, frogs, purring, ducks on water) n samples long,
    or None. Long files start at a random point; short ones loop with a soft crossfade."""
    files = recordings(kind)
    if not files:
        return None
    path = files[int(rng.integers(0, len(files)))]
    length = _duration(path)
    need = n / SR
    start = rng.uniform(0, length - need - 0.5) if length > need + 1 else 0.0
    x = _decode(path, start, need + 0.5)
    if len(x) < SR // 4:
        return None
    out = np.zeros(n)
    xf = min(int(0.4 * SR), len(x) // 4)
    ramp = np.linspace(0, 1, xf)
    pos = 0
    while pos < n:
        seg = x.copy()
        if pos:
            seg[:xf] *= ramp
        seg[-xf:] *= ramp[::-1]
        e = min(n, pos + len(seg))
        out[pos:e] += seg[:e - pos]
        pos += len(seg) - xf
    k = int(0.3 * SR)
    out[:k] *= np.linspace(0, 1, k)
    return out


def real_call(kind, rng, max_len=3.0):
    """One call (a meow, a hoot, a quack...) from a random recording, or None."""
    files = recordings(kind)
    if not files:
        return None
    path = files[int(rng.integers(0, len(files)))]
    whole = _decode(path)
    if not len(whole):
        return None
    # start just before one of the loudest moments, so a call never lands on the silence between hoots
    blk = int(0.1 * SR)
    rms = np.sqrt(np.convolve(whole ** 2, np.ones(blk) / blk, "same"))[::blk]
    loud = np.flatnonzero(rms >= np.percentile(rms, 90))
    s = max(0, int(rng.choice(loud)) * blk - int(0.3 * SR))
    x = whole[s:s + int(max_len * SR)].copy()
    k = min(len(x) // 4, int(0.05 * SR))
    x[:k] *= np.linspace(0, 1, k)
    x[-k:] *= np.linspace(1, 0, k)
    return x


_CLIPS: dict = {}
_LAST: dict = {}


def real_hit(kind, rng, bend=0.05):
    """One short recorded sound (a blade, a grunt, a splash) whole, or None. Never the same take twice in a
    row, and each time a touch higher or lower, so a long fight doesn't sound like a loop."""
    files = recordings(kind)
    if not files:
        return None
    if len(files) > 1 and _LAST.get(kind) in files:
        files = [f for f in files if f != _LAST[kind]]
    path = _LAST[kind] = files[int(rng.integers(0, len(files)))]
    if path not in _CLIPS:
        _CLIPS[path] = _decode(path)
    x = _CLIPS[path]
    k = 1 + rng.uniform(-bend, bend)
    return np.interp(np.arange(0, len(x) - 1, k), np.arange(len(x)), x)


def _hit(out, kind, rng, at, gain, bend=0.05):
    x = real_hit(kind, rng, bend)
    if x is None:
        return False
    place(out, x, max(at, 0.0), gain)
    return True


def _stretch(out, kind, rng, at, length, gain, fade=0.6):
    """A longer recording (breathing, bubbles, purring) from at, for length seconds, fading in and out."""
    i, n = int(max(at, 0) * SR), int(max(length, 0.5) * SR)
    n = min(n, len(out) - i)
    if n < SR // 4:
        return
    b = real_bed(kind, rng, n)
    if b is not None:
        k = min(int(fade * SR), n // 3)
        b[:k] *= np.linspace(0, 1, k)
        b[-k:] *= np.linspace(1, 0, k)
        out[i:i + n] += b * gain


def _bed(out, kind, rng, gain):
    b = real_bed(kind, rng, len(out))
    if b is not None:
        out += b * gain


def _call(out, kind, rng, at, gain):
    x = real_call(kind, rng)
    if x is not None:
        place(out, x, at, gain)


# ------------------------------------------------------------------ sound effects
def wind(rng, n, strength=1.0):
    x = shaped_noise(rng, n, 120, 900, 1.0) * 0.7 + shaped_noise(rng, n, 400, 2200, 0.5) * 0.3
    return x * (0.25 + 0.75 * smooth_env(rng, n, 0.35)) * strength


def rain(rng, n):
    x = shaped_noise(rng, n, 900, 9000, 0.3) * 0.6
    drops = (rng.random(n) < 0.004) * rng.normal(0, 1, n)
    return x + lowpass(drops, 5000) * 0.5


def thunder(rng):
    L = int(4.5 * SR)
    x = shaped_noise(rng, L, 20, 260, 1.5)
    env = np.minimum(1, _t(L) / 0.15) * np.exp(-_t(L) * 0.9) * (0.6 + 0.4 * smooth_env(rng, L, 6))
    return x * env


def water(rng, n):
    return shaped_noise(rng, n, 150, 1400, 1.0) * (0.4 + 0.6 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.35 * _t(n) + rng.uniform(0, 6))))


def footstep(rng, snow=False):
    L = int(0.16 * SR)
    x = shaped_noise(rng, L, 300 if not snow else 900, 2500 if not snow else 7000, 0.5)
    if snow:
        x *= (rng.random(L) < 0.3)
    return x * adsr(L, 0.004, 0.05)


def crackle(rng, n):
    """Campfire: low roar plus random pops."""
    out = shaped_noise(rng, n, 60, 600) * 0.25
    for s in rng.integers(0, n - 2000, int(n / SR * 9)):
        L = int(rng.integers(200, 1400))
        out[s:s + L] += shaped_noise(rng, L, 1500, 9000) * np.exp(-np.arange(L) / (L / 5)) * rng.uniform(0.4, 1.2)
    return out


def clang(rng):
    """Steel on steel: inharmonic ringing partials over a short bright hit."""
    L = int(1.6 * SR)
    t = _t(L)
    f0 = rng.uniform(480, 720)
    x = sum(np.sin(2 * np.pi * f0 * r * t + rng.uniform(0, 6)) * a * np.exp(-t * d)
            for r, a, d in ((1, 1, 3.5), (2.32, 0.7, 5), (3.87, 0.5, 7), (5.41, 0.35, 9), (6.93, 0.25, 12), (8.6, 0.2, 15)))
    hit = shaped_noise(rng, L, 1500, 9000) * np.exp(-t * 60) * 1.4
    return reverb((x * 0.6 + hit) * np.minimum(1, t / 0.001), rng, 1.0, 3.5, 0.3)


def whoosh(rng):
    L = int(0.4 * SR)
    t = _t(L)
    env = np.sin(np.pi * t / t[-1]) ** 2
    return shaped_noise(rng, L, 300, 2600, 0.5) * env


def step(rng):
    L = int(0.18 * SR)
    return shaped_noise(rng, L, 80, 900, 1.0) * adsr(L, 0.004, 0.05)


def thud(rng):
    """An armoured body or blade hitting earth: a dull blow and a short rattle of plates."""
    L = int(0.5 * SR)
    t = _t(L)
    x = np.sin(2 * np.pi * (70 - 40 * t) * t) * np.exp(-t * 16) + shaped_noise(rng, L, 60, 700, 1.0) * np.exp(-t * 22)
    for at in rng.uniform(0.0, 0.16, 5):
        i = int(at * SR)
        x[i:] += shaped_noise(rng, L - i, 1800, 6500) * np.exp(-t[:L - i] * 70) * rng.uniform(0.06, 0.16)
    return x


def scrape(rng):
    """Two blades sliding along each other."""
    L = int(1.0 * SR)
    t = _t(L)
    env = np.sin(np.pi * t / t[-1]) * (0.5 + 0.5 * smooth_env(rng, L, 9.0))
    ring = sum(np.sin(2 * np.pi * f * (1 + 0.04 * t) * t) for f in (1830, 2710, 4120)) * 0.12
    return (shaped_noise(rng, L, 2200, 7500) * 0.6 + ring) * env


def key(rng):
    L = int(0.014 * SR)
    return shaped_noise(rng, L, 1500, 7000) * adsr(L, 0.0005, 0.005) * rng.uniform(0.5, 1.0)


def drip(rng):
    """A water drop in a stone hall."""
    L = int(0.12 * SR)
    t = _t(L)
    f = np.linspace(rng.uniform(900, 1300), rng.uniform(1700, 2400), L)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 45)
    return reverb(np.concatenate([x, np.zeros(int(1.5 * SR))]), rng, 1.8, 2.0, 0.55)


def chime(rng):
    L = int(3 * SR)
    t = _t(L)
    f0 = _hz(int(rng.choice([72, 74, 76, 79, 81, 84, 86])))
    x = sum(np.sin(2 * np.pi * f0 * r * t) * a * np.exp(-t * d) for r, a, d in ((1, 1, 1.2), (2.76, 0.4, 2.5), (5.4, 0.2, 4)))
    return reverb(x * np.minimum(1, t / 0.002), rng, 2.5, 1.6, 0.5)


def drone(rng, n):
    t = _t(n)
    f = rng.uniform(48, 62)
    x = np.sin(2 * np.pi * f * t) + 0.6 * np.sin(2 * np.pi * f * 1.5 * t + 1) + 0.4 * np.sin(2 * np.pi * (f * 2 + 0.4) * t)
    return x * (0.6 + 0.4 * smooth_env(rng, n, 0.2)) + shaped_noise(rng, n, 30, 200, 1.0) * 0.5


def hum(rng, n):
    """A magical hum: a slowly beating chord of sines."""
    t = _t(n)
    f = rng.uniform(110, 150)
    return sum(np.sin(2 * np.pi * f * r * t + rng.uniform(0, 6)) * a for r, a in ((1, 1), (1.005, 0.8), (1.5, 0.5), (2.01, 0.3)))


def waterfall(rng, n):
    return shaped_noise(rng, n, 200, 6000, 0.8) * (0.85 + 0.15 * smooth_env(rng, n, 1.0))


def heartbeat(rng, L):
    """His own heart, felt more than heard: two low thumps, slower and weaker until it stops."""
    n = int(L * SR)
    out = np.zeros(n + SR)
    t, gap = 0.0, 0.78
    while t < L - 0.3:
        fade = 1 - 0.65 * t / L
        for d, a, f in ((0.0, 1.0, 52), (0.22, 0.7, 60)):
            m = int(0.22 * SR)
            u = _t(m)
            place(out, np.sin(2 * np.pi * (f - 60 * u) * u) * np.minimum(1, u / 0.012) * np.exp(-u * 17), t + d, a * fade)
        t += gap
        gap *= 1.13
    return out[:n]


# Everything a fight is made of is a real recording (see audio/sfx/CREDITS.md): kind -> layers of (recording, loudness).
# The voices ending in b are the other man's.
STRUCK = {"clang": [("steel", 0.46)], "scrape": [("scrape", 0.16)], "step": [("step", 0.13)], "plate": [("plate", 0.10)],
          "thud": [("fall", 0.34), ("plate", 0.13)], "stick": [("fall", 0.18), ("steel", 0.07)],
          "cut": [("cut", 0.34)], "punch": [("punch", 0.42)], "cloth": [("cloth", 0.10)], "splash": [("splash", 0.26)],
          "effort": [("effort", 0.17)], "effortb": [("effortb", 0.14)], "pain": [("pain", 0.32)], "painb": [("painb", 0.26)],
          "cry": [("cry", 0.30)], "cryb": [("cryb", 0.26)], "dying": [("dying", 0.30)], "gasp": [("gasp", 0.28)],
          "sigh": [("sigh", 0.20)], "sip": [("sip", 0.14)]}
VOICES = {"effort", "effortb", "pain", "painb", "cry", "cryb", "dying", "gasp", "sigh"}
STRETCHES = {"breath": 0.17, "breathslow": 0.09, "bubbles": 0.20, "purr": 0.22}
FALLBACK = {"clang": lambda g: clang(g) * 0.3, "scrape": lambda g: scrape(g) * 0.09, "step": lambda g: step(g) * 0.2,
            "thud": lambda g: thud(g) * 0.32, "stick": lambda g: thud(g) * 0.2, "sip": lambda g: sip(g) * 0.12}


def life_sounds(out, dur, rng, events):
    """Sounds for the animals and natural events in a 2D scene: (time, kind) pairs, time None = all along.
    Some last a while and carry a third value: how many seconds (or, for "peace", the mood)."""
    n = len(out)
    for at, kind, *more in events:
        if at is not None and kind in STRUCK:
            done = [_hit(out, k, rng, at, g * rng.uniform(0.8, 1.1), 0.02 if k in VOICES else 0.06) for k, g in STRUCK[kind]]
            if kind == "thud":  # the weight of him, under the rattle
                place(out, thud(rng), at, 0.14)
            if not any(done) and kind in FALLBACK:
                place(out, FALLBACK[kind](rng), at)
        elif at is not None and kind in STRETCHES:
            _stretch(out, kind, rng, at, more[0] if more else 3.0, STRETCHES[kind])
        elif kind == "heart":
            place(out, heartbeat(rng, more[0]), at, 0.42)
        elif kind == "peace":  # the noise is over, and the world is still there
            _stretch(out, "crickets" if more[0] in ("night", "dusk") else "birdsong", rng, at, dur - at, 0.0 if more[0] == "dungeon" else 0.15, 2.0)
        elif kind in ("hush", "under"):
            pass  # these change the whole mix: see soundtrack()
        elif at is None:
            if kind == "water":
                out += water(rng, n) * 0.12
            elif kind == "stream":
                _bed(out, "stream", rng, 0.12)
            elif kind == "wind":
                out += wind(rng, n, 0.8) * 0.12
            elif kind == "crackle":
                if recordings("fire"):
                    _bed(out, "fire", rng, 0.22)
                else:
                    out += crackle(rng, n) * 0.16
            elif kind == "purr":
                _bed(out, "purr", rng, 0.14)
            elif kind == "crickets":
                _bed(out, "crickets", rng, 0.14)
            elif kind in ("frogs", "birdsong", "ducks", "train"):
                _bed(out, kind, rng, 0.16)
            elif kind == "rain":
                out += rain(rng, n) * 0.22
            elif kind == "computer":
                out += computer(rng, n) * 0.08
            elif kind == "hum":
                out += hum(rng, n) * 0.035
            elif kind == "drone":
                out += drone(rng, n) * 0.05
            elif kind == "waterfall":
                out += waterfall(rng, n) * 0.07
        elif kind == "thunder":
            place(out, thunder(rng), at, 0.55)
        elif kind == "whoosh":
            place(out, whoosh(rng), at, 0.12)
        elif kind == "key":
            place(out, key(rng), at, 0.10)
        elif kind == "clink":
            place(out, clink(rng), at, 0.07)
        elif kind == "drip":
            place(out, drip(rng), at, 0.12)
        elif kind == "chime":
            place(out, chime(rng), at, 0.06)
        elif kind == "meow":
            _call(out, "meow", rng, at, 0.3)
        elif kind == "quack":
            _call(out, "duck", rng, at, 0.22)
        elif kind == "hoot":
            _call(out, "owl", rng, at, 0.28)
        elif kind == "bird":
            pass  # flying birds are covered by the birdsong bed
    return out


def computer(rng, n, typing=None):
    t = _t(n)
    out = (np.sin(2 * np.pi * 60 * t) * 0.25 + np.sin(2 * np.pi * 120 * t) * 0.12) * 0.6
    out += shaped_noise(rng, n, 80, 600, 1.0) * 0.35  # fan
    out += np.sin(2 * np.pi * 15734 * t) * 0.01  # CRT whine
    for tt in typing or []:  # key presses, timed to match his hands
        L = int(0.012 * SR)
        click = shaped_noise(rng, L, 1500, 8000) * adsr(L, 0.0005, 0.004)
        click += np.sin(2 * np.pi * rng.uniform(300, 500) * _t(L)) * adsr(L, 0.0005, 0.006) * 0.5
        place(out, click, tt, rng.uniform(0.5, 1.0))
    for _ in range(int(n / SR / 2)):  # hard-drive seeks
        L = int(0.008 * SR)
        place(out, shaped_noise(rng, L, 2000, 6000) * adsr(L, 0.0005, 0.003), rng.uniform(0, n / SR), 0.25)
    return out


def clink(rng):
    L = int(0.6 * SR)
    t = _t(L)
    return sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in ((2100, 7), (3350, 10), (5200, 14))) * 0.4


def sip(rng):
    L = int(0.45 * SR)
    return shaped_noise(rng, L, 700, 4000) * np.sin(np.pi * _t(L) / (L / SR)) ** 2


def boom(rng):
    L = int(2.5 * SR)
    t = _t(L)
    f = np.linspace(55, 28, L)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) + shaped_noise(rng, L, 20, 140) * 0.4) * np.minimum(1, t / 0.01) * np.exp(-t * 1.6)


def riser(rng, L):
    t = _t(L)
    x = shaped_noise(rng, L, 400, 9000) * (t / t[-1]) ** 3
    x += np.sin(2 * np.pi * np.cumsum(np.linspace(200, 900, L)) / SR) * (t / t[-1]) ** 4 * 0.3
    return x


def sfx(dur, seed, mood, activity, type_end):
    rng = np.random.default_rng(seed + 99)
    n = int(SR * dur)
    out = np.zeros(n)
    if mood in ("dungeon", "realm", "battle", "vista", "rest"):  # game worlds: only their own sounds, plus air
        return wind(rng, n, {"dungeon": 0.35, "realm": 0.3, "battle": 0.7, "vista": 0.9, "rest": 0.4}[mood]) * \
            {"dungeon": 0.06, "realm": 0.05, "battle": 0.12, "vista": 0.16, "rest": 0.1}[mood]
    indoor = mood.startswith("room")
    night = mood in ("night", "room_night")
    if not indoor:
        out += wind(rng, n, {"snow": 0.9, "winter_night": 0.8, "foggy": 0.7, "rain": 0.5, "autumn": 0.7}.get(mood, 0.4)) * 0.12
        if mood in ("golden", "spring", "autumn", "foggy", "snow", "summer", "monsoon") or activity == "birdwatch":
            _bed(out, "birdsong", rng, 0.12 if mood != "snow" else 0.06)
        if night or mood == "sunset":
            _bed(out, "crickets", rng, 0.12 if night else 0.06)
        if mood == "rain":
            out += rain(rng, n) * 0.25
        if activity in ("feed_ducks", "water"):
            out += water(rng, n) * 0.12
        if activity == "feed_ducks":
            for _ in range(int(rng.integers(3, 7))):
                _call(out, "duck", rng, rng.uniform(0.5, dur - 0.5), rng.uniform(0.15, 0.25))
        if activity == "walk":
            k = 0
            step = 1 / (2 * WALK_HZ)
            while k * step < dur:
                place(out, footstep(rng, mood == "snow"), k * step + 0.02, 0.35)
                k += 1
    else:
        keys = typing_bursts(seed) if activity == "computer" else None
        out += computer(rng, n, typing=keys) * (0.18 if activity == "computer" else 0.08)
        if mood == "room_night" or rng.random() < 0.4:
            out += rain(rng, n) * 0.06  # rain against the window
    if activity == "pet_cat":
        _bed(out, "purr", rng, 0.18)
        for at in sorted(rng.uniform(0.8, dur - 1.2, int(rng.integers(1, 3)))):
            _call(out, "meow", rng, at, 0.3)
    if activity in ("drink", "bench_drink", "window_drink"):
        tt = 0.0
        while tt < dur - 1:
            place(out, sip(rng), tt + SIP_AT, 0.12)
            place(out, clink(rng), tt + SET_AT, 0.07)
            tt += DRINK_PERIOD
    return out  # no hits, risers or whooshes: just the place and its life


# ------------------------------------------------------------------ mix
def soundtrack(path: Path, dur: float, seed: int, mood: str, activity: str, type_end: float,
               library_chance: float = 0.6, hook_at: float | None = None, hook_fx=()) -> dict:
    rng = np.random.default_rng(seed + 7)
    tracks = library_tracks()
    fit = [t for t in tracks if t.stem.split("-")[0] in LIBRARY_FITS.get(mood, ())]
    tracks = fit or tracks
    if tracks and rng.random() < library_chance:
        tr = tracks[int(rng.integers(0, len(tracks)))]
        mus = load_track(tr, rng.uniform(0, max(0.0, 55 - dur)), dur)
        src = f"library:{tr.name}"
    else:
        style = str(rng.choice(MOOD_STYLES.get(mood, ["ambient"])))
        mus = music(style, dur, seed, mood)
        src = f"generated:{style}"
    fx = sfx(dur, seed, mood, activity, type_end)
    life_sounds(fx, dur, rng, hook_fx)
    t = _t(len(fx))
    for at, kind, *_ in hook_fx:
        if kind == "hush":  # the music steps back for what happens now
            mus = mus * (1 - 0.45 * np.clip((t - at) / 1.5, 0, 1))
    mix = mus * {"battle": 0.34, "vista": 0.42, "rest": 0.40}.get(mood, 0.55) + fx  # in his scenes the steel and the voices lead
    for at, kind, *_ in hook_fx:
        if kind == "under":  # his head goes below the water: everything turns dull and far away
            g = np.clip((t - at) / 0.25, 0, 1)
            mix = mix * (1 - g) + lowpass(mix, 480) * g * 1.5
    if hook_at is not None:  # a deep cinematic hit under the opening hook; music swells in under it
        mix *= np.clip(0.35 + 0.65 * (t - hook_at) / 2.4, 0.35, 1)
        b = boom(rng) * 0.9
        i0 = int(hook_at * SR)
        n = min(len(b), len(mix) - i0)
        mix[i0:i0 + n] += b[:n]
    mix *= np.clip(np.minimum(t / (0.03 if hook_at is not None else 0.6), (dur - t) / 1.8), 0, 1)
    mix = np.nan_to_num(mix)
    mix /= np.abs(mix).max() + 1e-9
    mix = np.tanh(mix * 2.4) / np.tanh(2.4)
    st = np.stack([mix, reverb(mix, rng, 0.05, 60, 0.3)], 1)  # slight stereo spread
    st /= np.abs(st).max() + 1e-9
    data = (st * 0.89 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return {"music": src}
