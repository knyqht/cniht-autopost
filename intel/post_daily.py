"""Daily signal check carousel, built only from recorded readings: python -m intel.post_daily"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import ImageDraw

from . import analyse, design as D

PHOTO = D.ROOT / "assets" / "photos" / "pentagon-usgs.jpg"
WORD = {"up": "UP", "down": "DOWN", "normal": "NORMAL", "learning": "LEARNING", "no reading": "NO READING"}


def headline(res):
    moved = [r for r in res if r["state"] in ("up", "down")]
    if not analyse.ready(res):
        return "Still learning what normal looks like."
    if not moved:
        return "Nothing unusual in the signals today."
    r = max(moved, key=lambda r: abs(r["z"]))
    return f"{r['label']}: {'above' if r['state'] == 'up' else 'below'} normal."


def num(v):
    return f"{v:.0f}" if abs(v) >= 10 or v == int(v) else f"{v:.1f}"


def build(res, now, out: Path, handle):
    out.mkdir(parents=True, exist_ok=True)
    W, H, M = 1080, 1350, 80
    w, et = W - 2 * M, now.astimezone(ZoneInfo("America/New_York"))
    stamp = f"{et:%d %B %Y, %I:%M %p} ET".replace(", 0", ", ").lstrip("0")
    head, slides = headline(res), []
    im = D.photo(PHOTO, W, H, .3)
    D.chip(im, (M, 80), "DAILY SIGNAL CHECK", 30)
    y = D.write(im, (M, 800), head, 92, w, gap=1.08)
    D.write(im, (M, y + 26), stamp, 38, w, "mono")
    D.footer(im, "Photo: USGS", handle, "1/3")
    slides.append(im)

    im = D.canvas(W, H)
    d = ImageDraw.Draw(im)
    D.write(im, (M, 80), "THE BOARD", 30, w, "mono", D.HOT)
    y = 150
    keep = sorted(res, key=lambda r: (r["state"] not in ("up", "down"), r["value"] is None))[:12]  # what fits: moved signals first, silent ones last
    res = [r for r in res if any(r is k for k in keep)]
    for r in res:
        d.line((M, y, W - M, y), fill=D.LINE, width=2)
        d.text((M, y + 12), r["label"], font=D.font("bold", 36), fill=D.INK)
        v = "" if r["value"] is None else f"{num(r['value'])} {r['unit']}"
        v += "" if r["normal"] is None else f", normal {num(r['normal'])}"
        d.text((M, y + 54), v or "not enough fresh data", font=D.font("mono", 26), fill=D.MUTE)
        t, hot = WORD[r["state"]], r["state"] in ("up", "down")
        f = D.font("bold" if hot else "mono", 32)
        d.text((W - M - f.getlength(t), y + 26), t, font=f, fill={"up": D.UP, "down": D.DOWN}.get(r["state"], D.MUTE))
        if hot:
            D.arrow(im, W - M - f.getlength(t) - 42, y + 33, 26, r["state"] == "up")
        y += round((H - 150 - 130) / len(res))
    D.footer(im, "Sources in caption", handle, "2/3")
    slides.append(im)

    im = D.canvas(W, H)
    D.write(im, (M, 80), "HOW TO READ THIS", 30, w, "mono", D.HOT)
    y = D.write(im, (M, 150), "Unusual is not a prediction.", 84, w, gap=1.08)
    for t in ("Each signal is compared with its own last 60 days at the same time of day.",
              "Up or down means well outside that normal range. It does not say why.",
              "No reading means too little fresh data. It does not mean quiet."):
        y = D.write(im, (M, y + 44), t, 42, w, "mono", D.INK, 1.35)
    D.footer(im, "Sources in caption", handle, "3/3")
    slides.append(im)
    paths = []
    for i, im in enumerate(slides, 1):
        paths.append(out / f"slide-{i}.jpg")
        im.save(paths[-1], quality=94, subsampling=0)
    cap = (f"Daily signal check, {stamp}.\n\n{head}\n\nUnusual is not a prediction, and one signal alone proves nothing. "
           "Aircraft and ship figures are regional counts. Coverage has gaps, and most military drones do not broadcast.\n\n"
           "Sources: Pentagon Pizza Alert (Google crowd data), adsb.lol (ODbL), Fintraffic / digitraffic.fi (CC BY 4.0), GDELT Project, US State Department. "
           "Photo: US Geological Survey.\n\nSend this to someone who follows the news closely.\n\n"
           "#osint #geopolitics #defense #worldnews #dataanalysis")
    (out / "caption.txt").write_text(cap, "utf8")
    return paths, cap


if __name__ == "__main__":
    recs = analyse.load()
    now = datetime.fromisoformat(recs[-1]["at"])
    res = analyse.judge(recs, now)
    print("ready to post:", analyse.ready(res), "|", headline(res))
    build(res, now, D.ROOT / "previews" / "daily", "@cniht")
