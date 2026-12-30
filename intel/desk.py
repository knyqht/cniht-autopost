"""Makes the pieces the owner asks for on the desk (desk/, a private page): their media and their own words, as a post, a reel or a meme.
python -m intel.desk   Runs on GitHub, whose log is public, so nothing from an item is ever printed. Rules: intel/ROBOT.md.
"""
import base64
import json
import os
import re
import secrets
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageDraw, ImageOps

from . import alert as A, analyse, check, collect, design as D, pieces as P
from .footage import picture, run

PART, SECS, ALL = 16 << 20, 30, 80  # bytes in one part; seconds used of one video, and of all together
HANDLE = "@cniht"
LABEL = {"mine": "", "permission": "", "official": "OFFICIAL", "screenshot": "SCREENSHOT"}


class Desk:
    """The locked store behind the page. Everything is encrypted before it leaves, with the item's own key."""

    def __init__(s, url, key, access=()):
        s.url, s.net = url.rstrip("/") + "/api/items", requests.Session()
        s.net.headers.update({"x-robot-key": key} | dict(zip(("CF-Access-Client-Id", "CF-Access-Client-Secret"), access)))

    def ask(s, method, path="", **k):
        r = s.net.request(method, s.url + path, timeout=120, allow_redirects=False, **k)
        if r.status_code != 200:
            raise RuntimeError(f"the desk answered {r.status_code}")
        return r

    def get(s, key, i, n, parts):
        out = b""
        for k in range(parts):
            at = f"{i}/in/{n}/{k}"
            b = s.ask("GET", "/" + at).content
            out += AESGCM(key).decrypt(b[:12], b[12:], at.encode())
        return out

    def put(s, key, i, n, data):
        parts = [data[k:k + PART] for k in range(0, len(data), PART)]
        for k, b in enumerate(parts):
            at, iv = f"{i}/out/{n}/{k}", secrets.token_bytes(12)
            s.ask("PUT", "/" + at, data=iv + AESGCM(key).encrypt(iv, b, at.encode()))
        return len(parts)


def drawable(text):
    """Only letters the font has; the same list as UNDRAWN on the page. The caption keeps everything."""
    return re.sub(r" {2,}", " ", re.sub(r"[^\n\x20-\x7e\u00a0-\u017f\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u20ac\u20b9]", "", text)).strip()


def split(text, most=620):
    """Long words go on over several pages, parted at the end of a sentence where possible."""
    out = []
    while len(text) > most:
        k = max(text.rfind(c, most // 2, most) + 1 for c in ".!?\n") or text.rfind(" ", 0, most) + 1 or most
        out.append(text[:k].strip())
        text = text[k:].strip()
    return out + [text] if text else out


def still(path):
    """A photo the right way up, as new pixels: hidden details such as where it was taken are not carried over."""
    with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((2400, 2400))
        return Image.alpha_composite(Image.new("RGBA", im.size, D.BG), im.convert("RGBA")).convert("RGB")


def film(path, w, h, secs, fps=P.FPS):
    """The start of a video as JPEG frames that fit inside w x h."""
    raw = run(path, "-ss", "0", "-t", str(secs), "-an", "-vf", f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos",
              "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3")
    shots = [b"\xff\xd8\xff" + p for p in raw.split(b"\xff\xd8\xff")[1:]]
    if not shots:
        raise ValueError("a video could not be read")
    return shots


def own_sound(path, secs, sr=48000):
    try:
        return np.frombuffer(run(path, "-ss", "0", "-t", str(secs), "-vn", "-f", "s16le", "-ac", "1", "-ar", str(sr)), "<i2")
    except Exception:  # a video without sound
        return np.zeros(0, "<i2")


def show(S, src, label, f, words="", above=""):
    """One of the owner's files, whole and uncut: a picture, or the frames of a video. `above` is a meme's text, `words` the context under it."""
    shots = f["shots"]
    first = shots if isinstance(shots, Image.Image) else picture(shots[0])
    top = S.top
    if above:
        size = next((s for s in (88, 76, 66, 58, 50, 44, 38) if P.tall(above, s, S.w, gap=1.12) <= (S.bottom - S.top) * .4), 34)
        top += P.tall(above, size, S.w, gap=1.12) + 36
    elif label:
        top += 72
    small = next((s for s in (44, 38, 34) if P.tall(words, s, S.w, "mono", 1.35) <= 260), 28)
    below = P.tall(words, small, S.w, "mono", 1.35) + 36 if words else 0
    room = S.bottom - top - below
    k = min(S.w / first.width, room / first.height)
    w, h = max(1, round(first.width * k)), max(1, round(first.height * k))
    x, y = S.M + (S.w - w) // 2, top + (room - h) // 2 if above or not words else top
    fit = lambda im: im.resize((w, h), Image.LANCZOS)
    one = fit(first) if isinstance(shots, Image.Image) else None

    def draw(q, z):
        im = D.canvas(S.W, S.H)
        if above:
            D.write(im, (S.M, S.top), above, size, S.w, gap=1.12)
        elif label:
            D.write(im, (S.M, S.top), label, 30, S.w, "mono", D.HOT)
        if not (above and one and S.reel and z < .3 and q < 1):  # in a meme reel the words come first, then the picture
            im.paste(one or fit(picture(shots[min(len(shots) - 1, int(z * len(shots)))])), (x, y))
        if label == LABEL["screenshot"]:
            ImageDraw.Draw(im).rectangle((x - 3, y - 3, x + w + 2, y + h + 2), outline=D.HOT, width=3)
        if words:
            D.write(im, (S.M, y + h + 36), words, small, S.w, "mono", gap=1.35)
        S.foot(im, src, HANDLE)
        return im
    draw.live, draw.words = one is None or bool(above), len((above + " " + words).split()) + 6
    draw.pcm = f.get("pcm")
    if one is None:
        draw.secs = len(shots) / P.FPS
    return draw


def saying(S, text):
    """A meme of words alone."""
    def draw(q, z):
        im = D.canvas(S.W, S.H)
        size = next((s for s in (120, 104, 92, 80, 70, 60, 52, 44) if P.tall(text, s, S.w, gap=1.12) <= S.bottom - S.top), 36)
        D.write(im, (S.M, S.top + (S.bottom - S.top - P.tall(text, size, S.w, gap=1.12)) // 2), text, size, S.w, gap=1.12)
        S.foot(im, "", HANDLE)
        return im
    draw.live, draw.words = False, len(text.split())
    return draw


def load(files, S):
    """Opens each file: adds `shots`, and for a reel the sound of videos that keep theirs."""
    left = ALL
    for f in files:
        if not f["type"].startswith("video"):
            f["shots"] = still(f["path"])
        elif S.reel:
            secs = min(SECS, left)
            if secs < 1:
                raise ValueError(f"the videos are longer than {ALL} seconds together")
            f["shots"] = film(f["path"], S.w, S.bottom - S.top, secs)
            left -= len(f["shots"]) / P.FPS
            if f["sound"]:
                f["pcm"] = own_sound(f["path"], len(f["shots"]) / P.FPS)
        else:
            shots = film(f["path"], 1600, 1600, SECS, 1)
            f["shots"] = picture(shots[len(shots) // 2])


def by(f):
    return f["credit"] if f["whose"] in ("permission", "official") else ""


def meme(a, S):
    text = drawable(a["context"]) if a["show"] else ""
    pages = [show(S, by(f), "", f, drawable(f["context"]), text if i == 0 else "") for i, f in enumerate(a["files"])]
    cap = "\n\n".join(t for t in (a["context"], *(f["context"] for f in a["files"])) if t) or "No words needed."
    credit = "".join(f"\nCredit: {c}" for c in dict.fromkeys(filter(None, map(by, a["files"]))))
    return pages or [saying(S, text)], f"{cap}\n{credit}\nSend this to someone who needs it. What would you add?\n\n#memes #dailymemes #humor #relatable".replace("\n\n\n", "\n\n")


def info(a, S, recs, now, tmp):
    """The owner's headline, words and files. A statement they ticked adds what the robot knows about it: its text, the place from space, our counts."""
    head, words = a["headline"], a["context"]
    items = (A.data(recs[-1], "official") or {}).get("action", []) if recs else []
    said = [x for x in items if x["url"] in a["backs"]][:3]
    today, texts = A.day(now.astimezone(A.ET)), [x[k] for x in said for k in ("title", "text")]
    credits = list(dict.fromkeys(filter(None, map(by, a["files"]))))
    src = f"{said[0]['by']}, {said[0]['url']}" if said else ""
    t = A.topic(head, words, *texts) if said else None  # only a real statement opens the robot's own charts
    limits = ("This is the publisher's own account. We have not checked it independently." if said else f"We found no official statement for this when we looked on {today}.",
              "First reports often change. Look at the source before you share.")
    e = {"chip": "WHAT WE KNOW" if said else "UNVERIFIED", "head": drawable(head), "label": "THE CONTEXT", "text": drawable(words), "note": f"Written by {HANDLE}, {today}", "at": now, "statements": said,
         "topic": t, "region": A.TOPICS[t][1] if t in A.TOPICS else None, "place": A.place(head, words, *texts) if said else None, "limits": limits, "src": src}
    rest, more, _ = A.gather(e, recs, now, S, HANDLE)
    photo = next((f for f in a["files"] if f["whose"] != "screenshot"), None)
    if photo:  # a page only ever carries the credit of what is on it: the owner's words never look like somebody else's
        p = photo["shots"] if isinstance(photo["shots"], Image.Image) else picture(photo["shots"][0])
        p.save(tmp / "cover.png")
    cover = P.cover(S, "", HANDLE, e["chip"], e["head"], today, tmp / "cover.png" if photo else None, by(photo) if photo else "")
    mine = [show(S, by(f), LABEL[f["whose"]] or "WHAT IT SHOWS", f, drawable(f["context"])) for f in a["files"]]
    context = [P.text(S, "", HANDLE, e["label"], t, e["note"]) for t in split(e["text"])]
    others = rest[1:-1] if said else []  # without a statement `gather` only repeats the context
    pages = ([cover, *context, *mine, *others])[:9] + [rest[-1]]
    cap = [head, f"{today}. " + ("" if said else "Unverified: we found no official statement for this."), words, *(f["context"] for f in a["files"]), " ".join(limits if said else limits[1:]),
           "\n".join([f"Source: {src if said else (', '.join(credits) or 'shown in the pictures')}", *(f"Also: {x['by']}, {x['url']}" for x in said[1:]), *(f"Credit: {c}" for c in credits), *more, *(A.licences(e) if said else ())]),
           "Send this to someone who follows the news. What do you make of it?", "#news #worldnews #explained #currentaffairs"]
    return pages, "\n\n".join(c.strip() for c in cap if c.strip())


def track(pages):
    """The videos' own sound at the right moment, and silence everywhere else. No music is added."""
    def write(path, secs, starts, sr=48000):
        a = np.zeros(int(secs * sr), "<i2")
        for d, t in zip(pages, starts):
            pcm = getattr(d, "pcm", None)
            if pcm is not None:
                k = int(t * sr)
                n = min(len(pcm), len(a) - k)
                a[k:k + n] = pcm[:n]
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(sr)
            f.writeframes(a.tobytes())
    return write


def problems(folder, is_meme):
    """The robot's own gate. The owner's words may hold a brace or the word None, and a meme makes no claims and may be one picture."""
    skip = r"unfilled" + (r"|banned|no source|no date" if is_meme else "")
    bad = [p for p in check.problems(folder) if not re.match(skip, p)]
    one = [check.size(s) for s in folder.glob("slide-*.jpg")] == [(1080, 1350)]
    return [p for p in bad if not (is_meme and one and p.startswith("slides"))]


def make(a, reel, folder, recs, now):
    S = P.Size(reel)
    a["files"] = [f for f in a["files"] if f["whose"] in LABEL]  # someone else's never gets in, whatever the page sent
    load(a["files"], S)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        pages, cap = meme(a, S) if a["type"] == "meme" else info(a, S, recs, now, Path(t))
        (folder / "caption.txt").write_text(cap, "utf8")
        if reel:
            P.reel(folder, pages, S, track(pages))
        else:
            P.carousel(folder, pages, S)
    return problems(folder, a["type"] == "meme")


def job(desk, i, now, recs):
    """One order from the page. The files exist here only while the piece is made."""
    key, kind = None, None
    try:
        got = desk.ask("GET", "/" + i).json()
        key, kind = base64.b64decode(got["key"]), got["kind"]
        a = json.loads(desk.get(key, i, 0, 1))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            t = Path(t)
            for f in a["files"]:
                f["path"] = t / f"{int(f['n'])}.bin"
                f["path"].write_bytes(desk.get(key, i, int(f["n"]), int(f["parts"])))
            out = t / "out"
            out.mkdir()
            if bad := make(a, kind == "reel", out, recs, now):
                raise Held("Held back: " + ", ".join(bad) + ".")
            done = [{"name": f"cniht-{p.name}", "type": "video/mp4" if p.suffix == ".mp4" else "image/jpeg", "n": n, "parts": desk.put(key, i, n, p.read_bytes())}
                     for n, p in enumerate(sorted((*out.glob("slide-*.jpg"), *out.glob("reel.mp4")), key=lambda p: (len(p.name), p.name)), 1)]
            desk.put(key, i, 0, json.dumps({"caption": (out / "caption.txt").read_text("utf8"), "files": done}).encode())
        state, note = "ready", ""
    except Held as x:
        state, note = "failed", str(x)
    except Exception as x:  # its text could quote the item, and this log is public
        print("a desk job broke:", type(x).__name__)
        state, note = "failed", "The robot could not make this. Open it to change something, or wipe it."
    desk.ask("POST", f"/{i}/done", json={"state": state, "note": note})
    return state, kind


class Held(Exception):
    pass


def main():
    from autopost.__main__ import notify
    url = os.environ.get("DESK_URL", "").strip()
    if not url:
        return print("the desk is not set up")
    desk = Desk(url, os.environ["DESK_ROBOT_KEY"], [os.environ[k] for k in ("DESK_ACCESS_ID", "DESK_ACCESS_SECRET") if os.environ.get(k)])
    jobs = [m["id"] for m in desk.ask("GET").json() if m["state"] == "job"]
    print(len(jobs), "to make")
    recs = analyse.load() if jobs else []
    for i in reversed(jobs):  # oldest first
        state, kind = job(desk, i, datetime.now(timezone.utc), recs)
        notify(f"Your {kind} is ready" if state == "ready" else "The desk needs you", "Open the desk to see it." if state == "ready" else "A piece could not be made. Open the desk to see why.",
               "package" if state == "ready" else "warning", url)


if __name__ == "__main__":
    main()
