"""The look: near-black, off-white, one yellow highlight, monospace labels. Used by carousels and reels alike."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BG, INK, MUTE, LINE, BAR, HOT = "#0c0d10", "#f4f2ec", "#a3a5ab", "#2c2f36", "#5b5f69", "#ffe600"
UP, DOWN = "#2ee37a", "#ff4d5a"  # above / below normal: always with an arrow or a word, never colour alone
FONTS = {"bold": (str(Path(__file__).parent / "fonts" / "ChakraPetch-Bold.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"),
         "mono": ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf")}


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


def write(im, xy, text, size, width, kind="bold", fill=INK, gap=1.18, hot=(), shown=None):
    """Draw wrapped text and return the y below it. Words listed in `hot` are drawn in the highlight colour.
    `shown`: only this many letters so far, with a cursor behind them; every letter already stands where it will stay."""
    d, f = ImageDraw.Draw(im), font(kind, size)
    left = 10 ** 9 if shown is None else shown
    x, y = xy
    for ln in wrap(text, f, width):
        cx = x
        for w in ln.split():
            if left > 0:
                part = w[:left]
                d.text((cx, y), part, font=f, fill=HOT if w.strip(".,?!") in hot else fill)
                if left <= len(w) + 1:
                    x1 = cx + f.getlength(part) + size * .08
                    d.rectangle((x1, y + size * .18, x1 + size * .5, y + size * 1.02), fill=HOT)
                left = max(0, left - len(w) - 1)
            cx += f.getlength(w + " ")
        y += round(size * gap)
    return y


def chip(im, xy, text, size):
    """Label on a solid block, for use over photos."""
    d, f = ImageDraw.Draw(im), font("mono", size)
    x, y = xy
    d.rectangle((x, y, x + f.getlength(text) + 36, y + size + 28), fill=HOT)
    d.text((x + 18, y + 11), text, font=f, fill=BG)


def arrow(im, x, y, size, up=True):
    """Triangle for high (green, up) or low (red, down); x, y is its top left corner."""
    p = ((x, y + size), (x + size, y + size), (x + size / 2, y)) if up else ((x, y), (x + size, y), (x + size / 2, y + size))
    ImageDraw.Draw(im).polygon(p, fill=UP if up else DOWN)


def canvas(w, h):
    return Image.new("RGB", (w, h), BG)


def photo(path, w, h, dark=0.45, zoom=1.0):
    """Black and white photo filling the frame, fading to the background towards the bottom."""
    im = Image.open(path).convert("L")
    k = max(w / im.width, h / im.height) * zoom
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    im = ImageEnhance.Contrast(im.crop((x, y, x + w, y + h))).enhance(1.25).convert("RGB")
    im = ImageEnhance.Brightness(im).enhance(1 - dark)
    fade = Image.linear_gradient("L").resize((w, h)).point(lambda v: min(255, max(0, round((v - 70) * 1.9))))
    return Image.composite(canvas(w, h), im, fade)


def footer(im, source, handle, page="", y=None, x=80):
    w, h = im.size
    d, f = ImageDraw.Draw(im), font("mono", 26)
    y = y or h - 92
    d.line((x, y - 22, w - x, y - 22), fill=LINE, width=2)
    d.text((x, y), source, font=f, fill=MUTE)
    right = f"{handle}  {page}".strip()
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
