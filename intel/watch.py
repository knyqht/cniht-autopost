"""The watch list: dry official records that rarely change and often say more than a speech does. Kept in data/watch.json, with the day of every change.

travel   US travel warnings by state (State Department): the level, and whether embassy staff were told to leave
flights  US flight bans and warnings by state (aviation regulator FAA): which airspace, why, and until when
fleet    how many US aircraft carriers and large amphibious ships are in each sea (USNI News, every Monday). Only counts: no names, no positions
"""
import html
import json
import re
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import analyse, collect, leads
from .collect import get, plain

FILE = collect.ROOT / "data" / "watch.json"
FAA = "https://www.faa.gov/air_traffic/publications/us_restrictions"
TRAVEL = "https://travel.state.gov/_res/rss/TAsTWs.xml"
FLEET = "https://news.usni.org/feed"
LEAVE = re.compile(r"[^.]*\b((ordered|authori[sz]ed)( the)?( voluntary)? departure|order(ed|s)\b[^.]{0,80}\b(to leave|to depart|out of)|(suspended|suspends)( all| its)* operations|closed (the|its) embassy)[^.]*\.", re.I)
MONTHS = {m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48].strip("-")


def travel():
    x, out = get(TRAVEL).content.decode("utf8", "ignore"), {}
    for it in re.findall(r"<item>([\s\S]*?)</item>", x):
        f = lambda k: plain(html.unescape(m[1])) if (m := re.search(rf"<{k}>([\s\S]*?)</{k}>", it)) else ""
        if m := re.match(r"(.+?) - Level (\d)", f("title")):
            told, d = LEAVE.search(f("description")), re.search(r"(\d{1,2}) (\w{3}) (20\d\d)", f("pubDate"))
            out[slug(m[1])] = {"name": m[1], "day": f"{d[3]}-{MONTHS[d[2].upper()]:02d}-{int(d[1]):02d}", "level": int(m[2]), "staff": told[0].strip()[:240] if told else ""}
    if len(out) < 150:
        raise ValueError("feed layout changed")
    return out


def words(pdf):
    """The text of one of these one-page notices. Their fonts number the letters 29 places below the usual code."""
    out = []
    for m in re.finditer(rb"stream\r?\n([\s\S]*?)endstream", pdf):
        try:
            s = zlib.decompress(m[1])
        except zlib.error:
            continue
        if b"BT" not in s:
            continue
        for t in re.finditer(rb"\[((?:<[0-9A-Fa-f]+>|\((?:\\.|[^\\)])*\)|[^\]<(])*)\]\s*TJ|(<[0-9A-Fa-f]+>|\((?:\\.|[^\\)])*\))\s*Tj|T[dDm*]", s):
            if t[1] is None and t[2] is None:
                out.append(" ")
                continue
            for code, text, gap in re.findall(rb"<([0-9A-Fa-f]+)>|\(((?:\\.|[^\\)])*)\)|(-\d{3,})", t[1] or t[2]):
                out.append("".join(chr(int(code[i:i + 4], 16) + 29) for i in range(0, len(code), 4)) if code else " " if gap else re.sub(rb"\\(.)", rb"\1", text).decode("cp1252", "replace"))
    return re.sub(r"\s+", " ", "".join(out))


def notice(pdf, number):
    """When a flight notice starts and ends, and the reason it gives. Empty values if the page cannot be read with certainty."""
    t = words(pdf)
    if not (at := re.search(" ?".join(map(re.escape, number)), t)):  # some files hold several notices: only read from this number on
        return {}
    t = t[at.start():]
    when = lambda m: datetime(int(m[4]), MONTHS[m[2]], int(m[1]), int(m[3][:2]), int(m[3][2:]), tzinfo=timezone.utc).isoformat()
    day = r"(\d{1,2}) ?([A-Z]{3}) ?(\d{4}) UTC (20\d\d)"
    start, end = re.search(rf"UNL: ?{day} UNTIL", t), re.search(rf"UNTIL ?{day}", t)
    why = re.search(r"RISKS? (?:ASSOCIATED WITH|DUE TO|FROM) ([A-Z][A-Z ,\-]{5,90}?)\.", t)
    return {"from": when(start) if start else "", "until": when(end) if end else "", "why": why[1].lower() if why else ""}


def area(title):
    t = title.lower()
    return "part" if re.search(r"portions? of|specified|overwater|adjacent", t) else "all"


def flights(known=()):
    """{state: {number of the notice: what it says}}. Each notice is read once; `known` numbers are only listed."""
    page, out, todo = get(FAA).content.decode("utf8", "ignore"), {}, []
    for part in re.split(r"<h2[^>]*>", page)[1:]:
        place = re.sub(r"^(\w+), (North|South)$", r"\2 \1", plain(re.split(r"</h2>", part)[0]))
        for t in map(plain, re.findall(r"<li[^>]*>([\s\S]*?)</li>", part)):  # bans that have become a standing rule
            if m := re.search(r"\bSFAR ?\)? ?(\d+) ?[-\u2013] ?Prohibitions? Against", t, re.I):
                out.setdefault(slug(place), {"name": place, "notices": {}})["notices"][f"SFAR {m[1]}"] = {"kind": "ban", "area": "all", "title": "Standing rule", "rule": True}
        for link, t in re.findall(r'<a href="([^"]+)"[^>]*>([\s\S]*?)</a>', part):
            t = plain(t)
            if (m := re.search(r"NOTAM ([A-Z]\d{4}/\d\d)", t)) and not re.search("Pointer", t):
                row = {"kind": "ban" if "Prohibition" in t else "warning", "area": area(t), "title": re.sub(r".*?United States of America ", "", t)[:160]}
                out.setdefault(slug(place), {"name": place, "notices": {}})["notices"][m[1]] = row
                if m[1] not in known and m[1][-2:] >= f"{datetime.now(timezone.utc) - timedelta(days=90):%y}":  # older ones are only listed
                    todo.append((row, m[1], link if link.startswith("http") else "https://www.faa.gov" + link if link[0] == "/" else FAA.rsplit("/", 1)[0] + "/" + link))
    if len(out) < 8:
        raise ValueError("page layout changed")

    def read(x):
        try:
            return notice(get(x[2]).content, x[1])
        except Exception as e:  # the notice is still listed, only without its hours
            print("flight notice not read:", type(e).__name__)
            return {}
    with ThreadPoolExecutor(4) as ex:
        for (row, *_), more in zip(todo, ex.map(read, todo)):
            row |= more
    return out


def fleet():
    """{Monday: {sea: [aircraft carriers, large amphibious ships]}} from the weekly trackers still in the feed."""
    out = {}
    for it in re.findall(r"<item>([\s\S]*?)</item>", get(FLEET).content.decode("utf8", "ignore")):
        if not (m := re.search(r"Fleet and Marine Tracker: (\w+)\.? (\d+), (\d{4})", it)):
            continue
        day, seas = f"{m[3]}-{MONTHS[m[1][:3].upper()]:02d}-{int(m[2]):02d}", {}
        body = html.unescape(it.split("<content:encoded>")[-1])
        for part in re.split(r"<h[2-5][^>]*>\s*(?:<[^>]+>\s*)*(?=In (?:the )?[A-Z])", body)[1:]:
            sea = re.sub(r"^In (the )?", "", plain(re.split(r"</h[2-5]>", part)[0]))[:40]
            hulls = lambda kind: len(set(re.findall(rf"\({kind}[- ]?(\d+)\)", part)))
            seas[sea] = [hulls("CVN"), hulls("LH[AD]")]
        if len(seas) >= 4:
            out[day] = seas
    if not out:
        raise ValueError("no tracker in the feed")
    return out


def old(w, now, hours=3):
    """Whether it is time to look again."""
    return not w.get("read") or now - datetime.fromisoformat(w["read"]) > timedelta(hours=hours)


def load():
    return json.loads(FILE.read_text("utf8")) if FILE.exists() else {"travel": {}, "flights": {}, "fleet": {}}


def update(now, w=None):
    """Read all three and note what changed. A source that fails changes nothing. Returns (the list, changes as (what, state, new, old))."""
    w, news, at = w or load(), [], now.isoformat(timespec="minutes")
    known = {n for s in w["flights"].values() for n in s["notices"]}

    def one(fn, *a):
        try:
            return fn(*a)
        except Exception as e:
            print("watch list: no reading from", fn.__name__, type(e).__name__, str(e)[:80])
    with ThreadPoolExecutor(3) as ex:
        t, f, n = (x.result() for x in (ex.submit(one, travel), ex.submit(one, flights, known), ex.submit(one, fleet)))
    first = not w["travel"]
    for s, x in (t or {}).items():
        old = w["travel"].get(s, [])
        if old and (old[-1]["level"], bool(old[-1]["staff"])) == (x["level"], bool(x["staff"])) or not old and x["level"] < 3:
            continue
        w["travel"][s] = (old + [x | {"seen": "" if first else at}])[-4:]
        if not first:
            news.append(("travel", s, x, old[-1] if old else None))
    first = not w["flights"]
    for s, x in (f or {}).items():
        mine = w["flights"].setdefault(s, {"name": x["name"], "notices": {}})["notices"]
        for i, row in x["notices"].items():
            if i not in mine:
                before = max(mine.values(), key=lambda r: r.get("from") or r["seen"], default=None)
                mine[i] = row | {"seen": "" if first else at}  # unknown for those that were there before the first look
                if not first:
                    news.append(("flights", s, mine[i] | {"id": i}, before))
    if f:  # a notice that is no longer listed has ended
        for s, x in w["flights"].items():
            for i, row in x["notices"].items():
                if not row.get("gone") and i not in f.get(s, {"notices": {}})["notices"]:
                    row["gone"] = at
                    news.append(("lifted", s, row | {"id": i}, None))
    for day, seas in (n or {}).items():
        w["fleet"].setdefault(day, seas)
    w["fleet"] = dict(sorted(w["fleet"].items())[-60:])
    w["read"] = at
    return w, news


# the seas from which ships reach each watched region
NEAR = {"Caribbean and Florida": "Caribbean|Gulf of (America|Mexico)|Florida", "Northern South America": "Caribbean", "Middle East": "Arabian|Red Sea|Persian|Oman|Aden|Mediterranean|Hormuz",
        "East Africa and Red Sea": "Red Sea|Aden|Arabian|Indian Ocean", "Taiwan and East Asia": "Japan|South China|East China|Philippine|Taiwan|Yellow|Korea|Thailand",
        "Eastern Europe": "Mediterranean|Black|Baltic|Adriatic|North Sea", "Northern Europe": "North Sea|Baltic|Norwegian|Arctic|North Atlantic", "South Asia": "Arabian|Indian Ocean|Bengal"}
SIGNS = {"tankers": "Refuelling planes gather", "carrier": "An aircraft carrier is near", "staff": "Embassy staff told to leave", "airspace": "New US flight ban or warning"}


def carriers(w, region, now):
    """(aircraft carriers in the seas around a region, large amphibious ships, day of the count), or None without a count of the last ten days."""
    day = max(w["fleet"], default="")
    if not day or now - datetime.fromisoformat(day).replace(tzinfo=timezone.utc) > timedelta(days=10):
        return None
    seas = [v for sea, v in w["fleet"][day].items() if re.search(NEAR[region], sea)]
    return sum(v[0] for v in seas), sum(v[1] for v in seas), day


def notices(c, w, now):
    """The flight bans and warnings in force for one state, the newest first: (number, notice)."""
    rows = [(i, r) for x in w["flights"].values() if leads.names(c).search(x["name"]) for i, r in x["notices"].items()]
    live = [(i, r) for i, r in rows if not r.get("gone") and (not r.get("until") or datetime.fromisoformat(r["until"]) > now)]
    return sorted(live, key=lambda x: x[1].get("from") or x[1].get("seen") or "", reverse=True)


def advice(c, w):
    """The travel warnings kept for one state, the newest last. Some are listed under a longer name, such as Mainland China."""
    return w["travel"].get(c) or next((rows for rows in w["travel"].values() if leads.names(c).search(rows[-1]["name"])), [])


def signs(c, w, recs, now):
    """What was seen before US strikes, as it stands now around one state: {sign: {"on", "say", "day", "by"}}. `on` is None when it cannot be read."""
    region, out, today = leads.STATES[c][1], {}, f"{now:%Y-%m-%d}"
    r = next(r for r in analyse.judge(recs, now) if r["key"] == f"tanker:{region}")
    out["tankers"] = {"on": {"up": True, "normal": False, "down": False}.get(r["state"]), "day": today, "by": "adsb.lol",
                      "say": "no reading now" if r["value"] is None else "too few days counted to judge" if r["normal"] is None else f"{r['value']:.0f} in view, {r['normal']:.0f} is usual"}
    n = carriers(w, region, now)
    home = region == "Taiwan and East Asia"  # one is always based in Japan
    out["carrier"] = {"on": n and n[0] > home, "day": n[2] if n else today, "by": "USNI News", "say": "no count this week" if not n else
                      ("only the one based in Japan" if home and n[0] == 1 else f"{n[0]} near" if n[0] else "none near") + (f", {n[1]} large landing ship{'s' * (n[1] > 1)}" if n[1] else "")}
    t = (advice(c, w) or [None])[-1]
    new = lambda day: now - datetime.fromisoformat(day[:10]).replace(tzinfo=timezone.utc) < timedelta(days=60)
    left = bool(t and t["staff"] and new(t["day"]))
    out["staff"] = {"on": left if w["travel"] else None, "day": t["day"] if t else today, "by": "US State Department",
                    "say": "told to leave" if left else f"no order found, travel warning {t['level']} of 4" if t else "no order found"}
    live = notices(c, w, now)
    fresh = [(i, r) for i, r in live if (at := r.get("from") or r.get("seen")) and new(at)]
    i, r = fresh[0] if fresh else live[0] if live else (None, None)
    ends = f", until {(e := datetime.fromisoformat(r['until'])).day} {e:%B}" if r and r.get("until") else ""
    out["airspace"] = {"on": bool(fresh) if w["flights"] else None, "day": (r.get("from") or r.get("seen") or today)[:10] if r else today, "by": "US aviation regulator FAA", "id": i,
                       "say": f"{r['kind']} for {'part' if r['area'] == 'part' else 'all'} of it{ends}" if fresh else f"an old {r['kind']}, nothing new" if live else "none in force"}
    return out


def save(w):
    FILE.write_text(json.dumps(w, indent=1, ensure_ascii=False, sort_keys=True), "utf8", newline="\n")
