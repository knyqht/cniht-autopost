"""The look: near-black, off-white, one yellow highlight, monospace labels. Used by carousels and reels alike."""
import re
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BG, INK, MUTE, LINE, BAR, HOT = "#0c0d10", "#f4f2ec", "#a3a5ab", "#2c2f36", "#5b5f69", "#ffe600"
UP, DOWN = "#2ee37a", "#ff4d5a"  # above / below normal: always with an arrow or a word, never colour alone
FONTS = {"bold": (str(Path(__file__).parent / "fonts" / "ChakraPetch-Bold.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"),
         "mono": ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf")}

LOOK = {}  # how the owner wants one piece of the desk to look (`style` in desk.py); empty for all the robot makes by itself


def mix(a, b, k):
    """The colour a share k of the way from a to b."""
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(ImageColor.getrgb(a), ImageColor.getrgb(b)))


def contrast(a, b):
    """1 is no difference, 21 is black on white."""
    light = lambda c: sum(k * (v / 12.92 if v <= .04 else ((v + .055) / 1.055) ** 2.4) for k, v in zip((.2126, .7152, .0722), (x / 255 for x in ImageColor.getrgb(c))))
    lo, hi = sorted((light(a), light(b)))
    return (hi + .05) / (lo + .05)


def legible(c, bg):
    """The colour itself, or its nearest lighter or darker shade that can be read on this background."""
    to = max(("#ffffff", "#000000"), key=lambda x: contrast(x, bg))
    return next(m for k in range(11) if contrast(m := mix(c, to, k / 10), bg) >= 3 or k == 10)


@contextmanager
def look(want):
    """Draw with the owner's wishes for as long as this lasts. Colours nobody can read are moved to a shade that works."""
    g, want = globals(), want or {}
    old = {k: g[k] for k in ("BG", "INK", "MUTE", "LINE", "BAR", "HOT", "LOOK")}
    try:
        if want.get("background"):
            BG = g["BG"] = want["background"]
            INK = g["INK"] = max((old["INK"], old["BG"]), key=lambda c: contrast(c, BG))
            g.update(MUTE=legible(mix(INK, BG, .35), BG), LINE=mix(INK, BG, .8), BAR=mix(INK, BG, .55), HOT=HOT if contrast(HOT, BG) >= 3 else INK)
        if want.get("accent"):
            g["HOT"] = legible(want["accent"], g["BG"])
        fix = lambda d: d | {"color": d.get("color") and legible(d["color"], g["BG"])}
        g["LOOK"] = want | {k: fix(want.get(k) or {}) for k in ("headline", "text")} | {"words": [fix(w) for w in want.get("words") or ()]} if want else {}
        yield
    finally:
        g.update(old)


def cores(text):
    """The bare words of a text, one for each piece between spaces."""
    return [re.sub(r"^\W+|\W+$", "", w.lower()) for w in text.split()]


def spots(text, phrase):
    """Where a phrase starts in a text, counted in words. "Iran" is also found in "Iran's"."""
    a, b = cores(text), cores(phrase)
    same = lambda x, y: x == y or re.sub(r"['\u2019]s$", "", x) == y
    return [i for i in range(len(a) - len(b) + 1) if any(b) and all(map(same, a[i:], b))]


def marks(text, role):
    """Which words the owner wants marked: number of the word -> its colour, how, and whether the mark goes on to the next word."""
    out = {}
    for w in LOOK.get("words", ()):
        if w["where"] in ("all", role):
            n = len(w["text"].split())
            out |= {i + k: (w["color"] or HOT, w["how"], k < n - 1) for i in spots(text, w["text"]) for k in range(n)}
    return out


@lru_cache(None)
def font(kind, size):
    for p in FONTS[kind]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    raise FileNotFoundError(kind)


def wrap(text, f, width):
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split():
            if line and f.getlength(f"{line} {w}") > width:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        out.append(line)
    return out


SAID = set()  # the words put on a piece since the last check; check.py reads them


def write(im, xy, text, size, width, kind="bold", fill=None, gap=1.18, hot=(), shown=None, role="text"):
    """Draw wrapped text and return the y below it. Words listed in `hot` are drawn in the highlight colour.
    `role`: "headline", "text", or "stamp" for the date under a headline; the owner's wishes in LOOK go by it.
    `shown`: only this many letters so far, with a cursor behind them; every letter already stands where it will stay."""
    SAID.add(text)
    d, f = ImageDraw.Draw(im), font(kind, size)
    left = 10 ** 9 if shown is None else shown
    x, y = xy
    own, i = LOOK.get("text" if role == "text" else "headline", {}), 0
    marked = marks(text, role) if fill is None else {}
    fill = fill or role != "stamp" and own.get("color") or INK
    for ln in wrap(text, f, width):
        cx = x + (max(0, width - f.getlength(ln)) / 2 if own.get("align") == "center" else 0)
        row = ln.split()
        for j, w in enumerate(row):
            if left > 0:
                part = w[:left]
                color, how, on = marked.get(i, (HOT if w.strip(".,?!") in hot else fill, "letters", False))
                x1 = cx + f.getlength(w + " " if on and j < len(row) - 1 and part == w else part)
                if how == "block":
                    d.rectangle((cx - size * .08, y + size * .18, x1 + size * .08, y + size * 1.14), fill=color)
                    color = BG
                elif how == "underline":
                    d.rectangle((cx, y + size * 1.08, x1, y + size * 1.15), fill=color)
                    color = fill
                d.text((cx, y), part, font=f, fill=color)
                if left <= len(w) + 1:
                    x1 = cx + f.getlength(part) + size * .08
                    d.rectangle((x1, y + size * .18, x1 + size * .5, y + size * 1.02), fill=HOT)
                left = max(0, left - len(w) - 1)
            cx += f.getlength(w + " ")
            i += 1
        y += round(size * gap)
    return y


def chip(im, xy, text, size, width=0):
    """Label on a solid block, for use over photos. With a width it is centred when the headline is."""
    SAID.add(text)
    d, f = ImageDraw.Draw(im), font("mono", size)
    x, y = xy
    if width and LOOK.get("headline", {}).get("align") == "center":
        x += (width - f.getlength(text) - 36) / 2
    d.rectangle((x, y, x + f.getlength(text) + 36, y + size + 28), fill=HOT)
    d.text((x + 18, y + 11), text, font=f, fill=BG)


def arrow(im, x, y, size, up=True):
    """Triangle for high (green, up) or low (red, down); x, y is its top left corner."""
    p = ((x, y + size), (x + size, y + size), (x + size / 2, y)) if up else ((x, y), (x + size, y), (x + size / 2, y + size))
    ImageDraw.Draw(im).polygon(p, fill=UP if up else DOWN)


def canvas(w, h):
    return Image.new("RGB", (w, h), BG)


def photo(path, w, h, dark=0.45, zoom=1.0):
    """Black and white photo filling the frame, fading to the background towards the bottom, or wherever the owner puts the headline."""
    im = Image.open(path).convert("RGB" if LOOK.get("photo") == "color" else "L")
    k = max(w / im.width, h / im.height) * zoom
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    im = ImageEnhance.Contrast(im.crop((x, y, x + w, y + h))).enhance(1.25).convert("RGB")
    im = ImageEnhance.Brightness(im).enhance(1 - dark)
    fade = Image.linear_gradient("L").resize((w, h)).point(lambda v: min(255, max(0, round((v - 70) * 1.9))))
    if LOOK.get("headline", {}).get("place") == "top":
        fade = fade.transpose(Image.FLIP_TOP_BOTTOM)
    return Image.composite(canvas(w, h), im, fade)


def footer(im, source, handle, page="", y=None, x=80):
    right = f"{handle}  {page}".strip()
    if not (source or right):
        return
    w, h = im.size
    d, f = ImageDraw.Draw(im), font("mono", 26)
    y = y or h - 92
    d.line((x, y - 22, w - x, y - 22), fill=LINE, width=2)
    d.text((x, y), source, font=f, fill=MUTE)
    d.text((w - x - f.getlength(right), y), right, font=f, fill=MUTE)


def hours(im, box, counts, hot, p=1.0, note=""):
    """24 hourly columns from one zero line; `hot` hours are highlighted. p runs 0..1 to animate."""
    x0, y0, x1, y1 = box
    d, f = ImageDraw.Draw(im), font("mono", 28)
    top, step = max(counts), (x1 - x0) / 24
    for h, c in enumerate(counts):
        q = min(1, max(0, p * 1.9 - h / 24 * 0.9))
        q = 1 - (1 - q) ** 3
        x = x0 + h * step
        if c and q > 0:
            t = y1 - (y1 - y0) * c / top * q
            if y1 - t >= 20:
                d.rounded_rectangle((x + 3, t, x + step - 3, y1), 8, HOT if h in hot else BAR,
                                    corners=(True, True, False, False))
            else:  # too short to round while it grows
                d.rectangle((x + 3, t, x + step - 3, y1), HOT if h in hot else BAR)
            if c == top and q > .98:
                f2 = font("bold", 36)
                d.text((x + step / 2 - f2.getlength(str(c)) / 2, t - 48), str(c), font=f2, fill=INK)
    d.line((x0, y1 + 2, x1, y1 + 2), fill=MUTE, width=2)
    for h, l in ((0, "12am"), (6, "6am"), (12, "noon"), (18, "6pm")):
        d.text((x0 + h * step + 3, y1 + 16), l, font=f, fill=MUTE)
