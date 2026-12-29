"""Satellite post: Havana harbour before and after 28 December 2026.  python -m intel.post_havana"""
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from . import design as D
from . import satellite as S

OUT = D.ROOT / "previews" / "havana-satellite"
LAT, LON, KM, W, H, M = 23.1385, -82.340, 3.2, 1080, 1350, 80
CREDIT = "Copernicus Sentinel data 2026"
CAPTION = """Havana harbour from space, before and after the US strikes on Cuba.

First picture: 8 December 2026. Second: 28 December, 11:17 am in Washington, about nine hours after the strikes.

What it shows: the harbour under broken cloud, with parts of the waterfront hidden.
What it cannot show: damage. Each dot in these pictures is 10 metres wide, so a hit on a single building can be missed. We are not claiming to see any.

The satellite passes again every few days.

Contains modified Copernicus Sentinel data 2026. Strike time: US reports, 28 December 2026.

Send this to someone who trusts every "satellite picture" post.

#osint #satellite #cuba #havana #geopolitics"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    b = S.box(LAT, LON, KM, H / W)
    with ThreadPoolExecutor(2) as ex:
        one, two = ex.map(lambda d: S.picture(S.passes(b, d, d)[-1], b, W, H), ("2026-12-08", "2026-12-28"))
    fade = Image.linear_gradient("L").resize((W, H)).point(lambda v: min(255, max(0, round((v - 120) * 2.6))))
    slides = []
    for i, (im, tag, head, sub) in enumerate((
            (one, "8 DECEMBER 2026", "Havana harbour, before.", "20 days before the US strikes"),
            (two, "28 DECEMBER 2026", "The same place, after.", "11:17 am ET, about nine hours after the strikes")), 1):
        im = Image.composite(D.canvas(W, H), im, fade)
        D.chip(im, (M, 80), tag, 34)
        y = D.write(im, (M, 990), head, 84, W - 2 * M, gap=1.08)
        D.write(im, (M, y + 14), sub, 34, W - 2 * M, "mono")
        D.footer(im, CREDIT, "@cniht", f"{i}/3")
        slides.append(im)
    im = D.canvas(W, H)
    D.write(im, (M, 80), "WHAT THIS CAN AND CANNOT SHOW", 30, W - 2 * M, "mono", D.HOT)
    y = D.write(im, (M, 150), "No proof of damage in this picture.", 84, W - 2 * M, gap=1.08)
    for up, t in ((True, "Real pictures, dated, free for anyone to check."),
                  (False, "Cloud hides part of the waterfront."),
                  (False, "Each dot is 10 metres wide. A hit on one building can be missed.")):
        D.arrow(im, M, y + 58, 28, up)
        y = D.write(im, (M + 56, y + 46), t, 42, W - 2 * M - 56, "mono", D.INK, 1.35)
    D.footer(im, CREDIT, "@cniht", "3/3")
    slides.append(im)
    for i, im in enumerate(slides, 1):
        im.save(OUT / f"slide-{i}.jpg", quality=94, subsampling=0)
    (OUT / "caption.txt").write_text(CAPTION, "utf8")


if __name__ == "__main__":
    main()
