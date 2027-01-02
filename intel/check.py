"""The last gate before publishing: returns a list of problems, empty when the piece may go out."""
import re
import subprocess

import imageio_ffmpeg
from PIL import Image

from . import blocked, design

BANNED = r"imminent|confirmed|proof|proves that|will (attack|strike|invade|bomb)|about to|world war|guaranteed|breaking|odds|polymarket|kalshi"
# The robot informs, it never sets the viewer a guess or a quiz (owner, 31 December 2026). Only what is aimed at the viewer counts:
# an official who says "our allies tell us" or "what has changed since May" must not cost a real alert.
QUIZ = (r"\b(guess (what|where|which|who|how|the|this)|(take a|your( best)?) guess|quiz|riddle|true or false|spot (the (difference|change)|what)|name this"
        r"|tell us (in the comments|below|what you (see|spot|notice)))\b"
        r"|\b(what(['\u2019]s| is| has)? (changed|different)|(where|what|which \w+) is this|(can|could|did|do) you (see|spot|find|notice|tell|know|name|count))\b[^.!?\n]{0,80}\?")


def size(path):
    with Image.open(path) as im:
        return im.size


def quality(reel):
    """(shorter side in pixels, frames per second) of a video; zeros if it cannot be read."""
    out = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(reel)], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})\b.*?([\d.]+) fps", out)
    return (min(int(m[1]), int(m[2])), float(m[3])) if m else (0, 0)


def problems(folder, own=False):
    """`own`: made by the robot itself. Then it asks the viewer nothing at all."""
    out, cap = [], (folder / "caption.txt").read_text("utf8")
    seen = "\n".join((cap, *design.SAID))  # the caption and every word on the screen
    design.SAID.clear()
    if hit := re.search(rf"\b({BANNED})\b", seen if own else cap, re.I):
        out.append(f"banned wording: {hit[0]}")
    if hit := re.search(QUIZ, seen, re.I):
        out.append(f"quiz wording: {hit[0]}")
    elif own and "?" in seen:
        out.append("it asks a question")
    if own and (hit := blocked.named(seen)):
        out.append(f"it names a place the robot makes nothing about: {hit}")
    if re.search("cniht", cap, re.I):  # owner, 31 December 2026
        out.append("it names the account")
    if len(cap) > 2200 or cap.count("#") > 5:
        out.append("caption too long or too many hashtags")
    if not re.search(r"^(Source|Sources|Contains modified Copernicus)", cap, re.M):
        out.append("no source line")
    if not re.search(r"\b\d{1,2} [A-Z][a-z]+ 20\d\d", cap):
        out.append("no date")
    if re.search(r"\bnan\b|\bNone\b(?! of)|\{|\}", cap):
        out.append("unfilled value in caption")
    slides, reel = list(folder.glob("slide-*.jpg")), folder / "reel.mp4"
    if reel.exists():
        if not 20_000 < reel.stat().st_size < 90_000_000:  # a short reel of words alone is about 70 kB
            out.append("reel file size looks wrong")
        side, fps = quality(reel)
        if side < 720 or fps < 29.9:  # the owner's minimum: 720p and 30 fps
            out.append(f"reel quality too low: {side}p, {fps:g} fps")
    elif not 2 <= len(slides) <= 10 or any(size(s) != (1080, 1350) for s in slides):
        out.append("slides missing or wrong size")
    return out
