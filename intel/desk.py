"""Makes the pieces the owner asks for on the desk (desk/, a private page): a post, a reel or a meme from their media and their context.
The context is guidance for the robot and is never printed: a language model on the desk's own Cloudflare account (`think`) writes the words from it.
python -m intel.desk   Runs on GitHub, whose log is public, so nothing from an item is ever printed. Rules: intel/ROBOT.md.
"""
import base64
import contextlib
import io
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageDraw, ImageOps

from . import alert as A, analyse, check, collect, design as D, pieces as P
from .footage import picture, run

PART, SECS, ALL = 16 << 20, 30, 80  # bytes in one part; seconds used of one video, and of all together
WAIT = 90  # seconds a woken run looks for its job
HANDLE = "@cniht"
LABEL = {"mine": "", "permission": "", "official": "OFFICIAL", "screenshot": "SCREENSHOT"}


class Gone(RuntimeError):
    """The item was wiped, is finished, or has not reached this side of the store yet."""


class Desk:
    """The locked store behind the page. Everything is encrypted before it leaves, with the item's own key."""

    def __init__(s, url, key, access=()):
        s.url, s.net = url.rstrip("/") + "/api/items", requests.Session()
        s.net.headers.update({"x-robot-key": key} | dict(zip(("CF-Access-Client-Id", "CF-Access-Client-Secret"), access)))

    def ask(s, method, path="", **k):
        r = s.net.request(method, s.url + path, timeout=120, allow_redirects=False, **k)
        if r.status_code == 404:
            raise Gone("not there")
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

    def think(s, i, messages):
        """The language model's answer. It runs behind the desk (worker.js), only for an open job, and keeps nothing."""
        return s.ask("POST", f"/{i}/think", json={"messages": messages}).json()["text"]


GUIDE = """You write the words for one Instagram piece of @cniht. The input is JSON. "context" (one for the piece, one per file) holds the owner's PRIVATE notes to you:
facts, background, the idea, the mood, wishes. Understand them, then shape the piece to fit. Never copy the notes, never mention them, follow the wishes in them,
and leave out anything about the owner's private life or marked as not for publishing.
Answer with one JSON object and nothing else:
"headline": the words on the piece. If the input has a headline, repeat it exactly.
"points": short texts for pages of their own.
"lines": one short line under each file, in the order of "files", or "" when the picture speaks for itself. As many as there are files.
"caption": the text below the piece: the background from the notes that a reader needs but that is not on the piece. No hashtags, no links, no call to share.
Plain, natural English, or the language the notes ask for, on the piece always in Latin letters. No emojis except in the caption."""
MEME = """This is a MEME. The headline is the joke itself: short, dry, instantly understood, at most 15 words, built from the point of the notes and not a summary of them.
Never explain the joke on the piece. "points" is []. "lines" are "" unless a second beat makes it funnier (at most 10 words).
The caption is one to three sentences that carry what the joke leaves out. Do not state made-up facts about real people as true, and mock no one for what they are."""
INFO = """This is an INFO piece. Use only facts from the notes and "statements": add no fact, name, date, number, cause or motive of your own, and never predict.
If the notes are unsure of something, say so. The headline says what happened in at most 12 words. "points" has 1 to 3 items, each one or two short sentences, at most 25 words,
the most important first, without repeating the headline. "lines" say what the picture shows, at most 15 words. The caption is two to five sentences.
Never use these words: imminent, confirmed, proof, breaking, guaranteed, about to, world war, odds, will attack, will strike, will invade."""


def faults(w, a, given):
    """What is wrong with the model's words, told in a way it can correct."""
    info, on = a["type"] != "meme", [w["points"], w["lines"], [] if a["headline"] else [w["headline"]]]
    piece, out = [t for part in on for t in part], []
    if not w["headline"]:
        out.append("the headline is missing")
    if len(w["headline"]) > 120 or any(len(t) > 220 for t in w["points"]) or any(len(t) > 130 for t in w["lines"]) or len(w["caption"]) > 900 or len(w["points"]) > 3:
        out.append("something is too long")
    if len(w["lines"]) != len(a["files"]):
        out.append(f"lines must have exactly {len(a['files'])} items")
    if not w["caption"] or re.search(r"#|https?:", w["caption"]):
        out.append("the caption must have text, without hashtags or links")
    plain = lambda t: re.findall(r"[^\W_]+", t.lower())
    notes = [" ".join(plain(t)) for t in (a["context"], *(f["context"] for f in a["files"]))]
    if any(f" {' '.join(p[k:k + 8])} " in f" {n} " for p in map(plain, piece) for k in range(len(p) - 7) for n in notes):
        out.append("the piece copies the private notes: say it in your own, shorter words")
    if any(len(drawable(t)) < len(re.sub(r"\s+", " ", t)) for t in piece):
        out.append("on the piece use Latin letters only, no emojis")
    if info:
        every = " ".join((*piece, w["caption"]))
        if hit := re.search(rf"\b({check.BANNED})\b", every, re.I):
            out.append(f"do not use the words '{hit[0]}'")
        if new := set(re.findall(r"\d+", every)) - set(re.findall(r"\d+", given)):
            out.append(f"these numbers are not in the input: {', '.join(sorted(new))}")
        if not w["points"]:
            out.append("points needs at least one item")
    return out


def words(a, said, reel, think):
    """The words of the piece, shaped by the owner's context. Without any context there is nothing to shape: only the headline is used."""
    if not any((a["context"], *(f["context"] for f in a["files"]))):
        return {"headline": a["headline"], "points": [], "lines": [""] * len(a["files"]), "caption": ""}
    given = json.dumps({"format": "reel" if reel else "post", "headline": a["headline"], "context": a["context"],
                        "files": [{"kind": f["type"].split("/")[0], "whose": f["whose"], "context": f["context"]} for f in a["files"]],
                        "statements": [{k: x[k] for k in ("by", "title", "text", "at")} for x in said]}, ensure_ascii=False)
    talk = [{"role": "system", "content": GUIDE + "\n" + (MEME if a["type"] == "meme" else INFO)}, {"role": "user", "content": given}]
    for n in range(4):
        try:
            text = think(talk)
            got = json.loads(text[text.index("{"):text.rindex("}") + 1])
            row = lambda k: [str(t or "").strip() for t in got.get(k) or []]
            w = {"headline": a["headline"] or str(got["headline"] or "").strip(), "points": [t for t in row("points") if t] if a["type"] != "meme" else [], "lines": row("lines"),
                 "caption": str(got["caption"] or "").strip()}
        except Gone:  # wiped while it was being made
            raise
        except (RuntimeError, OSError):  # busy, or no connection
            time.sleep(15 * (n + 1))
            continue
        except (ValueError, KeyError, TypeError, AttributeError):  # not the JSON that was asked for
            continue
        if not (bad := faults(w, a, given)):
            return w
        talk[2:] = [{"role": "assistant", "content": text}, {"role": "user", "content": "Correct this and send the whole JSON again: " + "; ".join(bad) + "."}]
    raise Held("The robot could not write the words this time. Open it and send it again.")


def drawable(text):
    """Only letters the font has; the same list as UNDRAWN on the page. The caption keeps everything."""
    return re.sub(r" {2,}", " ", re.sub(r"[^\n\x20-\x7e\u00a0-\u017f\u2013\u2014\u2018\u2019\u201c\u201d\u2026\u20ac\u20b9]", "", text)).strip()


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
    """One of the owner's files, whole and uncut: a picture, or the frames of a video. `above` is a meme's text, `words` the line under it."""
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
    n = P.typed(S, text)

    def draw(q, z):
        im = D.canvas(S.W, S.H)
        size = next((s for s in (120, 104, 92, 80, 70, 60, 52, 44) if P.tall(text, s, S.w, gap=1.12) <= S.bottom - S.top), 36)
        D.write(im, (S.M, S.top + (S.bottom - S.top - P.tall(text, size, S.w, gap=1.12)) // 2), text, size, S.w, gap=1.12,
                shown=round(n * q) if n and q < 1 else None)
        S.foot(im, "", HANDLE)
        return im
    draw.live, draw.words, draw.typed = False, len(text.split()), n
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


def meme(a, S, think):
    w = words(a, [], S.reel, think)
    text, lines = (drawable(w["headline"]), w["lines"]) if a["show"] else ("", [""] * len(a["files"]))
    pages = [show(S, by(f), "", f, drawable(t), text if i == 0 else "") for i, (f, t) in enumerate(zip(a["files"], lines))]
    cap = w["caption"] or w["headline"] or "No words needed."
    credit = "".join(f"\nCredit: {c}" for c in dict.fromkeys(filter(None, map(by, a["files"]))))
    return pages or [saying(S, text)], f"{cap}\n{credit}\nSend this to someone who needs it. What would you add?\n\n#memes #dailymemes #humor #relatable".replace("\n\n\n", "\n\n")


def info(a, S, recs, now, tmp, think):
    """The owner's files, with words shaped by their context. A statement they ticked adds what the robot knows about it: its text, the place from space, our counts."""
    items = (A.data(recs[-1], "official") or {}).get("action", []) if recs else []
    said = [x for x in items if x["url"] in a["backs"]][:3]
    w = words(a, said, S.reel, think)
    head, about = w["headline"], " ".join((a["context"], *w["points"]))  # the context helps to find the topic and the place, and is not shown
    today, texts = A.day(now.astimezone(A.ET)), [x[k] for x in said for k in ("title", "text")]
    credits = list(dict.fromkeys(filter(None, map(by, a["files"]))))
    src = f"{said[0]['by']}, {said[0]['url']}" if said else ""
    t = A.topic(head, about, *texts) if said else None  # only a real statement opens the robot's own charts
    limits = ("This is the publisher's own account. We have not checked it independently." if said else f"We found no official statement for this when we looked on {today}.",
              "First reports often change. Look at the source before you share.")
    e = {"chip": "WHAT WE KNOW" if said else "UNVERIFIED", "head": drawable(head), "label": "IN SHORT", "text": " ".join(w["points"]), "note": f"Written by {HANDLE}, {today}", "at": now, "statements": said,
         "topic": t, "region": A.TOPICS[t][1] if t in A.TOPICS else None, "place": A.place(head, about, *texts) if said else None, "limits": limits, "src": src}
    rest, more, _ = A.gather(e, recs, now, S, HANDLE)
    photo = next((f for f in a["files"] if f["whose"] != "screenshot"), None)
    if photo:  # a page only ever carries the credit of what is on it: the owner's words never look like somebody else's
        p = photo["shots"] if isinstance(photo["shots"], Image.Image) else picture(photo["shots"][0])
        p.save(tmp / "cover.png")
    cover = P.cover(S, "", HANDLE, e["chip"], e["head"], today, tmp / "cover.png" if photo else None, by(photo) if photo else "")
    mine = [show(S, by(f), LABEL[f["whose"]] or "WHAT IT SHOWS", f, drawable(t)) for f, t in zip(a["files"], w["lines"])]
    short = [P.text(S, "", HANDLE, e["label"], drawable(t), e["note"]) for t in w["points"]]
    end = [] if S.reel else rest[-1:]  # only a carousel closes with what it does not tell; a reel's caption says it
    others = rest[1:len(rest) - len(end)] if said else []  # without a statement `gather` only repeats the points
    pages = [cover, *short, *mine, *others][:9] + end
    cap = [head, f"{today}. " + ("" if said else "Unverified: we found no official statement for this."), w["caption"], " ".join(limits if said else limits[1:]),
           "\n".join([f"Source: {src if said else (', '.join(credits) or 'shown in the pictures')}", *(f"Also: {x['by']}, {x['url']}" for x in said[1:]), *(f"Credit: {c}" for c in credits), *more, *(A.licences(e) if said else ())]),
           "Send this to someone who follows the news. What do you make of it?", "#news #worldnews #explained #currentaffairs"]
    return pages, "\n\n".join(c.strip() for c in cap if c.strip())


def problems(folder, is_meme):
    """The robot's own gate. The words may hold a brace or the word None, and a meme makes no claims and may be one picture."""
    skip = r"unfilled" + (r"|banned|no source|no date" if is_meme else "")
    bad = [p for p in check.problems(folder) if not re.match(skip, p)]
    one = [check.size(s) for s in folder.glob("slide-*.jpg")] == [(1080, 1350)]
    return [p for p in bad if not (is_meme and one and p.startswith("slides"))]


def make(a, reel, folder, recs, now, think):
    S = P.Size(reel)
    a["files"] = [f for f in a["files"] if f["whose"] in LABEL]  # someone else's never gets in, whatever the page sent
    load(a["files"], S)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        pages, cap = meme(a, S, think) if a["type"] == "meme" else info(a, S, recs, now, Path(t), think)
        (folder / "caption.txt").write_text(cap, "utf8")
        if reel:
            P.reel(folder, pages, S)
        else:
            P.carousel(folder, pages, S)
    return problems(folder, a["type"] == "meme")


def job(desk, i, now, recs):
    """One order from the page. The files exist here only while the piece is made. No state means it is not there to make."""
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
            with contextlib.redirect_stdout(io.StringIO()):  # the page makers print place names, and this log is public
                bad = make(a, kind == "reel", out, recs, now, lambda talk: desk.think(i, talk))
            if bad:
                raise Held("Held back: " + ", ".join(bad) + ".")
            done = [{"name": f"cniht-{p.name}", "type": "video/mp4" if p.suffix == ".mp4" else "image/jpeg", "n": n, "parts": desk.put(key, i, n, p.read_bytes())}
                     for n, p in enumerate(sorted((*out.glob("slide-*.jpg"), *out.glob("reel.mp4")), key=lambda p: (len(p.name), p.name)), 1)]
            desk.put(key, i, 0, json.dumps({"caption": (out / "caption.txt").read_text("utf8"), "files": done}).encode())
        state, note = "ready", ""
    except Gone:
        return None, kind
    except Held as x:
        state, note = "failed", str(x)
    except Exception as x:  # its text could quote the item, and this log is public
        print("a desk job broke:", type(x).__name__)
        state, note = "failed", "The robot could not make this. Open it to change something, or wipe it."
    try:
        desk.ask("POST", f"/{i}/done", json={"state": state, "note": note})
    except Gone:
        return None, kind
    return state, kind


class Held(Exception):
    pass


def main():
    from autopost.__main__ import notify
    url = os.environ.get("DESK_URL", "").strip()
    if not url:
        return print("the desk is not set up")
    desk = Desk(url, os.environ["DESK_ROBOT_KEY"], [os.environ[k] for k in ("DESK_ACCESS_ID", "DESK_ACCESS_SECRET") if os.environ.get(k)])
    # The desk wakes this run the moment a button is pressed, but its store can take a minute to show a new item everywhere: look again until it is there.
    until, seen, recs = time.monotonic() + (WAIT if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" else 0), set(), None
    while True:
        jobs, before = [m["id"] for m in desk.ask("GET").json() if m["state"] == "job" and m["id"] not in seen], len(seen)
        for i in reversed(jobs):  # oldest first
            recs = analyse.load() if recs is None else recs
            state, kind = job(desk, i, datetime.now(timezone.utc), recs)
            if not state:
                continue
            seen.add(i)
            notify(f"Your {kind} is ready" if state == "ready" else "The desk needs you", "Open the desk to see it." if state == "ready" else "A piece could not be made. Open the desk to see why.",
                   "package" if state == "ready" else "warning", url)
        if len(seen) == before:  # after making something it looks once more, for what was sent meanwhile
            if seen or time.monotonic() >= until:
                break
            time.sleep(10)
    print(len(seen), "made")


if __name__ == "__main__":
    main()
