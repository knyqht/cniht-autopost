"""The only sounds in a reel: quiet computer typing while text appears, and a soft sweep between pages. No music and no drone (owner, 30 December 2026).
Made here, so nobody else's recordings are used."""
import wave

import numpy as np

SR = 48000


def band(rng, secs, lo, hi):
    """Noise between two pitches, loudest point 1."""
    n = int(secs * SR)
    f = np.fft.rfft(rng.standard_normal(n))
    hz = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(f * np.exp(-(np.log2(np.maximum(hz, 1) / np.sqrt(lo * hi)) / (np.log2(hi / lo) / 2)) ** 2), n)
    return x / np.abs(x).max()


def key(rng, loud=1.0):
    """One soft digital key press: a click, a tiny tone and a little body."""
    t = np.arange(int(.045 * SR)) / SR
    tone = rng.choice((1650, 1850, 2100)) * rng.uniform(.98, 1.02)
    return loud * rng.uniform(.75, 1) * (.5 * band(rng, .045, 2500, 7000) * np.exp(-t * 420) + .22 * np.sin(2 * np.pi * tone * t) * np.exp(-t * 190)
                                         + .3 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 130))


def sweep(rng):
    """A page change: air that rises and passes, loudest after .28 s, then a small low landing."""
    t = np.arange(int(.62 * SR)) / SR
    env = np.where(t < .28, (t / .28) ** 2.2, np.exp(-(t - .28) * 11))
    up = np.clip(t / .4, 0, 1)
    air = band(rng, .62, 300, 900) * (1 - up) + band(rng, .62, 1200, 4200) * up
    u = np.maximum(0, t - .28)
    return .38 * air * env + .4 * (t >= .28) * np.sin(2 * np.pi * 62 * u) * np.exp(-u * 16) * np.minimum(1, u * 400)


def track(path, dur, cuts, typing=(), own=()):
    """Write the sound of a reel. `cuts`: page starts in seconds. `typing`: (start, seconds) of each text that is typed.
    `own`: (start, samples) of the sound of the owner's own videos, at its own loudness."""
    rng, a = np.random.default_rng(7), np.zeros(int(dur * SR))

    def put(x, at):
        i = max(0, int(at * SR))
        x = x[:max(0, len(a) - i)]
        a[i:i + len(x)] += x
    for c in cuts:
        if c > .3:  # the sweep peaks exactly on the change
            put(sweep(rng), c - .28)
    for start, secs in typing:
        t = start
        while t < start + secs - .05:
            put(key(rng, .5), t)
            t += rng.uniform(.055, .1) + (.09 if rng.random() < .1 else 0)
        put(key(rng, .8), start + secs)
    a = np.tanh(a) * .8
    for start, pcm in own:
        put(pcm / 32768, start)
    a = np.clip(a, -1, 1)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(SR)
        f.writeframes((a * 32767).astype("<i2").tobytes())
