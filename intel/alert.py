"""Instant pieces: when a reading stands out, make one at once instead of waiting for the evening piece. Rules: intel/ROBOT.md.

`find` looks for an event. `gather` then collects whatever helps to show it (statement, screenshot, satellite picture, charts), so a piece has as many
pages as its story needs. `build` makes a reel when the event is best seen moving, otherwise a carousel.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

from . import analyse, collect, design as D, pieces as P
from .collect import SOURCES

FRESH, A_DAY, STRONG = timedelta(hours=12), 3, 4.0
ET = ZoneInfo("America/New_York")
PLACES = json.loads((collect.ROOT / "data" / "gazetteer.json").read_text("utf8"))
# what a statement is about, and the watched region it belongs to
TOPICS = {"cuba": ("cuban?s?", "Caribbean and Florida"), "venezuela": ("venezuelan?s?", "Northern South America"), "iran": ("iran(ian)?s?", "Middle East"),
          "yemen": ("yemen|houthis?", "Middle East"), "gaza": ("gaza|hamas", "Middle East"), "israel": ("israelis?|israel", "Middle East"),
          "syria": ("syrian?s?", "Middle East"), "iraq": ("iraqi?s?", "Middle East"), "lebanon": ("lebanon|hezbollah", "Middle East"),
          "ukraine": ("ukrain(e|ian)s?", "Eastern Europe"), "russia": ("russian?s?", "Eastern Europe"), "taiwan": ("taiwan(ese)?", "Taiwan and East Asia"),
          "north-korea": ("north korean?s?|dprk", "Taiwan and East Asia"), "china": ("china|chinese", "Taiwan and East Asia"),
          "sudan": ("sudan(ese)?", "East Africa and Red Sea"), "ethiopia": ("ethiopian?s?", "East Africa and Red Sea"), "somalia": ("somali(a|as|s)?", "East Africa and Red Sea"),
          "saudi-arabia": ("saudis?|saudi arabian?", "Middle East"), "pakistan": ("pakistani?s?", "South Asia"), "india": ("indian?s?", "South Asia"),
          "bangladesh": ("bangladeshi?s?", "South Asia"), "afghanistan": ("afghan(istan)?s?|taliban", "South Asia"), "finland": ("finland|finnish", "Northern Europe"),
          "poland": ("poland|polish", "Eastern Europe"), "colombia": ("colombian?s?", "Northern South America"), "haiti": ("haitian?s?", "Caribbean and Florida"),
          "south-korea": ("south korean?s?", "Taiwan and East Asia"), "japan": ("japan(ese)?", "Taiwan and East Asia"), "philippines": ("philippines?|filipino", "Taiwan and East Asia")}
FORCE_PAST = json.loads((collect.ROOT / "data" / "studies" / "force_history.json").read_text("utf8"))
COUNTRIES = sorted(FORCE_PAST["countries"], key=len, reverse=True)  # longest first, so South Sudan is not read as Sudan


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48].strip("-")


def data(rec, src):
    s = rec["signals"].get(src, {})
    return s["data"] if s.get("status") == "ok" else None


def fresh_items(recs, now, src, read, key=lambda v: v):
    """Items in the newest reading that were in no reading older than FRESH. With no older reading, nothing can be called new."""
    look = lambda r: read(d) if (d := data(r, src)) else None  # None also when `read` finds the list incomplete
    cur, old = look(recs[-1]), [x for r in recs[:-1] if now - datetime.fromisoformat(r["at"]) > FRESH and (x := look(r)) is not None]
    return [x for x in cur if all(key(x) not in map(key, o) for o in old)] if cur and old else []


def topic(*texts):
    for t in texts:  # the headline decides before the text does
        for k, (words, _) in TOPICS.items():
            if re.search(rf"\b({words})\b", t.replace("South Sudan", ""), re.I):
                return k
        for c in COUNTRIES:
            if c != "United States" and re.search(rf"\b{re.escape(c)}\b", t):
                return slug(c)


def place(*texts):
    """A watched place that the statement names as a location, not as a word for its government."""
    for t in texts:
        for n, at in PLACES.items():
            if re.search(rf"\b(?i:(in|at|near|off|over|outside|around|from) (the )?((port|city|harbou?r) of )?){n}\b|\b{n} (State|Province|Governorate|Oblast)\b", t):
                return n, *at


def named(by):
    return by if by.startswith("The ") else f"the {by}"


def official(recs, now):
    items = (data(recs[-1], "official") or {}).get("action", [])
    when = lambda a: datetime.fromisoformat(a["at"])
    for a in items:
        if now - when(a) >= FRESH:
            continue
        t = topic(a["title"], a["text"])
        more = [b for b in items if b is not a and t and topic(b["title"], b["text"]) == t]
        by = a["by"]
        yield {"key": "official-" + (t or slug(a["title"])), "again": bool(t), "chip": by.upper().removeprefix("THE ") + " SAYS", "head": a["title"], "photo": by.startswith("US D"), "topic": t, "at": when(a),
               "label": "WHAT WAS PUBLISHED", "text": a["text"], "note": f"Published by {named(by)}", "statements": [a, *more[:2]],
               "region": TOPICS[t][1] if t in TOPICS else None, "place": place(*(x[k] for x in (a, *more) for k in ("title", "text"))),
               "limits": ("This is the publisher's own account. We have not checked it independently.", "First reports often change. Read the full statement before you share."),
               "src": f"{by}, {a['url']}"}


def force_series(recs, country):
    """(time, number of news sites reporting force there), hour by hour. A country missing from a good reading had fewer than two sites."""
    old = FORCE_PAST["countries"].get(country, {})
    s = {datetime.fromisoformat(t): old.get(str(i), 0) for i, t in enumerate(FORCE_PAST["hours"])}
    for r in recs:
        if d := data(r, "force"):
            s[datetime.fromisoformat(d["until"])] = d["countries"].get(country, {}).get("n", 0)
    return sorted(s.items())


def fighting(recs, now):
    """News about military force in any country jumps far above what is usual for that country, in two readings in a row."""
    cur = data(recs[-1], "force")
    if not cur or now - (at := datetime.fromisoformat(cur["until"])) > timedelta(hours=3):
        return
    for c, d in sorted(cur["countries"].items(), key=lambda x: -x[1]["n"]):
        if d["n"] < 8 or c == "United States":  # it is named in most stories as the one acting, not as the place
            continue
        s = [(t, v) for t, v in force_series(recs, c) if t <= at and at - t <= timedelta(days=14)]
        past = [v for t, v in s if at - t > timedelta(hours=3)]
        if len(past) < 150:
            continue
        m = median(past)
        spread = max(1.4826 * median(abs(v - m) for v in past), 1.5)
        recent = [v for t, v in s if timedelta(hours=3) < at - t <= timedelta(hours=48)]
        before = [v for t, v in s if t < at][-1]
        if d["n"] < (4 if m < 3 else 3) * (m + 1) or (d["n"] - m) / spread < STRONG or before < 2 * (m + 1) or d["n"] <= 1.25 * max(recent, default=0):
            continue  # the last test keeps a story that goes on for days from coming back every day
        t, where = topic(c) or slug(c), ("the " if re.match("United|Neth|Phil|Gaza S|West B|Dem|Dom|Central", c) else "") + c
        said = [a for a in (data(recs[-1], "official") or {}).get("action", []) if topic(a["title"], a["text"]) == t]
        yield {"key": f"force-{t}", "topic": t, "again": True, "reel": True, "chip": "WORLD NEWS SIGNAL", "head": f"Reports of armed force in {where}: far above normal.", "at": at,
               "label": "THE READING", "bars": (("Last hour", d["n"]), ("Normal hour" if m >= 2 else "Normal hour (0 or 1)", m)), "series": s, "normal": m, "words": d.get("words"), "statements": said[:2],
               "text": f"{d['n']} news sites reported armed force in {where} within one hour. The usual number is {P.num(m) if m >= 2 else '0 or 1'}.", "note": "Counted from world news, two readings in a row",
               "place": d.get("place"), "region": TOPICS[t][1] if t in TOPICS else None, "links": d.get("links", []),
               "limits": ("A computer reads the news and sorts it by place. It makes mistakes, and it counts reports, not events.", "Many reports can come from one story. Read the reports before you share."),
               "src": "GDELT Project, https://www.gdeltproject.org"}


def explosion(recs, now):
    for i, x in fresh_items(recs, now, "quakes", lambda d: [(x["id"], x) for x in d["explosions"] if isinstance(x, dict)], key=lambda v: v[0]):
        yield {"key": "explosion-" + slug(i), "chip": "SEISMIC EVENT", "head": f"Explosion on the seismic list: {x['place']}", "label": "THE READING", "reel": True,
               "text": f"The US Geological Survey lists this event as \"{x['type']}\", not an earthquake. Magnitude {x['mag']}. Place: {x['place']}.",
               "at": datetime.fromisoformat(x["at"]), "place": (x["place"], x["lat"], x["lon"]), "note": "Automatic listings are sometimes corrected later",
               "src": "US Geological Survey",
               "limits": ("Large mining blasts can also be listed as explosions.", "The list does not say who or what caused it.")}


def pizza(recs, now):
    d = data(recs[-1], "pizza")
    busy = {n: v for n, v in d["venues"].items() if v} if d else {}  # 0 means no data at this source
    if len(busy) < 3 or (d.get("level") or 5) > 3 or not d["reading_time"]:
        return
    at = datetime.strptime(f"{now.astimezone(ET).year} {d['reading_time'][:-3]}", "%Y %a %b %d %H:%M").replace(tzinfo=ET)
    if not timedelta(0) <= now - at < timedelta(minutes=100):
        return
    yield {"key": "pizza", "again": True, "reel": True, "chip": "PENTAGON PIZZA INDEX", "head": "Places near the Pentagon are busier than usual.", "photo": True, "at": at,
           "label": "HOW FULL THEY ARE", "rows": sorted(busy.items(), key=lambda x: -x[1]), "note": f"{len(busy)} of {d['of']} tracked places have a reading",
           "text": f"The tracker's level is {d['level']} on a scale from 5 (normal) to 1 (highest), against the same half hour on past days.",
           "limits": ("Between January and July 2026 this index jumped 37 times. 68% of those jumps were around lunch.",
                      "Crowd figures are estimates. Busy restaurants do not show what is happening inside the Pentagon."),
           "src": "Pentagon Pizza Alert (Google crowd data)"}


def airspace(recs, now):
    for i, text in fresh_items(recs, now, "airspace", lambda d: [(x["id"], x["text"]) for x in d["washington"]]):
        yield {"key": "airspace-" + slug(i), "chip": "AIRSPACE NOTICE", "head": "New security flight restriction listed for Washington DC.", "photo": True, "region": "Washington DC",
               "label": "THE NOTICE", "text": text, "note": f"Notice {i}, US Federal Aviation Administration", "src": "US Federal Aviation Administration, tfr.faa.gov",
               "limits": ("Many of these notices are routine: visits, ceremonies, sports events or renewals.", "The notice does not give the reason beyond its own words.")}


def signal(recs, now):
    """A counted signal far above normal, in two different readings in a row."""
    for r in analyse.judge(recs, now):
        if r["state"] != "up" or r["z"] < STRONG or r["key"] in ("pizza", "advisories") or now - (at := datetime.fromisoformat(r["at"])) > timedelta(hours=2):
            continue
        before = next(b for b in analyse.judge([x for x in recs if datetime.fromisoformat(x["at"]) < at], now) if b["key"] == r["key"])
        if before["state"] == "up":
            yield {"key": slug(r["key"]), "again": True, "reel": True, "signal": r["key"], "normal": r["normal"], "chip": "SIGNAL ALERT", "head": f"{r['label']}: far above normal.", "at": at, "label": "THE READING",
                   "bars": (("Now", r["value"]), ("Normal at this hour", r["normal"])), "unit": r["unit"], "note": "Two readings in a row",
                   "text": f"{P.num(r['value'])} {r['unit']} now. The usual figure at this hour is {P.num(r['normal'])}, from the last {r['days']} days on record.",
                   "limits": ("A high count does not say why. Exercises, weather and better coverage can all raise it.", "One signal alone proves nothing about what comes next."),
                   "src": SOURCES[analyse.SIGNALS[r["key"]][3]][1]}


def advisory(recs, now):
    new = fresh_items(recs, now, "advisories", lambda d: d["level4"] if d["countries"] > 150 else None)
    if 0 < len(new) <= 3:  # more at once means the list itself changed shape
        names = " and ".join(new) if len(new) < 3 else f"{new[0]}, {new[1]} and {new[2]}"
        yield {"key": "advisory-" + slug(names), "chip": "TRAVEL WARNING", "head": f"US now says: do not travel to {names}.", "label": "WHAT CHANGED",
               "text": f"{names} moved to level 4 of 4, the highest US travel warning.", "note": f"{len(data(recs[-1], 'advisories')['level4'])} places are now on level 4", "listed": data(recs[-1], "advisories")["level4"], "new": new,
               "limits": ("This is advice for US citizens. It can follow crime, unrest, health risks or conflict.", "Check your own government's advice too."),
               "src": "US State Department, travel.state.gov"}


FINDERS = (explosion, official, fighting, pizza, airspace, signal, advisory)  # most important first


def find(recs, state, now):
    """The first event worth a piece that was not used already, as (name, event), or None."""
    if not recs:
        return None
    past = {n: datetime.fromisoformat(p["at"]) for n, p in state["posted"].items() if n.startswith("alert-")}
    if sum(now - t < timedelta(hours=24) for t in past.values()) >= A_DAY:
        return None
    for f in FINDERS:
        try:
            for e in f(recs, now):
                name = f"alert-{e['key']}" + (f"-{now:%Y-%m-%d}" if e.get("again") else "")
                same = rf"alert-({re.escape(e['key'])}" + (rf"|(official|force)-{e['topic']}" if e.get("topic") else "") + r")-\d{4}-"  # one alert per country a day
                recent = e.get("again") and any(re.match(same, n) and now - t < timedelta(hours=24) for n, t in past.items())
                if name not in past and not recent and state["tries"].get(name, 0) < 3:
                    return name, e
        except Exception as x:  # one broken reading must not hide the others
            print("alert check broke:", f.__name__, type(x).__name__, x)
    return None


def day(t):
    return f"{t.day} {t:%B %Y}"


def aircraft(recs, now, region, days=7):
    """Recent counts of military aircraft in a region, or None while there is too little to draw."""
    s = [(datetime.fromisoformat(r["at"]), d["regions"][region]["all"]) for r in recs if (d := data(r, "aircraft")) and region in d["regions"]]
    s = [(t, v) for t, v in s if now - t < timedelta(days=days)]
    return s if len(s) >= 24 and s[-1][0] - s[0][0] > timedelta(hours=24) and max(v for _, v in s) >= 3 else None


def gather(e, recs, now, S, handle):
    """Every page that has real material behind it. A source that fails only costs its own page. Returns (pages, credits)."""
    from .post_daily import PHOTO
    src, at = re.split(r", (?=https?:|\w+\.gov)", e["src"])[0], e.get("at", now)
    et = at.astimezone(ET)
    stamp = f"{day(et)}, {et:%I:%M %p} ET".replace(", 0", ", ")
    pages, credits = [P.cover(S, src, handle, e["chip"], e["head"], stamp, PHOTO if e.get("photo") else None, "Photo: USGS" if e.get("photo") else "")], []

    def add(what, make):
        try:
            if page := make():
                pages.append(page)
                return True
        except Exception as x:
            print("page left out:", what, type(x).__name__, x)

    def seen_from_space():
        from . import satellite as X
        name, la, lo = e["place"]
        w, h = round(S.W * 1.15), round(S.H * 1.15)
        b = X.box(la, lo, 6, h / w)
        a = X.newest_clear(b, f"{now - timedelta(30):%Y-%m-%d}", f"{now:%Y-%m-%d}")
        if not a:
            return print("no clear satellite picture of", name)
        im, t = X.picture(a, b, w, h), datetime.fromisoformat(a["at"]).replace(tzinfo=timezone.utc)
        if X.hole(im) > .01:
            return print("satellite picture incomplete:", name)
        when = "before" if t < at else "after"
        credits.append(f"Contains modified Copernicus Sentinel data {t.year}. The satellite picture is from {day(t)}, {when} this was published.")
        return P.space(S, f"Copernicus Sentinel data {t.year}", handle, im, day(t).upper(), name if len(name) < 60 else name[:57] + "...",
                       f"Seen from space {when} the event was published. It shows the place, not the event.")

    def footage():
        import tempfile
        from . import footage as F
        clip = F.find(e["region"], at.date())
        if not clip:
            return
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            path = collect.Path(t) / "clip.mp4"
            F.fetch(clip["file"], path)
            shots = F.frames(path, S.W, 1240, P.FPS)
        on = F.filmed(clip)
        ago = (at.date() - on).days
        credits.append(f"Video: \"{F.title(clip)}\", filmed {day(on)}, released by the US military. It is file footage and does not show the event. {clip['url']}\n{F.DISCLAIMER}")
        return P.clip(S, "Video: US military, DVIDS", handle, shots, f"FILE FOOTAGE, {day(on).upper()}", F.title(clip),
                      f"Released by the US military. Filmed {ago} day{'s' * (ago != 1)} earlier. It does not show the event itself.")

    def shots(a):
        """Screenshots of the page: its headline, then its first paragraphs. True if there is at least one."""
        got = P.screenshot(a["url"], " ".join(re.split(r"[^\w :]", a["title"])[0].split()[:5])) or []
        for im, label in zip(got, ("THE STATEMENT ITSELF", "IN ITS OWN WORDS")):
            pages.append(P.paper(S, "whitehouse.gov", handle, label, im, f"Screenshot of whitehouse.gov, {day(now)}"))
        return bool(got)

    def flights():
        if s := aircraft(recs, now, e["region"]):
            credits.append("Aircraft counts: adsb.lol (ODbL).")
            return P.chart(S, "Data: adsb.lol (ODbL)", handle, "WHAT OUR COUNTS SHOW", f"Military aircraft in view: {e['region']}", s, median(v for _, v in s), "now",
                           "Only aircraft that broadcast. This does not show a link to the event.", ET)

    def history():
        s = e.get("series") or [(t, v) for t, v in analyse.series(recs, e["signal"]) if now - t < timedelta(days=14)]
        return len(s) >= 12 and P.chart(S, src, handle, "THE LAST 14 DAYS", e["head"].split(": far")[0], s, e["normal"], "now",
                                        "Zero means none or only one site." if e.get("series") else "Gaps are times without a reading.", ET)

    def coverage():
        """For a statement: how much world news reported force in that country, hour by hour."""
        c = {**{slug(c): c for c in COUNTRIES}, "gaza": "Gaza Strip"}.get(e.get("topic"))
        s = [(t, v) for t, v in force_series(recs, c) if timedelta(0) <= now - t <= timedelta(days=14)] if c else []
        if len(s) >= 150 and max(v for _, v in s) >= 4:
            credits.append("News count: GDELT Project, https://www.gdeltproject.org")
            return P.chart(S, "Data: GDELT Project", handle, "HOW MUCH THE NEWS REPORTS", f"News sites reporting armed force in {c}, per hour", s, median(v for _, v in s), "now",
                           "Counted by computer from world news. It counts reports, not events. Zero means none or only one site.", ET)

    def others():
        r = [x for x in analyse.judge(recs, now) if x["key"] != e["signal"] and x["state"] in ("up", "down", "normal")]
        up = [x["label"] for x in r if x["state"] == "up"]
        return len(r) >= 3 and P.text(S, "Sources in caption", handle, "THE OTHER SIGNALS", ("Also above normal: " + ", ".join(up) + ".") if up else
                                      f"None of the other {len(r)} signals we could check is above normal.", "Each one is compared with its own past days")

    if S.reel and e.get("statements") and e.get("region"):
        add("footage", footage)
    if e.get("rows"):
        add("places", lambda: P.bars(S, src, handle, e["label"], "How full each place is, in percent", e["rows"][:7], "%", 100, e["note"]))
        add("level", lambda: P.text(S, src, handle, "THE LEVEL", e["text"]))
        study = json.loads((collect.ROOT / "data" / "studies" / "pizza_index.json").read_text("utf8"))
        count = [0] * 24
        for x in study["episodes"]:
            count[x["hour"]] += 1
        add("past", lambda: P.hours(S, src, handle, "WHEN IT JUMPED BEFORE", f"{sum(count)} jumps in seven months, by hour", count, (11, 12, 13),
                                    "Washington time, January to July 2026"))
    elif e.get("bars"):
        add("reading", lambda: P.bars(S, src, handle, e["label"], e["text"], e["bars"], note=e["note"]))
        if e.get("words"):
            add("words", lambda: P.bars(S, src, handle, "WHAT THE REPORTS ARE ABOUT", "Words the news links share, and in how many links", e["words"], note="Taken from the links of the reports we counted"))
        add("history", history)
        if e.get("signal"):
            add("others", others)
    if e.get("statements") or not (e.get("rows") or e.get("bars")):
        shown = False
        for a in e.get("statements", ()):
            if a["url"] not in e["src"]:
                credits.append(f"Also: {a['by']}, {a['url']}")
            try:
                if a["url"].startswith("https://www.whitehouse.gov/") and not shown and (shown := shots(a)):
                    continue  # the screenshots carry the same words
            except Exception as x:
                print("page left out: screenshot", type(x).__name__, x)
            add("text", lambda: P.text(S, a["by"], handle, "WHAT WAS PUBLISHED", a["text"],
                                       f"Published by {named(a['by'])}, {day(datetime.fromisoformat(a['at']).astimezone(ET))}"))
        if not e.get("statements"):
            add("text", lambda: P.text(S, src, handle, e["label"], e["text"], e["note"]))
        if e.get("listed"):
            add("list", lambda: P.points(S, src, handle, "THE FULL LIST", f"{len(e['listed'])} places on level 4", (", ".join(e["listed"]) + ".",)))
    if e.get("place"):
        add("satellite", seen_from_space)
    if e.get("topic") and not e.get("series"):
        add("coverage", coverage)
    if e.get("region"):
        add("aircraft", flights)
    if not S.reel:  # a reel ends on its last real page; the same words are always in the caption
        pages.append(P.points(S, src, handle, "BEFORE YOU SHARE", "What this does not tell you.", e["limits"]))
    return pages, credits, stamp


def as_reel(e):
    """Moving charts and pictures suit a reel. A statement is for reading, so it stays a carousel unless its place can be shown and there is little to read."""
    return bool(e.get("reel")) or bool(e.get("place") and len(e.get("statements", ())) == 1 and not e["statements"][0]["url"].startswith("https://www.whitehouse.gov/"))


def licences(e):
    by = " ".join([e["src"], *(a["by"] for a in e.get("statements", ()))])
    return (["Contains public sector information licensed under the Open Government Licence v3.0."] if "UK " in by else []) \
        + (["European Commission text: CC BY 4.0, shortened."] if "European Commission" in by else [])


def build(e, recs, now, folder, handle):
    S = P.Size(as_reel(e))
    pages, credits, stamp = gather(e, recs, now, S, handle)
    (P.reel if S.reel else P.carousel)(folder, pages[:10], S)
    readings = "\n".join(f"{n}: {v}%" for n, v in e.get("rows", ()))
    (folder / "caption.txt").write_text(
        f"{e['head']}\n\n{stamp}. {e['note']}.\n\n{e['text']}\n\n" + (readings + "\n\n" if readings else "") + " ".join(e["limits"])
        + f"\n\nSource: {e['src']}\n" + "".join(c + "\n" for c in credits + [f"Report: {u}" for u in e.get("links", ())] + licences(e)) + ("Photo: US Geological Survey.\n" if e.get("photo") else "")
        + "\nSend this to someone who follows the news closely. What do you make of it?\n\n#osint #geopolitics #defense #worldnews #" + (e.get("topic") or "pentagon").replace("-", ""), "utf8")
