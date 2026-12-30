"""Real video for alert reels, from DVIDS, the US military's public library (public domain, free for commercial use, credit and disclaimer needed).
Always shown as file footage: filmed before the event, near it, and never as the event itself. Needs a free key in the DVIDS_KEY secret; without it
reels are made as before. Rules: intel/ROBOT.md."""
import io
import os
import re
import subprocess
import tempfile
from datetime import date, timedelta

import imageio_ffmpeg
import numpy as np
import requests
from PIL import Image

API = "https://api.dvidshub.net"
SITE = "https://github.com"  # the website the key was registered for: DVIDS refuses a key used without naming it
DISCLAIMER = "The appearance of U.S. Department of War (DoW) visual information does not imply or constitute DoW endorsement."
# the US command that covers each watched region
COMMAND = {"Caribbean and Florida": "USSOUTHCOM", "Middle East": "USCENTCOM", "Eastern Europe": "USEUCOM", "Taiwan and East Asia": "USPACOM",
           "Northern South America": "USSOUTHCOM", "Northern Europe": "USEUCOM"}
# a command covers far more than one region, so the clip's own words must also name the region
_SOUTH = r"caribbean|puerto rico|southern command area|"
NEAR = {k: re.compile(rf"\b({v})\b", re.I) for k, v in {
    "Caribbean and Florida": _SOUTH + "cuba|guantanamo( bay)?|florida straits?", "Northern South America": _SOUTH + "colombia|guyana|suriname|trinidad|cura[cç]ao|panama|ecuador",
    "Middle East": "middle east|5th fleet|central command area|red sea|arabian (sea|gulf)|persian gulf|gulf of (oman|aden)|strait of hormuz",
    "Eastern Europe": "eastern europe|poland|romania|bulgaria|hungary|slovakia|moldova|lithuania|latvia|estonia|black sea|eastern flank",
    "Northern Europe": "norway|sweden|finland|denmark|iceland|greenland|lithuania|latvia|estonia|baltic( sea)?|north sea|norwegian sea|arctic",
    "Taiwan and East Asia": "7th fleet|japan|okinawa|(south )?korea|taiwan|philippines?|(south|east) china sea|philippine sea|sea of japan"}.items()}
SHOW = re.compile(r"\b(aircraft|flight|take ?off|takes? off|launch(es)?|landings?|carrier|destroyer|ship|uss|flight deck|patrol|poseidon|hercules|black ?hawks?|osprey|"
                  r"f-?\d\d|p-8|c-\d+|mv-22b?|uh-60s?|jets?|helicopters?)\b", re.I)
# people hurt, weapons being used or loaded (it would suggest they were the ones used), and things that are not about the event
SKIP = re.compile(r"strike|kinetic|casualt|wounded|injur|medical|medevac|rescue|funeral|memorial|remains|fallen|bomb|munition|missile|live.?fire|detaine|interview|"
                  r"christmas|holiday|santa|band\b|ceremony|year in review|air ?show|courtesy|colloquium|conference|symposium|panel(ist)?s?\b|plenary|session|foreign military sale|california", re.I)
DAYS, SECS, SIDE = 30, 6.5, 1080


def filmed(a):
    """The day of filming. It opens the VIRIN (261222-F-...); the library's own date field can be a day early."""
    m = re.match(r"(\d\d)(\d\d)(\d\d)-", a.get("virin") or "")
    return date(2000 + int(m[1]), int(m[2]), int(m[3])) if m else date.fromisoformat(a["date"][:10])


def usable(a, region, event):
    """Suitable to show beside an event in that region on that day."""
    words = " ".join(str(a.get(k) or "") for k in ("title", "description", "credit", "location"))
    return bool(SHOW.search(a["title"]) and NEAR[region].search(words)) and not SKIP.search(words) and timedelta(0) < event - filmed(a) <= timedelta(DAYS)


def ask(path, **q):
    """One question to the library. Errors never carry the address, because it holds the key."""
    try:
        for headers in ({"Origin": SITE, "Referer": SITE + "/"}, {"Referer": SITE}, {}):  # as a browser on that site does; a key without a website needs none
            r = requests.get(f"{API}/{path}", params=q | {"api_key": os.environ["DVIDS_KEY"].strip()}, headers=headers, timeout=20)
            if r.status_code != 403:
                break
    except requests.RequestException as x:
        raise RuntimeError(f"DVIDS could not be reached ({type(x).__name__})") from None
    if r.status_code != 200:
        try:
            why = "; ".join(map(str, r.json()["errors"])).replace(os.environ["DVIDS_KEY"].strip(), "(key)")[:200]
        except (ValueError, KeyError, TypeError):
            why = "no reason given, so probably a filter in front of the library and not the key"
        raise RuntimeError(f"DVIDS answered {r.status_code}: {why}")
    return r.json()["results"]


def find(region, event):
    """Newest suitable clip from the command that covers the region, or None."""
    cocom = COMMAND.get(region)
    if not os.environ.get("DVIDS_KEY", "").strip() or not cocom:
        return None
    try:
        for hit in ask("search", type="video", category="B-Roll", cocom=cocom, hd=1, sort="date", sortdir="desc", max_results=50, from_duration=10, to_duration=180,
                       from_date=f"{event - timedelta(DAYS)}T00:00:00Z", to_date=f"{event}T00:00:00Z"):
            if SKIP.search(hit["title"]) or not SHOW.search(hit["title"]):
                continue
            a = ask("asset", id=hit["id"])
            files = [f for f in a.get("files", ()) if f["height"] >= SIDE and f["size"] < 200e6]
            if files and usable(a, region, event):
                return a | {"file": min(files, key=lambda f: f["size"])["src"]}
    except (RuntimeError, KeyError, ValueError, TypeError) as x:
        print("no footage:", type(x).__name__, x if isinstance(x, RuntimeError) else "")
    return None


def fetch(url, path):
    if not re.match(r"https://[a-z0-9]+\.cloudfront\.net/video/", url):
        raise ValueError("not a DVIDS video address")
    with requests.get(url, stream=True, timeout=30) as r, open(path, "wb") as f:
        r.raise_for_status()
        for part in r.iter_content(1 << 20):
            f.write(part)


def run(path, *args):
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    return subprocess.run([exe, "-loglevel", "error", *args[:2], "-i", str(path), *args[2:], "-"], capture_output=True, check=True, timeout=120).stdout


def best(path, secs=SECS):
    """Start of the steadiest stretch: inside one shot, away from cuts, and never on the black or logo screens at the ends."""
    rate, w, h = 4, 64, 36
    g = np.frombuffer(run(path, "-ss", "0", "-an", "-vf", f"fps={rate},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "gray"), np.uint8).reshape(-1, h, w).astype(float)
    n = round(secs * rate)
    dark = (g < 24).mean((1, 2)) > .5
    jump = np.r_[0, np.abs(np.diff(g, axis=0)).mean((1, 2))]
    score = lambda i: jump[i + 1:i + n].max()
    ok = [i for i in range(len(g) - n + 1) if not dark[i:i + n].any()]
    if not ok:
        raise ValueError("no usable stretch")
    return min(ok, key=score) / rate


def frames(path, w, h, fps, secs=SECS):
    """The chosen stretch as JPEGs, cropped from the middle to w x h, without its sound."""
    raw = run(path, "-ss", f"{best(path, secs):.2f}", "-t", str(secs), "-an", "-vf", f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}",
              "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "2")
    out = [b"\xff\xd8\xff" + p for p in raw.split(b"\xff\xd8\xff")[1:]]
    if len(out) < fps * secs * .9:
        raise ValueError("clip too short")
    return out


def picture(jpeg):
    return Image.open(io.BytesIO(jpeg)).convert("RGB")


def title(a):
    return re.sub(r"\s*\(?\bb-?roll\b( package)?\)?\s*", " ", a["title"], flags=re.I).strip(" -:.")


def main():
    """Checks the key, shows what would be picked today and cuts one clip. Posts and saves nothing. Started by hand from Actions, footage-test."""
    if not os.environ.get("DVIDS_KEY", "").strip():
        raise SystemExit("FAILED: the DVIDS_KEY secret is missing or empty.")
    try:
        ask("search", type="video", max_results=1)
    except (RuntimeError, KeyError, ValueError) as x:
        shape = "looks like a key" if re.fullmatch(r"key-\w+", os.environ["DVIDS_KEY"].strip()) else "does NOT look like a key (key- and then only letters and numbers)"
        raise SystemExit(f"FAILED: {x}." + (f" Refused both as {SITE} and without a website. The saved value {shape}." if "403" in str(x) else ""))
    print("OK: DVIDS accepts the key.")
    got = None
    for region in COMMAND:
        a = find(region, date.today())
        print(f"{region}:", f"\"{title(a)}\", filmed {filmed(a)}, {a['url']}" if a else "no suitable clip now, so a reel would go out without one")
        got = got or a
    if not got:
        return print("The key works, but there was no clip to try cutting.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        path = os.path.join(t, "clip.mp4")
        fetch(got["file"], path)
        print(f"OK: downloaded and cut \"{title(got)}\" ({len(frames(path, 1080, 1240, 30))} frames).")


if __name__ == "__main__":
    main()
