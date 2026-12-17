"""Reel soundtrack: a track from audio/library, or a synthesized lo-fi ambient pad."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "audio" / "library"
SR = 48000

# chord progressions as MIDI notes, chosen by mood
PROGRESSIONS = {
    "warm": [[53, 57, 60, 64], [57, 60, 64, 67], [50, 53, 57, 60], [55, 59, 62, 65]],    # Fmaj7 Am7 Dm7 G7
    "calm": [[48, 52, 55, 59], [45, 48, 52, 55], [53, 57, 60, 64], [55, 59, 62, 67]],    # Cmaj7 Am7 Fmaj7 G
    "wistful": [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 62], [55, 59, 62, 66]],  # Am7 Fmaj7 Cadd9 G
    "night": [[50, 53, 57, 60], [46, 50, 53, 57], [43, 46, 50, 53], [45, 49, 52, 55]],    # Dm7 Bbmaj7 Gm7 A7
}
MOOD_FEEL = {"golden": "warm", "autumn": "warm", "dawn": "calm", "overcast": "wistful",
             "sunset": "wistful", "dusk": "night", "night": "night",
             "foggy": "wistful", "snow": "calm", "spring": "warm"}


def library_tracks() -> list[Path]:
    if not LIBRARY.exists():
        return []
    return sorted(p for p in LIBRARY.rglob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac"))


def _hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def synth(path: Path, dur: float, seed: int, mood: str) -> Path:
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.arange(n) / SR
    prog = PROGRESSIONS[MOOD_FEEL.get(mood, "calm")]
    shift = int(rng.integers(-2, 3))
    seg = dur / len(prog)
    pad = np.zeros(n)
    for i, chord in enumerate(prog):
        c = i * seg
        env = np.clip(1 - np.abs(t - (c + seg / 2)) / (seg * 0.75), 0, 1) ** 1.2
        for k, m in enumerate(chord):
            f = _hz(m + shift)
            for det in (-0.0025, 0.0025):
                pad += env * np.sin(2 * np.pi * f * (1 + det) * t + rng.uniform(0, 6)) * (0.11 - k * 0.015)
            pad += env * 0.03 * np.sin(4 * np.pi * f * t)
        pad += env * 0.16 * np.sin(2 * np.pi * _hz(chord[0] + shift - 12) * t)
    # sparse pentatonic plucks
    scale = [0, 2, 4, 7, 9]
    root = prog[0][0] + shift + 12
    mel = np.zeros(n)
    tt = rng.uniform(0.8, 1.6)
    while tt < dur - 1.5:
        m = root + scale[int(rng.integers(0, 5))] + 12 * int(rng.integers(0, 2))
        s = int(tt * SR)
        L = min(n - s, int(SR * 2.5))
        lt = np.arange(L) / SR
        f = _hz(m)
        note = (np.sin(2 * np.pi * f * lt) + 0.3 * np.sin(4 * np.pi * f * lt)) * np.exp(-lt * 2.8) * np.minimum(1, lt * 200)
        mel[s:s + L] += note * 0.16
        tt += rng.choice([0.6, 0.9, 1.2, 1.8])
    dry = pad + mel
    # simple reverb: convolve with decaying noise, per channel
    out = []
    for ch in range(2):
        L = int(SR * 1.6)
        ir = rng.normal(0, 1, L) * np.exp(-np.arange(L) / SR * 3.2)
        ir[0] = 0
        ir /= np.abs(ir).sum() / 6
        size = 1 << int(np.ceil(np.log2(n + L)))
        wet = np.fft.irfft(np.fft.rfft(dry, size) * np.fft.rfft(ir, size), size)[:n]
        x = dry * 0.7 + wet * 0.35
        # warm low-pass
        spec = np.fft.rfft(x)
        freqs = np.fft.rfftfreq(n, 1 / SR)
        spec *= 1 / (1 + (freqs / 5000) ** 4)
        x = np.fft.irfft(spec, n)
        out.append(x)
    x = np.stack(out, 1)
    # vinyl hiss and crackle
    hiss = np.convolve(rng.normal(0, 1, n), np.ones(6) / 6, "same") * 0.006
    crackle = (rng.random(n) < 0.0004) * rng.normal(0, 0.15, n)
    x += (hiss + crackle)[:, None]
    fade = np.minimum(1, np.minimum(t / 1.0, (dur - t) / 1.8))[:, None]
    x *= np.clip(fade, 0, 1)
    x /= np.abs(x).max() + 1e-9
    x *= 0.5
    data = (x * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path
