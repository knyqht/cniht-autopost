"""Pictures of an event itself: the area from space before and after it, and photos and video of it that anyone may use. Rules: intel/ROBOT.md.

satellite  Sentinel-2 (Copernicus, 10 m a dot): the last clear picture from before the event, and the newest clear one after it, which can take days
official   video the US military released about it (DVIDS, public domain)
open       photos and video on Wikimedia Commons, only public domain, CC0 or CC BY

Nothing is taken from news sites, X, Telegram, TikTok or Instagram: what is posted there belongs to whoever filmed it.
Every file must say by itself that it was made on the day of the event or later, and name the place. The robot cannot see whether that is true, so a piece
with such a file always goes to the owner first, also when autopost is on, with a list of the files and their pages (`LIST`).
A picture that cannot be had only costs its own page, never the piece.
"""
import io
import re
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

from . import blocked, brain, collect, footage, leads, pieces as P
from .statement import data, slug, topic

COMMONS = "https://commons.wikimedia.org/w/api.php"
LIST = "pictures.txt"
KM = 12  # about one dot of the satellite for each dot of the page
LATE = 480  # seconds into the run after which no pictures are looked for: the job has 15 minutes for everything
PAUSE, MEDIA, KEEP = timedelta(hours=6), timedelta(days=7), timedelta(days=30)
when = datetime.fromisoformat
# a place counts only when links say that something happened there. "Tehran fires missiles" means a government, not a city
THERE = r"(?<![a-z])(?:in|on|near|outside|hits?|strikes?|rocks?|shakes?|bombs?|attacks?)-(?:(?:central|southern|northern|western|eastern|downtown|greater)-)?{}(?![a-z])"
HAPPENED = re.compile(r"\b(air ?strikes?|strikes?|struck|attack(s|ed)?|explosions?|exploded|blasts?|bomb(s|ed|ing|ings)?|shell(ed|ing)|missiles?|rockets?|drones?|intercept\w*|debris|rubble|destroyed|damaged?|smoke|fires?)\b", re.I)
# people hurt are never shown; the rest is not the event
LEAVE = re.compile(r"\b(casualt\w+|wounded|injur\w+|victims?|dead|death|killed|bod(y|ies)|corpses?|blood\w*|medical|medevac|funerals?|burial|memorial|vigil|remains|fallen|detain\w+|hostages?|child(ren)?|"
                   r"protest\w*|demonstrat\w*|rall(y|ies)|speech|press|briefing|conference|interview\w*|meeting|ceremony|exercises?|training|drills?|rehears\w*|museum|parade|anniversary|archive|"
                   r"map|logo|flag|diagram|chart|poster|screenshot|illustration|render(ed|ing)?|painting|cartoon|ai|ai-generated|generated|midjourney|dall-e|stable diffusion|synthetic|fake|hoax|simulat\w+)\b", re.I)
FREE = re.compile(r"^(public domain|pd\b|cc0|cc[- ]by[- ]\d)", re.I)  # not CC BY-SA: it would put its terms on the whole reel


def day(d):
    return f"{d.day} {d:%B %Y}"


def days(a, b):
    n = (b - a).days
    return f"{n} day{'s' * (n != 1)}"


def attempt(what, fn, *a):
    """One kind of picture. Whatever goes wrong there, the piece goes on without it."""
    try:
        return fn(*a)
    except Exception as e:
        print("no pictures from", what + ":", type(e).__name__, e if isinstance(e, RuntimeError) else "")


def late():
    return time.monotonic() - brain.BEGAN > LATE


# ---- where

def place(country, recs, since, now):
    """The town the reports of force agree on, {"name", "lat", "lon"}, or None. It needs two links that say it happened there, not ones that only name it."""
    if blocked.state(country):
        return None
    for r in reversed(recs):
        if not since - timedelta(hours=12) <= when(r["at"]) <= now:
            continue
        for c, d in ((data(r, "force") or {}).get("countries") or {}).items():
            if country != (topic(c) or slug(c)) or not d.get("place"):
                continue
            name, la, lo = d["place"]
            if blocked.spot(name, la, lo):
                continue
            name = name.split(",")[0].strip()
            there = re.compile(THERE.format(re.escape(name.lower().replace(" ", "-"))))
            # the same text on several sites counts once
            said = {u[max(0, m.start() - 20):m.end() + 12] for u in (urlparse(x).path.lower() for x in d.get("links", ())) if (m := there.search(u))}
            if len(said) >= 2 and name.lower() != c.lower():
                return {"name": name, "lat": la, "lon": lo}


# ---- from space

def passed(spot, first, last):
    from . import satellite as S
    return S.newest_clear(S.box(spot["lat"], spot["lon"], KM, 1920 / 1080), str(first), str(last), cloud=.1, tries=8)


def above(S, handle, spot, a, event, exact=False):
    """One dated satellite picture of the area as a page."""
    from . import satellite
    big = satellite.picture(a, satellite.box(spot["lat"], spot["lon"], KM, 1920 / 1080), round(S.W * 1.15), round(S.H * 1.15))
    if satellite.hole(big) > .01:
        raise ValueError("part of the picture is missing")
    at = when(a["at"]).date()
    gap = f"{days(at, event)} before" if at < event else f"{days(event, at)} after"
    what = "Area around the listed point" if exact else "Area named in the reports"
    return P.space(S, f"Copernicus Sentinel data {at.year}", handle, big, f"{'BEFORE' if at < event else 'AFTER'}, {day(at).upper()}", spot["name"], f"{what}, {gap} the event.")


def credit(*passes):
    return [f"Contains modified Copernicus Sentinel data {y}" for y in sorted({a["at"][:4] for a in passes})]


# ---- made on the ground

def framed(im, w=1080, h=1240):
    """The whole photo on the page's background: cut nowhere, so nothing is left out unseen."""
    from . import design as D
    im, out = im.convert("RGB"), D.canvas(w, h)
    k = min(w / im.width, (h - 60) / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    out.paste(im, ((w - im.width) // 2, max(0, (h - 200 - im.height) // 2)))
    b = io.BytesIO()
    out.save(b, "JPEG", quality=94, subsampling=0)
    return b.getvalue()


def official(region, country, event, now, used):
    """The newest video the US military released about the event, or None."""
    import os
    cocom = footage.COMMAND.get(region)
    if not cocom or not os.environ.get("DVIDS_KEY", "").strip():
        return None
    for hit in footage.ask("search", type="video", cocom=cocom, hd=1, sort="date", sortdir="desc", max_results=50, from_duration=8, to_duration=300,
                           from_date=f"{event}T00:00:00Z", to_date=f"{now:%Y-%m-%d}T23:59:59Z"):
        if f"dvids-{hit['id']}" in used or LEAVE.search(hit["title"]) or not HAPPENED.search(hit["title"]):
            continue
        a = footage.ask("asset", id=hit["id"])
        words = " ".join(str(a.get(k) or "") for k in ("title", "description", "location"))
        files = [f for f in a.get("files", ()) if f["height"] >= 720 and f["size"] < 200e6]
        if not files or LEAVE.search(words) or not leads.names(country).search(words) or not event <= footage.filmed(a) <= now.date():
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            footage.fetch(min(files, key=lambda f: f["size"])["src"], Path(t) / "v")
            shots = footage.frames(Path(t) / "v", 1080, 1240, P.FPS)
        made = footage.filmed(a)
        return {"id": f"dvids-{hit['id']}", "shots": shots, "chip": "RELEASED BY THE US MILITARY", "note": f"Filmed {day(made)}. Its own account of the event.", "src": "US Defense Department, DVIDS",
                "credit": f"Video: {collect.clip(str(a.get('credit') or 'US Defense Department'), 60)}, DVIDS. {footage.DISCLAIMER}", "page": a["url"], "licence": "public domain"}


def free(x, name, event, now, used):
    """What one file on Wikimedia Commons says about itself, or None when a rule speaks against it."""
    i = (x.get("imageinfo") or [{}])[0]
    m = {k: collect.plain(str(v.get("value", ""))) for k, v in (i.get("extmetadata") or {}).items()}
    words = " ".join((x["title"].removeprefix("File:").replace("_", " "), m.get("ImageDescription", ""), m.get("Categories", "").replace("|", ", ")))
    made = re.search(r"\b20\d\d-\d\d-\d\d\b", str((i.get("extmetadata") or {}).get("DateTimeOriginal", {}).get("value", "")))
    by = m.get("Artist", "")[:40].strip()
    kind = "video" if i.get("mime", "").startswith("video/") else "photo" if i.get("mime") in ("image/jpeg", "image/png") else ""
    try:
        made = date.fromisoformat(made[0]) if made else None
    except ValueError:
        made = None
    if (not kind or x["title"] in used or not made or not event <= made <= now.date() or not by or "?" in by or not FREE.match(m.get("LicenseShortName", ""))
            or min(i.get("width", 0), i.get("height", 0)) < 720 or i.get("size", 9e9) > 90e6
            or not re.search(rf"\b{re.escape(name)}\b", words, re.I) or not HAPPENED.search(words) or LEAVE.search(words)):
        return None
    return {"id": x["title"], "kind": kind, "made": made, "by": by, "licence": m["LicenseShortName"], "page": i["descriptionurl"], "file": i["url"] if kind == "video" else i.get("thumburl") or i["url"]}


def opened(name, event, now, used, most):
    """Photos and video of the event on Wikimedia Commons, the newest uploads first. One question, never repeated when it is refused."""
    got = collect.get(COMMONS, action="query", format="json", formatversion=2, generator="search", gsrnamespace=6, gsrlimit=50, gsrsort="create_timestamp_desc", gsrsearch=f'"{name}"',
                      prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1920).json()
    if "error" in got:
        raise RuntimeError("Wikimedia Commons: " + str(got["error"].get("code")))
    rows, out = sorted((got.get("query") or {}).get("pages", ()), key=lambda x: x.get("index", 0)), []
    for f in filter(None, (free(x, name, event, now, used) for x in rows)):
        if len(out) >= most:
            break
        if urlparse(f["file"]).hostname != "upload.wikimedia.org":
            continue
        try:
            raw = collect.get(f["file"]).content
            if f["kind"] == "video":
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                    (Path(t) / "v").write_bytes(raw)
                    shots = footage.frames(Path(t) / "v", 1080, 1240, P.FPS)
            else:
                shots = [framed(Image.open(io.BytesIO(raw)))]
        except Exception as e:
            print("one file left out:", type(e).__name__)
            continue
        out.append({"id": f["id"], "shots": shots, "chip": f"OPEN {f['kind'].upper()}", "note": f"Dated {day(f['made'])} by the person who uploaded it. Not checked by us.", "src": f"{f['by']}, {f['licence']}",
                    "credit": f"{f['kind'].capitalize()}: {f['by']}, {f['licence']}, resized, {f['page']}", "page": f["page"], "licence": f["licence"]})
    return out


def media(S, handle, sc, now, used, most):
    """Up to `most` pages with photos or video of the event: [(page, the file behind it)]."""
    event, got = date.fromisoformat(sc["day"]), []
    region = leads.STATES.get(sc["country"], ("", ""))[1]
    if sc["country"] and (v := attempt("DVIDS", official, region, sc["country"], event, now, used)):
        got.append(v)
    if sc.get("place") and not sc.get("exact") and len(got) < most:  # without a town, a photo of a protest abroad would pass for one of the event
        got += attempt("Wikimedia Commons", opened, sc["place"]["name"], event, now, used, most - len(got)) or []
    name = sc["place"]["name"] if sc.get("place") else sc["country"].replace("-", " ").title()
    return [(P.clip(S, x["src"], handle, x["shots"], x["chip"], name, x["note"]), x) for x in got]


def listed(folder, files):
    """The list for the owner. Its presence also keeps the piece from being posted without a look."""
    if files:
        (folder / LIST).write_text("Look at these before you post. The robot only read what each file says about itself.\n\n"
                                   + "\n\n".join(f"{x['id']}\n{x['licence']}\n{x['page']}" for x in files) + "\n", "utf8")


# ---- for the alert, and for later

def used(state):
    return {i for s in state.get("scenes", {}).values() for i in s.get("used", ())}


def start(state, key, country, since, recs, now, spot=None):
    """Remember the event, so that pictures which come later find their way to a piece. An event that goes on keeps its first day."""
    all_ = state.setdefault("scenes", {})
    for k in [k for k, s in all_.items() if now - when(s["since"]) > KEEP]:
        del all_[k]
    if key not in all_ or now - when(all_[key]["since"]) > MEDIA:
        all_[key] = {"country": country, "since": since.isoformat(timespec="minutes"), "day": f"{since:%Y-%m-%d}", "place": spot, "exact": bool(spot), "done": [], "used": []}
    sc = all_[key]
    sc["place"] = sc["place"] or place(country, recs, since, now)
    sc["looked"] = now.isoformat(timespec="minutes")
    return sc


def now_(S, handle, folder, state, key, country, since, recs, now, spot=None, most=2):
    """For the piece that is made at once: (pages, credits). Photos and video first, then the last clear picture from before."""
    if blocked.state(country):
        return [], []
    sc = start(state, key, country, since, recs, now, spot)
    if late():
        return [], []
    got = media(S, handle, sc, now, used(state), most)
    pages, files = [p for p, _ in got], [x for _, x in got]
    credits = [x["credit"] for x in files]
    if sc["place"] and len(pages) < most and (a := attempt("the satellite", before, sc)):
        if page := attempt("the satellite", above, S, handle, sc["place"], a, date.fromisoformat(sc["day"]), sc["exact"]):
            pages.append(page)
            credits += credit(a)
    if files:
        sc["used"] += [x["id"] for x in files]
        sc["done"].append("media")
        listed(folder, files)
    return pages, credits


def before(sc):
    """The last clear picture from before the event. It never changes, so it is looked for once."""
    if "before" not in sc:
        event = date.fromisoformat(sc["day"])
        if a := passed(sc["place"], event - timedelta(days=45), event - timedelta(days=1)):
            sc["before"] = a
    return sc.get("before")


def later(folder, now, state, handle, recs):
    """One event whose pictures came in after its piece: a before-and-after from space, or the first photos and video. Returns the name, or None."""
    from . import unit
    due = [(k, s) for k, s in state.get("scenes", {}).items() if now - when(s["looked"]) >= PAUSE and now - when(s["since"]) < KEEP and not {"media", "after"} <= set(s["done"])
           and not blocked.state(s["country"]) and not (s["place"] and blocked.spot(*(s["place"][k] for k in ("name", "lat", "lon"))))]
    if not due or late():
        return None
    key, sc = min(due, key=lambda x: x[1]["looked"])
    sc["looked"] = now.isoformat(timespec="minutes")
    event, S = date.fromisoformat(sc["day"]), P.Size(True)
    if not sc["place"] and now - when(sc["since"]) < timedelta(days=3):
        sc["place"] = place(sc["country"], recs, when(sc["since"]), now)
    pages, files, credits, space = [], [], [], False
    if sc["place"] and "after" not in sc["done"] and now.date() > event:
        a = attempt("the satellite", passed, sc["place"], event + timedelta(days=1), now.date())
        b = a and attempt("the satellite", before, sc)
        if a and b:
            two = [attempt("the satellite", above, S, handle, sc["place"], x, event, sc["exact"]) for x in (b, a)]
            if all(two):
                pages, credits, space = two, credit(b, a), (b, a)
    if "media" not in sc["done"] and now - when(sc["since"]) < MEDIA:
        for p, x in media(S, handle, sc, now, used(state), 3):
            pages.append(p)
            files.append(x)
            credits.append(x["credit"])
    if not pages:
        return None
    name = sc["place"]["name"] if sc["place"] else sc["country"].replace("-", " ").title()
    what = "explosion" if sc["exact"] else "attacks"
    head = f"{name} from space, before and after the reported {what}." if space else f"First open pictures of the reported {what}: {name}."
    body = f"First reports: {day(event)}."
    if space:
        b, a = space
        body += (f"\n\nThe satellite pictures are from {day(when(b['at']))} and {day(when(a['at']))}, the last clear one from before the event and a clear one from after it. "
                 f"They show the area {'around the listed point' if sc['exact'] else 'that reports name, because the exact spots are not known to us'}. Each dot is 10 metres wide: large burns and craters can show, damage to single buildings mostly cannot.")
    if files:
        body += "\n\nThe photos and videos carry a date and a place given by whoever released them. We have not checked either on our own."
    unit.write(folder, pages, S, head, body, [*credits, "GDELT Project, https://www.gdeltproject.org"] if not sc["exact"] else [*credits, "US Geological Survey"], sc["country"] or "satellite")
    listed(folder, files)
    sc["done"] += ["after"] * bool(space) + ["media"] * bool(files)
    sc["used"] += [x["id"] for x in files]
    return f"scene-{slug(key)}-{'space' if space else 'ground'}-{now:%Y-%m-%d}"


def main():
    """What could be had today for the newest place in the readings. Makes, posts and saves nothing. Started by hand from Actions, footage-test."""
    from . import analyse
    recs = analyse.load()
    now = when(recs[-1]["at"])
    for r in reversed(recs[-72:]):
        at = when(r["at"])
        for c in (data(r, "force") or {}).get("countries") or {}:
            if spot := place(k := topic(c) or slug(c), [r], at, at):
                break
        else:
            continue
        break
    else:
        return print("no place in the last readings that reports agree on")
    print(f"{spot['name']} ({k}), reports of {at:%d %B %Y %H:%M} UTC")
    sc = {"country": k, "day": f"{at:%Y-%m-%d}", "place": spot, "exact": False}
    b = attempt("the satellite", before, sc)
    print("before:", b and (b["at"], "cloud", b["cloud"]))
    if now.date() > at.date():
        a = attempt("the satellite", passed, spot, at.date() + timedelta(days=1), now.date())
        print("after:", a and (a["at"], "cloud", a["cloud"]))
    if b and attempt("the satellite", above, P.Size(True), "", spot, b, at.date()):
        print("OK: the satellite page can be drawn")
    for x in [*filter(None, [attempt("DVIDS", official, leads.STATES.get(k, ("", ""))[1], k, at.date(), now, set())]), *(attempt("Wikimedia Commons", opened, spot["name"], at.date(), now, set(), 3) or [])]:
        print("found:", x["id"], "|", x["licence"], "|", x["page"])
    print("done")


if __name__ == "__main__":
    main()
