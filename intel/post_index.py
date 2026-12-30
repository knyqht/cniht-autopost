"""Explainer: does the Pizza Index work?  python -m intel.post_index [carousel|reel]"""
import json
import sys

from PIL import Image, ImageDraw

from . import design as D
from . import pieces as P
from .events import pizza

ROOT = D.ROOT
OUT = ROOT / "previews" / "pizza-index"
S = json.loads((ROOT / "data" / "studies" / "pizza_index.json").read_text("utf8"))
EP, N, MID, DAYS = S["episodes"], len(S["episodes"]), S["midday"], S["days"]
COUNT = [sum(e["hour"] == h for e in EP) for h in range(24)]
LUNCH = set(range(10, 15))
PHOTO = ROOT / "assets" / "photos" / "pentagon-usgs.jpg"
HANDLE = "@cniht"
SRC = "Data: Pentagon Pizza Alert"

CAPTION = f"""Does the Pentagon Pizza Index work? We counted.

A tracker recorded crowd levels at places near the Pentagon for {S['days']} days in 2026 and published {N} unusual spikes. {MID} of the {N} began between 10 am and 3 pm. The biggest came on the Fourth of July.

We also checked two dated US operations. The list shows a spike just before the strikes in Syria on 10 January 2026, and none just before the strikes on Iran on 28 February 2026. A match like that happens on 37% of days by luck.

The tracker's own conclusion: it does not work as a warning sign.

What it measures is phones in or near a restaurant, from Google's crowd data. It does not see orders, deliveries or who is eating.

Source: pentagonpizzaalert.com/history (January to July 2026). The {MID} of {N} is our own count from its published list. Strike dates: Council on Foreign Relations. Photo: US Geological Survey.

Send this to someone who believes in the Pizza Index.
Which signal should we test next?

#osint #pentagon #geopolitics #pizzaindex #dataanalysis"""


def carousel():
    OUT.mkdir(parents=True, exist_ok=True)
    W, H, M = 1080, 1350, 80
    w = W - 2 * M
    s = []
    im = D.photo(PHOTO, W, H, .3)
    D.chip(im, (M, 80), "SIGNAL TEST 01", 30)
    y = D.write(im, (M, 790), "Does the Pizza Index work?", 112, w, hot=("Pizza", "Index"), gap=1.05)
    D.write(im, (M, y + 28), f"{S['days']} days. {N} spikes. We counted when they happened.", 42, w, "mono")
    D.footer(im, "Photo: USGS", HANDLE, "1/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE THEORY", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Late nights at the Pentagon mean more pizza.", 78, w, gap=1.1)
    y = D.write(im, (M, y + 50), "So a busy pizzeria near the building could hint that something is coming.", 42, w, "mono", D.MUTE, 1.35)
    y = D.write(im, (M, y + 70), "What it really measures", 48, w)
    D.write(im, (M, y + 22), "Google's estimate of how crowded a place is, from phones. Not orders. Not deliveries. "
            "Not who is eating.", 42, w, "mono", D.INK, 1.35)
    D.footer(im, SRC, HANDLE, "2/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE TEST", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), f"{MID} of {N} spikes began between 10am and 3pm.", 70, w, gap=1.1, hot=(str(MID),))
    D.write(im, (M, y + 18), "Spikes by starting hour, Washington time", 34, w, "mono", D.MUTE)
    D.hours(im, (M, 590, W - M, 1100), COUNT, LUNCH)
    D.footer(im, SRC, HANDLE, "3/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE BIGGEST FIVE", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "The top spike was the Fourth of July.", 74, w, gap=1.1, hot=("Fourth", "July"))
    y += 60
    d = ImageDraw.Draw(im)
    for i, e in enumerate(EP[:5]):
        d.line((M, y, W - M, y), fill=D.LINE, width=2)
        d.text((M, y + 34), e["date"].replace(", 2026", ""), font=D.font("bold", 46), fill=D.HOT if i == 0 else D.INK)
        t = f"{e['day']} {e['time']}"
        d.text((M + 430, y + 42), t, font=D.font("mono", 36), fill=D.MUTE)
        f, t, b = D.font("mono", 40), str(e["peak"]), f" vs {e['normal']:g}"
        x = W - M - f.getlength(" vs 00.0")
        d.text((x, y + 38), b, font=f, fill=D.MUTE)
        d.text((x - f.getlength(t), y + 38), t, font=f, fill=D.UP)
        D.arrow(im, x - f.getlength(t) - 40, y + 44, 26)
        y += 124
    D.write(im, (M, y + 20), "Index score at the peak vs normal for that hour", 30, w, "mono", D.MUTE)
    D.footer(im, SRC, HANDLE, "4/6")
    s.append(im)

    ev = pizza()
    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE REAL EVENTS", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Did it see the strikes coming?", 78, w, gap=1.1) + 60
    d = ImageDraw.Draw(im)
    for r in ev["rows"]:
        up = bool(r["spikes"])
        d.line((M, y, W - M, y), fill=D.LINE, width=2)
        D.write(im, (M, y + 28), r["event"], 44, w)
        D.write(im, (M, y + 92), {"2026-01-10": "10 January", "2026-02-28": "28 February"}[r["date"]], 34, w, "mono", D.MUTE)
        D.arrow(im, M, y + 160, 30, up)
        d.text((M + 48, y + 150), "Spike in the 2 days before" if up else "No spike in the 2 days before",
               font=D.font("bold", 40), fill=D.UP if up else D.DOWN)
        y += 240
    d.line((M, y, W - M, y), fill=D.LINE, width=2)
    D.write(im, (M, y + 34), f"Pure luck would match {ev['chance']:.0%} of days. One out of {ev['of']} proves nothing.", 40, w, "mono", D.INK, 1.35)
    D.footer(im, "Dates: CFR", HANDLE, "5/6")
    s.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "THE VERDICT", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Mostly, it found lunch.", 104, w, gap=1.05, hot=("lunch",))
    y = D.write(im, (M, y + 50), "The tracker's own authors say it does not work as a warning sign.", 44, w, "mono", D.INK, 1.35)
    y = D.write(im, (M, y + 60), "How we will use it", 48, w)
    D.write(im, (M, y + 22), "Never alone. Only next to other signals, with the time of every reading, "
            "including the nights when nothing happened.", 42, w, "mono", D.MUTE, 1.35)
    D.footer(im, SRC, HANDLE, "6/6")
    s.append(im)
    for i, im in enumerate(s, 1):
        im.save(OUT / f"slide-{i}.jpg", quality=94, subsampling=0)
    (OUT / "caption.txt").write_text(CAPTION, "utf8")
    sheet = Image.new("RGB", (6 * 432 + 50, 540), "#444")
    for i, im in enumerate(s):
        sheet.paste(im.resize((432, 540), Image.LANCZOS), (i * 442, 0))
    sheet.save(OUT / "sheet.png")


def strikes(S):
    """The two dated operations, coming up one after the other, then how often luck alone would match."""
    ev = pizza()
    luck = f"Pure luck would match {ev['chance']:.0%} of days. One out of {ev['of']} proves nothing."

    def draw(q, z):
        im, y = S.page("THE REAL EVENTS", SRC, HANDLE)
        y = D.write(im, (S.M, y), "Did it see the strikes coming?", 78, S.w, gap=1.1) + 60
        d = ImageDraw.Draw(im)
        for i, r in enumerate(ev["rows"]):
            if q < i * .5:
                break
            up = bool(r["spikes"])
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            D.write(im, (S.M, y + 28), r["event"], 46, S.w)
            D.write(im, (S.M, y + 94), {"2026-01-10": "10 January 2026", "2026-02-28": "28 February 2026"}[r["date"]], 34, S.w, "mono", D.MUTE)
            D.arrow(im, S.M, y + 162, 30, up)
            d.text((S.M + 48, y + 152), "Spike in the 2 days before" if up else "No spike in the 2 days before", font=D.font("bold", 42), fill=D.UP if up else D.DOWN)
            y += 250
        if q >= 1:
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            D.write(im, (S.M, y + 34), luck, 40, S.w, "mono", D.INK, 1.35)
        return im
    draw.live, draw.words, draw.secs = False, 0, 7.5
    return draw


def reel():
    OUT.mkdir(parents=True, exist_ok=True)
    S = P.Size(True)
    top = [(e["date"].replace(", 2026", ""), e["sigma"]) for e in EP[:5]]
    pages = [
        P.cover(S, SRC, HANDLE, "SIGNAL TEST 01", "Does the Pizza Index work?", f"{DAYS} days. {N} spikes. We counted.", PHOTO, "Photo: USGS"),
        P.points(S, SRC, HANDLE, "THE THEORY", "Late nights at the Pentagon mean more pizza.",
                 ["So a busy pizzeria near the building could hint that something is coming.", "The index is Google's estimate of how crowded a place is, from phones."]),
        P.hours(S, SRC, HANDLE, "THE TEST", f"{MID} of {N} spikes began between 10am and 3pm.", COUNT, LUNCH, "Spikes by starting hour, Washington time"),
        P.bars(S, SRC, HANDLE, "THE BIGGEST FIVE", "The biggest spike came on the Fourth of July.", top, note="How far above normal for that hour, in standard deviations"),
        strikes(S),
        P.points(S, SRC, HANDLE, "THE TRACKER'S OWN VERDICT", "\u201cMostly, it found lunch.\u201d",
                 ["Does it work as a sign of what happens inside the Pentagon? Its authors answer: \u201cOn this evidence, no.\u201d"])]
    P.reel(OUT, pages, S)
    (OUT / "caption.txt").write_text(CAPTION, "utf8")
    sheet = Image.new("RGB", (len(pages) * 415, 720), "#444")
    for i, draw in enumerate(pages):
        sheet.paste(draw(1, .5).resize((405, 720), Image.LANCZOS), (i * 415, 0))
    sheet.save(OUT / "reel-sheet.png")
    print("seconds:", [round(P.seconds(d), 1) for d in pages], round(sum(P.seconds(d) for d in pages), 1))


if __name__ == "__main__":
    {"carousel": carousel, "reel": reel}[sys.argv[1]]()
