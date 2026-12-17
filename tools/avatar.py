"""Profile picture: a blocky orange robot on a green rolling hill under a blue sky,
in the same pixel style as the posts.  python tools/avatar.py [seed]"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from autopost.art import W, Scene, bayer, rgb, upscale  # noqa: E402


class AvatarScene(Scene):
    def _land(self):
        H = self.H
        self.shore = None
        x = np.arange(W)
        # one big smooth hill rising to the left, a softer one on the right
        ridge = (H * 0.70 - 34 * np.exp(-((x - W * 0.32) / 70) ** 2)
                 - 14 * np.exp(-((x - W * 0.95) / 45) ** 2)).astype(int)
        self.ground_y = ridge
        ys = np.arange(H)[:, None]
        depth = np.clip((ys - ridge[None, :]) / 60.0, 0, 1)
        light, base, dark = rgb("#7cc63e"), rgb("#4f9e2a"), rgb("#367a1e")
        t = depth + (bayer(H, W) - 0.5) * 0.35
        col = np.where((t < 0.25)[..., None], light, np.where((t < 0.75)[..., None], base, dark))
        mask = ys >= ridge[None, :]
        self.fg[mask, :3] = col[mask].astype(np.uint8)
        self.fg[mask, 3] = 255
        # sparse lighter grass flecks
        for _ in range(500):
            px = int(self.rng.integers(0, W))
            py = int(self.rng.integers(ridge[px] + 1, H))
            self.fg[py, px, :3] = rgb("#93d653") if self.rng.random() < 0.6 else rgb("#2f6a1a")

    def _subject(self):
        self.beam = None
        self.robot(int(W * 0.5) - 22, int(self.ground_y[W // 2]) + 22, 2)

    def _birds(self):
        self.birds = []

    def robot(self, x, yb, s):
        O, L, D = rgb("#d97757"), rgb("#eea283"), rgb("#a9533a")
        G, g = rgb("#6b5f5c"), rgb("#4a403e")
        K, E, S = rgb("#241b1a"), rgb("#fff3dc"), rgb("#fff3dc")

        def R(x0, y0, x1, y1, c):  # unit coords, y measured up from the feet
            self._rect(x + x0 * s, yb - y1 * s, x + x1 * s, yb - y0 * s, c)

        def block(x0, y0, x1, y1):
            R(x0, y0, x1, y1, O)
            R(x0, y0, x0 + 1, y1, L)
            R(x0, y1 - 1, x1, y1, L)
            R(x1 - 1, y0, x1, y1 - 1, D)
            R(x0, y0, x1, y0 + 1, D)

        # shadow
        for py in range(yb - 2, yb + 3):
            for px in range(x - 12 * s, x + 34 * s):
                if ((px - x - 11 * s) / (15 * s)) ** 2 + ((py - yb) / 2.5) ** 2 < 1 and 0 <= px < W and 0 <= py < self.H:
                    self.fg[py, px, :3] = (self.fg[py, px, :3] * 0.72).astype(np.uint8)
        block(3, 0, 9, 10)     # legs
        block(13, 0, 19, 10)
        R(3, 0, 9, 1, g)
        R(13, 0, 19, 1, g)
        block(1, 10, 21, 25)   # body
        block(-3, 11, 1, 24)   # arms
        block(21, 11, 25, 24)
        R(-3, 11, 1, 13, G)
        R(21, 11, 25, 13, G)
        # chest spark
        cx, cy = 11, 18
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0), (0, 2), (0, -2),
                       (1, 1), (-1, -1), (1, -1), (-1, 1)):
            R(cx + dx, cy + dy, cx + dx + 1, cy + dy + 1, S)
        R(8, 25, 14, 27, G)    # neck
        block(0, 27, 22, 43)   # head
        R(2, 31, 20, 39, K)    # visor
        R(5, 34, 8, 37, E)     # eyes
        R(14, 34, 17, 37, E)
        R(5, 36, 6, 37, rgb("#ffffff"))
        R(14, 36, 15, 37, rgb("#ffffff"))
        R(10, 43, 12, 47, G)   # antenna
        R(9, 47, 13, 50, rgb("#ffcf6a"))


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    sc = AvatarScene(seed, W, mood="golden", subject="none")
    img = upscale(sc.render(0))
    out = Path(__file__).resolve().parent.parent / "previews"
    out.mkdir(exist_ok=True)
    Image.fromarray(img).save(out / f"avatar-{seed}.png")
    # circular preview, as Instagram shows it
    im = Image.fromarray(img).convert("RGBA")
    m = Image.new("L", im.size, 0)
    from PIL import ImageDraw
    ImageDraw.Draw(m).ellipse((0, 0, *im.size), fill=255)
    im.putalpha(m)
    im.resize((320, 320), Image.LANCZOS).save(out / f"avatar-{seed}-circle.png")
    print(out / f"avatar-{seed}.png")


if __name__ == "__main__":
    main()
