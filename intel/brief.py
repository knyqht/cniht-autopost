"""Pages for the analysis pieces, in the style of a briefing: the finding, what it rests on, what happened in like cases, the chance, and what to watch.

Every page maker works like those in pieces.py: it returns draw(q, z), and q runs 0..1 while the page builds up.
"""
from PIL import ImageDraw

from . import design as D, pieces as P

SHOW = {"tankers": "dot", "carrier": "square", "staff": "triangle", "airspace": "diamond"}
RED = "#ff4d5a"


def mark(d, kind, x, y, r, fill):
    if kind == "dot":
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    elif kind == "square":
        d.rectangle((x - r * .85, y - r * .85, x + r * .85, y + r * .85), fill=fill)
    elif kind == "triangle":
        d.polygon(((x, y - r), (x + r, y + r * .8), (x - r, y + r * .8)), fill=fill)
    else:
        d.polygon(((x, y - r * 1.15), (x + r * 1.15, y), (x, y + r * 1.15), (x - r * 1.15, y)), fill=fill)


def flow(items, sizes, width, room, gap, extra):
    """The largest size at which all the texts fit under each other, with `extra` pixels of small print and space for each."""
    return next((s for s in sizes if sum(P.tall(t, s, width, "bold", gap) + extra for t in items) <= room), sizes[-1])


def share(n, q, i, count):
    """How many letters of the i-th of `count` texts are typed when the page as a whole is at q."""
    left = round(sum(n) * q) - sum(n[:i])
    return None if q >= 1 else max(0, min(n[i], left))


def front(S, src, handle, chip, head, stamp, level="", basis="", figure=()):
    """The finding, and how sure it is, or the one figure that carries it: (figure, what it is)."""
    size = P.best(head, (108, 98, 88, 78, 68, 60, 52), S.w, 700, gap=1.08, role="headline")
    n = {"low": 1, "moderate": 2, "high": 3}.get(level, 0)

    def draw(q, z):
        im = D.canvas(S.W, S.H)
        D.chip(im, (S.M, S.top), chip, 34, S.w)
        y = D.write(im, (S.M, S.top + 150), head, size, S.w, gap=1.08, role="headline")
        y = D.write(im, (S.M, y + 40), stamp, 34, S.w, "mono", D.MUTE)
        if n:
            d = ImageDraw.Draw(im)
            y0 = S.bottom - 150
            for i in range(3):
                d.rectangle((S.M + i * 74, y0, S.M + i * 74 + 60, y0 + 24), fill=D.HOT if i < n * min(1, q * 1.4) else D.LINE)
            D.write(im, (S.M + 250, y0 - 10), f"{level} confidence", 40, S.w - 250)
            D.write(im, (S.M, y0 + 52), basis, 30, S.w, "mono", D.MUTE)
        elif figure:
            h = P.best(figure[0], (220, 190, 160, 130, 110), S.w, 260, gap=1.0)
            y1 = D.write(im, (S.M, S.bottom - 90 - h), figure[0], h, S.w, fill=D.HOT, gap=1.0)
            D.write(im, (S.M, y1 + 24), figure[1], 34, S.w, "mono", D.MUTE)
        S.foot(im, src, handle)
        return im
    draw.live, draw.words = False, len(f"{head} {stamp} {basis} {' '.join(figure)}".split())
    return draw


def versus(S, src, handle, claim, by, finding, basis):
    """What was said in public, and under it what the evidence shows."""
    s1, s2 = P.best(claim, (54, 48, 44, 40, 36), S.w, 330, gap=1.2), P.best(finding, (76, 68, 60, 54, 48), S.w, 400, gap=1.14)
    n = len(finding) if S.reel else 0

    def draw(q, z):
        im, y = S.page("SAID IN PUBLIC", src, handle)
        y = D.write(im, (S.M, y), claim, s1, S.w, fill=D.MUTE, gap=1.2)
        y = D.write(im, (S.M, y + 14), by, 28, S.w, "mono", D.BAR) + 60
        ImageDraw.Draw(im).line((S.M, y, S.M + S.w, y), fill=D.LINE, width=3)
        y = D.write(im, (S.M, y + 60), "WHAT THE EVIDENCE SHOWS", 30, S.w, "mono", D.HOT) + 30
        y = D.write(im, (S.M, y), finding, s2, S.w, gap=1.14, shown=round(n * q) if n and q < 1 else None)
        if q >= 1:
            D.write(im, (S.M, y + 14), basis, 28, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.typed = False, len(f"{claim} {finding}".split()), n
    return draw


def stack(S, src, handle, label, rows, head=""):
    """Reasons or facts under each other: (tag, text, small print). They are typed one after the other."""
    room = S.bottom - S.top - 72 - (P.tall(head, 60, S.w, gap=1.1) + 30 if head else 0)
    size = flow([t for _, t, _ in rows], (50, 46, 42, 38, 34, 31), S.w - 34, room, 1.16, 120)
    n = [len(t) for _, t, _ in rows]
    slack = min(40, max(0, (room - sum(P.tall(t, size, S.w - 34, gap=1.16) + 120 for _, t, _ in rows)) // len(rows)))

    def draw(q, z):
        im, y = S.page(label, src, handle)
        if head:
            y = D.write(im, (S.M, y), head, 60, S.w, gap=1.1) + 30
        d = ImageDraw.Draw(im)
        for i, (tag, t, small) in enumerate(rows):
            part = share(n, q, i, len(rows)) if S.reel else None
            h = P.tall(t, size, S.w - 34, gap=1.16) + 90
            if part is None or part > 0:
                d.rectangle((S.M, y + 4, S.M + 7, y + h - 6), fill=D.HOT)
                D.write(im, (S.M + 34, y), tag, 25, S.w - 34, "mono", D.HOT)
                y1 = D.write(im, (S.M + 34, y + 38), t, size, S.w - 34, gap=1.16, shown=part if part is not None and part < n[i] else None)
                D.write(im, (S.M + 34, y1 + 12), small, 26, S.w - 34, "mono", D.MUTE)
            y += h + 30 + slack
        return im
    draw.live, draw.words, draw.typed = False, sum(len(f"{t} {s}".split()) for _, t, s in rows), sum(n)
    return draw


def table(S, src, handle, label, head, columns, rows, note=""):
    """Which sign was seen before which strike: (sign, its mark, [True, False, ...])."""
    w0, n = 0, len(columns)
    size = P.best(head, (64, 58, 52, 46, 42), S.w, 230, gap=1.1)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 44
        d, step = ImageDraw.Draw(im), S.w / n
        f, small = D.font("bold", 32), D.font("mono", 26)
        for i, (a, b) in enumerate(columns):
            x = S.M + step * (i + .5)
            d.text((x - f.getlength(a) / 2, y), a, font=f, fill=D.INK)
            d.text((x - small.getlength(b) / 2, y + 40), b, font=small, fill=D.MUTE)
        y += 100
        high = min(190, (S.bottom - 90 - y) // len(rows))
        shown = len(rows) * n * q
        for r, (name, kind, cells) in enumerate(rows):
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            top = all(cells)
            d.text((S.M, y + 14), name, font=D.font("bold", 34), fill=D.HOT if top else D.INK)
            t = f"{sum(cells)} of {n}"
            d.text((S.M + S.w - f.getlength(t), y + 14), t, font=f, fill=D.HOT if top else D.INK)
            for i, on in enumerate(cells):
                if r * n + i < shown:
                    x, yy = S.M + step * (i + .5), y + high * .66
                    if on:
                        mark(d, kind, x, yy, 26, D.HOT if top else D.INK)
                    else:
                        d.line((x - 16, yy, x + 16, yy), fill=D.BAR, width=5)
            y += high
        D.write(im, (S.M, y + 8), note, 28, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()) + 3 * len(rows), 7.5
    return draw


def lanes(S, src, handle, label, head, rows, note="", back=24, on=14):
    """Days before and after a strike, one lane each: (name, {sign: days before}, (day a time was given in public, the days it left) or None)."""
    size = P.best(head, (64, 58, 52, 46, 42), S.w, 230, gap=1.1)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 36
        d, small = ImageDraw.Draw(im), D.font("mono", 26)
        px = lambda day: S.M + S.w * (day + back) / (back + on)
        y1 = S.bottom - 150
        d.line((px(0), y + 44, px(0), y1), fill=RED, width=5)
        t = "STRIKE"
        d.text((px(0) - D.font("bold", 30).getlength(t) / 2, y), t, font=D.font("bold", 30), fill=RED)
        for day in (-14, -7, 7, 14):
            t = f"{day:+d}{' days' if abs(day) == 14 else ''}".replace("-", "\u2212")
            d.text((min(px(day) - small.getlength(t) / 2, S.M + S.w - small.getlength(t)), y + 4), t, font=small, fill=D.MUTE)
            d.line((px(day), y + 44, px(day), y1), fill=D.LINE, width=2)
        y += 60
        high = (y1 - y) / len(rows)
        at = -back + (back + on) * min(1, q * 1.05)
        for name, signs, said in rows:
            yy = y + high * .62
            d.line((S.M, yy, S.M + S.w, yy), fill=D.LINE, width=3)
            f = D.font("bold", 34)
            d.rectangle((S.M, y + high * .1, S.M + f.getlength(name) + 12, y + high * .1 + 42), fill=D.BG)
            d.text((S.M, y + high * .1), name, font=f, fill=D.INK)
            if said and -said[0] <= at:
                end = min(at, said[1] - said[0], on)
                d.rectangle((px(-said[0]), yy - 9, px(end), yy + 9), fill=D.BAR)
            far = sorted((k for k in signs if signs[k] >= back - 1), key=signs.get, reverse=True)  # too early for this scale: side by side at the edge
            for k, days in sorted(signs.items(), key=lambda s: s[0] == "tankers"):
                x = px(-back + .8 + 1.9 * far.index(k)) if k in far else px(-days)
                if -days <= at:
                    mark(d, SHOW[k], x, yy, 19, D.HOT if k == "tankers" else D.INK)
            if far:
                d.text((S.M, yy + 26), f"{' and '.join(str(signs[k]) for k in far)} days before", font=small, fill=D.MUTE)
            y += high
        key, x, f = (("dot", "refuelling planes", D.HOT), ("square", "carrier", D.INK), ("triangle", "staff leave", D.INK), ("diamond", "flight warning", D.INK)), S.M, D.font("mono", 24)
        for kind, t, c in key:
            mark(d, kind, x + 10, y1 + 34, 10, c)
            d.text((x + 28, y1 + 20), t, font=f, fill=D.MUTE)
            x += 28 + f.getlength(t) + 26
        d.rectangle((S.M, y1 + 68, S.M + 44, y1 + 82), fill=D.BAR)
        d.text((S.M + 58, y1 + 60), note, font=f, fill=D.MUTE)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()), 9
    return draw


def replies(S, src, handle, label, head, groups, note="", most=14):
    """Who hit back and when: groups of (title, [(name, year, days or None)])."""
    size = P.best(head, (60, 54, 48, 44, 40), S.w, 210, gap=1.1)
    count = sum(len(r) for _, r in groups)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 26
        d, f, small = ImageDraw.Draw(im), D.font("bold", 30), D.font("mono", 24)
        x0, x1 = S.M + 290, S.M + S.w - 30
        px = lambda day: x0 + (x1 - x0) * day / most
        for day in (0, 7, 14):
            t = "strike" if not day else f"{day} days"
            d.text((px(day) - small.getlength(t) / 2, y), t, font=small, fill=D.MUTE)
        top = y + 40
        high = min(74, (S.bottom - 70 - top - 52 * len(groups)) / count)
        y, at = top, most * min(1, q * 1.05)
        for title, rows in groups:
            d.text((S.M, y + 8), title, font=small, fill=D.HOT)
            y += 52
            for name, year, days in rows:
                yy = y + high / 2
                d.text((S.M, yy - 20), name, font=f, fill=D.INK)
                d.text((S.M + 262 - small.getlength(year), yy - 14), year, font=small, fill=D.MUTE)
                d.line((x0, yy, px(min(at, most if days is None else days)), yy), fill=D.LINE if days is None else D.HOT, width=4 if days is None else 12)
                d.line((x0, yy - 14, x0, yy + 14), fill=D.MUTE, width=3)
                if days is not None and at >= days:
                    mark(d, "dot", px(days), yy, 15, D.HOT)
                elif days is None and at >= most:
                    d.text((x1 - small.getlength("none found"), yy - 34), "none found", font=small, fill=D.MUTE)
                y += high
        D.write(im, (S.M, S.bottom - 62), note, 26, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()), 9
    return draw


def gauge(S, src, handle, label, statement, chance, basis, foot):
    """The chance, on the scale of words US intelligence uses. `chance`: (word, from, to) in percent."""
    from .forecast import WORDS
    word, lo, hi = chance
    big = P.best(word.upper(), (130, 118, 104, 92, 80), S.w, 280, gap=1.04)
    s = P.best(statement, (58, 52, 48, 44, 40), S.w, 280, gap=1.16)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), statement, s, S.w, gap=1.16) + 60
        y = D.write(im, (S.M, y), word.upper(), big, S.w, fill=D.HOT, gap=1.04)
        y = D.write(im, (S.M, y + 26), f"{lo} to {hi} in 100", 46, S.w, "mono") + 84
        d, a, e = ImageDraw.Draw(im), 0, 1 - (1 - min(1, q)) ** 3
        px = lambda v: S.M + S.w * v / 100
        for end, w in WORDS:
            end = 100 if end == 99 else end
            d.rectangle((px(a) + 2, y, px(end) - 2, y + 84), fill=D.HOT if w == word else D.LINE)
            a = end
        x = px((lo + hi) / 2 + (50 - (lo + hi) / 2) * (1 - e))
        d.polygon(((x, y - 8), (x - 20, y - 42), (x + 20, y - 42)), fill=D.INK)
        f = D.font("mono", 26)
        d.text((S.M, y + 98), "no chance", font=f, fill=D.MUTE)
        d.text((S.M + S.w - f.getlength("certain"), y + 98), "certain", font=f, fill=D.MUTE)
        d.text((px(50) - f.getlength("even") / 2, y + 98), "even", font=f, fill=D.MUTE)
        y = D.write(im, (S.M, y + 180), basis, P.best(basis, (44, 40, 36), S.w, 230, gap=1.22), S.w, gap=1.22)
        D.write(im, (S.M, y + 14), foot, 28, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{statement} {word} {basis} {foot}".split()), 7.5
    return draw


def markers(S, src, handle, rows, label="SIGNS TO WATCH", head="", note=""):
    """What to look for: (sign, what it would mean, "for" or "against")."""
    size = flow([t for t, *_ in rows], (50, 46, 42, 38, 34), S.w - 90, S.bottom - S.top - 200, 1.14, 130)
    n = [len(t) for t, *_ in rows]

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, 54, S.w, gap=1.12) + 40 if head else y + 10
        d = ImageDraw.Draw(im)
        for i, (t, means, way) in enumerate(rows):
            part = share(n, q, i, len(rows)) if S.reel else None
            if part is None or part > 0:
                d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
                D.arrow(im, S.M, y + 36, 44, way == "for")
                y1 = D.write(im, (S.M + 80, y + 26), t, size, S.w - 90, gap=1.14, shown=part if part is not None and part < n[i] else None)
                D.write(im, (S.M + 80, y1 + 12), means, 30, S.w - 90, "mono", D.MUTE, 1.3)
            y += 26 + P.tall(t, size, S.w - 90, gap=1.14) + P.tall(means, 30, S.w - 90, "mono", 1.3) + 56
        D.write(im, (S.M, S.bottom - 50), note, 26, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.typed = False, sum(len(f"{t} {m}".split()) for t, m, _ in rows), sum(n)
    return draw


def board(S, src, handle, label, head, rows, note=""):
    """The warning signs as they stand: (sign, detail, True, False or None, small print)."""
    size = P.best(head, (64, 58, 52, 46), S.w, 230, gap=1.1)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 40
        d, high = ImageDraw.Draw(im), min(205, (S.bottom - 60 - y) / len(rows))
        for i, (name, say, on, small) in enumerate(rows):
            if i >= max(1, round(len(rows) * q)):
                break
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            x, yy = S.M + 24, y + 48
            if on:
                d.ellipse((x - 20, yy - 20, x + 20, yy + 20), fill=D.HOT)
            else:
                d.ellipse((x - 20, yy - 20, x + 20, yy + 20), outline=D.BAR, width=5)
            D.write(im, (S.M + 72, y + 22), name, 40, S.w - 72, fill=D.INK if on is not None else D.MUTE)
            D.write(im, (S.M + 72, y + 76), say, 32, S.w - 72, "mono", D.HOT if on else D.MUTE)
            D.write(im, (S.M + 72, y + 122), small, 25, S.w - 72, "mono", D.BAR)
            y += high
        D.write(im, (S.M, S.bottom - 50), note, 26, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()) + 8 * len(rows), 8
    return draw


def fleet(S, src, handle, label, head, rows, note=""):
    """Ships by sea: (sea, carriers now, landing ships now, carriers a week ago, landing ships a week ago)."""
    size = P.best(head, (64, 58, 52, 46, 42), S.w, 230, gap=1.1)

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 40
        d, high = ImageDraw.Draw(im), min(150, (S.bottom - 110 - y) / len(rows))
        shown, k = sum(a + b for _, a, b, *_ in rows) * q, 0
        for sea, a, b, a0, b0 in rows:
            d.line((S.M, y, S.M + S.w, y), fill=D.LINE, width=2)
            d.text((S.M, y + 16), sea, font=D.font("bold", 34), fill=D.INK)
            x = S.M
            for i in range(a + b):
                if k < shown or q >= 1:
                    d.rectangle((x, y + 70, x + (110 if i < a else 64), y + 104), fill=D.HOT if i < a else D.INK)
                x += (110 if i < a else 64) + 14
                k += 1
            if not a + b:
                d.text((S.M, y + 66), "none", font=D.font("mono", 30), fill=D.MUTE)
            for n, old, what, yy in ((a, a0, "carrier", 16), (b, b0, "landing ship", 62)):
                if n != old and q >= .8:
                    t = f"{abs(n - old)} {what}{'s' * (abs(n - old) > 1)}"
                    f = D.font("mono", 27)
                    x = S.M + S.w - f.getlength(t)
                    d.text((x, y + yy + 4), t, font=f, fill=D.UP if n > old else D.DOWN)
                    D.arrow(im, x - 36, y + yy + 8, 22, n > old)
            y += high
        f = D.font("mono", 26)
        d.rectangle((S.M, S.bottom - 74, S.M + 50, S.bottom - 54), fill=D.HOT)
        d.text((S.M + 64, S.bottom - 80), "aircraft carrier", font=f, fill=D.MUTE)
        d.rectangle((S.M + 380, S.bottom - 74, S.M + 410, S.bottom - 54), fill=D.INK)
        d.text((S.M + 424, S.bottom - 80), "large landing ship", font=f, fill=D.MUTE)
        D.write(im, (S.M, S.bottom - 38), note, 26, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()) + 3 * len(rows), 8
    return draw


def months(S, src, handle, label, head, bars, hot, note=""):
    """Amounts by month from one zero line: (month, value). The months in `hot` are highlighted."""
    size = P.best(head, (68, 62, 56, 50, 44), S.w, 300, gap=1.1)
    peak = max(v for _, v in bars) or 1

    def draw(q, z):
        im, y = S.page(label, src, handle)
        y = D.write(im, (S.M, y), head, size, S.w, gap=1.1) + 90
        d, step, y1 = ImageDraw.Draw(im), S.w / len(bars), S.bottom - 150
        f, small = D.font("bold", 30), D.font("mono", 26)
        for i, (name, v) in enumerate(bars):
            e = min(1, max(0, q * 1.8 - i / len(bars) * .8))
            x, t = S.M + step * i, y1 - (y1 - y) * v / peak * (1 - (1 - e) ** 3)
            if v:
                d.rectangle((x + 5, t, x + step - 5, y1), fill=D.HOT if name in hot else D.BAR)
            if e >= 1 and v >= peak * .06:
                s = P.num(v)
                d.text((x + step / 2 - f.getlength(s) / 2, t - 42), s, font=f, fill=D.INK)
            d.text((x + step / 2 - small.getlength(name) / 2, y1 + 14), name, font=small, fill=D.MUTE)
        d.line((S.M, y1, S.M + S.w, y1), fill=D.MUTE, width=3)
        D.write(im, (S.M, y1 + 66), note, 28, S.w, "mono", D.MUTE, 1.3)
        return im
    draw.live, draw.words, draw.secs = False, len(f"{head} {note}".split()) + len(bars), 7
    return draw
