"""Finding, step one: what the world's press says a spy service or an army knows, plans or did. Read from the titles in GDELT's article index, at every run.

`stories` keeps the titles about the Pentagon, the CIA and other services, one story each, ranked by how many separate sites carry it.
`deeds` counts the titles that say one state hit another. That is how the robot notices a new strike by itself, and settles its own forecasts.
A title is only a pointer: it is never copied onto a piece, and what it says still has to be backed by other kinds of evidence (`brain.py`).
"""
import html
import io
import re
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from math import ceil

from . import blocked

# the states the robot watches: how a text names them, and the region of `collect.REGIONS` they lie in
STATES = {"cuba": ("cuban?s?", "Caribbean and Florida"), "venezuela": ("venezuelan?s?", "Northern South America"), "iran": ("iran(ian)?s?", "Middle East"),
          "yemen": ("yemen|houthis?", "Middle East"), "gaza": ("gaza|hamas", "Middle East"), "israel": ("israelis?|israel", "Middle East"),
          "syria": ("syrian?s?", "Middle East"), "iraq": ("iraqi?s?", "Middle East"), "lebanon": ("lebanon|hezbollah", "Middle East"),
          "ukraine": ("ukrain(e|ian)s?", "Eastern Europe"), "russia": ("russian?s?", "Eastern Europe"), "taiwan": ("taiwan(ese)?", "Taiwan and East Asia"),
          "north-korea": ("north korean?s?|dprk", "Taiwan and East Asia"), "china": ("china|chinese", "Taiwan and East Asia"),
          "sudan": ("sudan(ese)?", "East Africa and Red Sea"), "ethiopia": ("ethiopian?s?", "East Africa and Red Sea"), "somalia": ("somali(a|as|s)?", "East Africa and Red Sea"),
          "saudi-arabia": ("saudis?|saudi arabian?", "Middle East"), "pakistan": ("pakistani?s?", "South Asia"), "india": ("indian?s?", "South Asia"),
          "bangladesh": ("bangladeshi?s?", "South Asia"), "afghanistan": ("afghan(istan)?s?|taliban", "South Asia"), "finland": ("finland|finnish", "Northern Europe"),
          "poland": ("poland|polish", "Eastern Europe"), "colombia": ("colombian?s?", "Northern South America"), "haiti": ("haitian?s?", "Caribbean and Florida"),
          "south-korea": ("south korean?s?", "Taiwan and East Asia"), "japan": ("japan(ese)?", "Taiwan and East Asia"), "philippines": ("philippines?|filipino", "Taiwan and East Asia")}
INDEX = "https://data.gdeltproject.org/gdeltv2/"
QUARTER = timedelta(minutes=15)  # what one file of the index holds
# the Pentagon and the CIA first (owner, 31 December 2026), then the other services and what they work on
FIRST = re.compile(r"\b(CIA|Central Intelligence Agency|Pentagon|(Department of (War|Defense)|(War|Defense) Department)|Defense Intelligence Agency|National Security Agency|NSA(?=.{0,60}\b(cyber|encrypt\w*|hack\w*|spy\w*|surveillance|intelligence|phones?|routers?|quantum)\b)|Joint Chiefs|"
                   r"(Joint )?Special Operations|(US )?(Southern|Central|European|Africa|Cyber|Strategic|Indo-Pacific) Command|CENTCOM|SOUTHCOM|INDOPACOM|US (intelligence|intel|spy (agenc\w+|planes?|satellites?))|"
                   r"intelligence (assessments?|community|officials?|reports?|agenc\w+|findings?))\b")
THEN = re.compile(r"\b(MI5|MI6|GCHQ|Mossad|FSB|GRU|SVR|BND|spy (ring|chief|agenc\w+|network|satellites?|planes?|base)|spies|espionage|sabotage|leaked (documents?|files?|assessment)|satellite (images?|imagery) (shows?|reveals?)|"
                  r"nuclear (tests?|warheads?|sites?|facilit\w+|submarines?|arsenal)|ballistic missiles?|troop build-?up|mobili[sz](es|ed|ing|ation of) (\w+ )?(troops|reserv\w+|army|forces|National Guard)|undersea cables?|GPS jamming|airspace closed)\b", re.I)
NOISE = re.compile(r"\b(fiction|novel|film|movie|series|review|episode|season|trailer|book|memoir|Netflix|game|quiz|horoscope|crossword|obituary|recipe|9/11|JFK|football|NFL|NBA|cricket|"
                   r"career|vacanc\w+|admit card|recruitment|shares?|stock|ETF|DIA airport|Denver|impeach\w*|farce|spy shots?|lawsuit|sues?|Mossad chief's wife|pension|budget row|opinion|letters?)\b", re.I)
SMALL = set("""a about after against ahead all also amid an and are as at back be been before being but by can could day days did does down for from get gets had has have he her his how in into is it
    its just latest live may more most new news not now of off officials on one or our out over own people report reported reporting reports said say saying says she since so some still such take takes than that the their
    them then there these they this those three through to today told top two under until up update us video was we week were what when where which while who why will with would year years you your""".split())

ACT = (r"(retaliat(es|ed)|launch(es|ed)?|fires?|fired|strikes?|struck|attack(s|ed)?|airstrikes?|hits?|targets?|targeted|bomb(s|ed|ing)?|shells?|shelled|raids?|captures?|captured)")
US = r"(US|United States|Americans?|Pentagon|Trump|Hegseth)"
FORCES = (r"(US|American)( (military|air|army|navy|naval|Navy|Air Force|Army))? (bases?|troops|forces|targets?|warships?|ships?|soldiers|personnel|embassy|airbases?|positions?|jets?|military|carrier|destroyer)")
MAYBE = re.compile(r"\b(could|may|might|would|should|if|vows?|vowed|threat(s|ens?|ened)?|warn(s|ed|ing)?|plan(s|ned|ning)?|will|ready|readies|prepar(es?|ed|ing)|fears?|risk|not|never|no|didn't|won't|before|capable|"
                   r"able|possible|potential|weigh(s|ing)?|options?|mulls?|consider(s|ing)?|considered|ahead|anniversary|history|years? ago|deny|denies|denied|claims? it can|imminent|next|want(s|ed)?|urges?|calls? for|"
                   r"drill|exercise|simulat\w+|boats?|vessels?|tariffs?|sanctions?|sues?|deal|talks|trade|World Cup|team)\b", re.I)


# a title in which the US is the one that was hit
AIMED = re.compile(r"\b(at|on|against|towards?|hous(e|es|ing)|where|target(s|ing|ed)?|with|two|slain by) (the |two |some )?(US|American)\b|"
                   r"\b(US|American) (military |air |army |naval )?(bases?|targets?|troops|soldiers|sites|warships?) (hit|struck|attacked|targeted|under|in|come)\b", re.I)


def clean(t):
    t = html.unescape(html.unescape(t)).translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: "-", 0x2014: "-", 0xa0: " "})
    t = re.sub(r"\bU\. ?S\.( ?A\.)?(?=\W|$)", "US", re.sub(r"\s+", " ", t)).strip()
    head = re.split(r"\s+[|\u2022]\s+|\s+-\s+(?=[^-]{2,40}$)", t)[0]  # without the site's own name at the end
    return head if len(head) >= 25 else t


def index(t, get):
    """One 15-minute file: (site, title, link) for every article with a title."""
    z, out = zipfile.ZipFile(io.BytesIO(get(f"{INDEX}{t:%Y%m%d%H%M}00.gkg.csv.zip").content)), []
    for line in io.TextIOWrapper(z.open(z.namelist()[0]), "utf8", errors="replace"):
        f = line.split("\t")
        if len(f) > 26 and (m := re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", f[26])):
            out.append((f[3].removeprefix("www."), clean(m[1]), f[4]))
    return out


def core(t):
    return {re.sub(r"(ed|ing|es|s)$", "", w) for w in re.findall(r"[a-z0-9]{3,}", t.lower()) if w not in SMALL}


@lru_cache(None)
def names(c):
    return re.compile(rf"\b({STATES[c][0] if c in STATES else re.escape(c.replace('-', ' '))})\b", re.I)  # any other country goes by its own name


def states(t):
    """The watched states a text names, the one named first in front. South Sudan is not Sudan."""
    t = re.sub(r"\bSouth Sudan\w*", " ", t)
    at = {c: m.start() for c in STATES if (m := names(c).search(t))}
    if "china" in at and re.search(r"\b(South|East) China Sea\b", t):
        at["china"] += 200
    return sorted(at, key=at.get)


def stories(rows, most=12):
    """Titles that share their main words are one story. Each has its clearest title, how many sites carry it, and whether it is about the Pentagon or the CIA."""
    groups = []
    for site, t, link in rows:
        first = bool(FIRST.search(t))
        if not (first or THEN.search(t)) or NOISE.search(t) or len(core(t)) < 4:
            continue
        w = core(t)
        best = max(groups, key=lambda g: len(w & g["w"]) / min(len(w), len(g["w"])), default=None)
        if best and len(w & best["w"]) >= max(3, .5 * min(len(w), len(best["w"]))):
            best["sites"].setdefault(site, (t, link))
            best["us"] |= first
        else:
            groups.append({"w": w, "sites": {site: (t, link)}, "us": first})
    groups.sort(key=lambda g: (-len(g["sites"]) * (2 if g["us"] else 1), not g["us"]))
    out = []
    for g in groups[:most]:
        site, (t, link) = max(g["sites"].items(), key=lambda x: len(core(x[1][0]) & g["w"]) - len(x[1][0]) / 200)
        out.append({"t": t[:160], "u": link, "s": site, "n": len(g["sites"]), "us": g["us"]})
    return out


def recent(recs, now, hours=36):
    """The stories of the last hours put together: {"key", "country", "first", "last", "n" (separate sites, at least), "us", "items"}, the best first.

    A story counts as the same when two watched states match, or one state and enough of its words, so the many titles about one finding become one lead."""
    out = []
    for r in recs:
        at = datetime.fromisoformat(r["at"])
        d = r["signals"].get("leads", {})
        if not now - timedelta(hours=hours) <= at <= now or d.get("status") != "ok":
            continue
        for x in d["data"]["stories"]:
            if blocked.named(x["t"]):
                continue
            w, c = core(x["t"]), states(x["t"])
            c = c[0] if c else ""
            fit = lambda g: len(w & g["w"]) / min(len(w), len(g["w"])) + (.25 if c and c == g["country"] else 0)
            best = max(out, key=fit, default=None)
            if not best or fit(best) < .55 or c != best["country"] or len(w & best["w"]) < 2:
                best = {"country": c, "w": w, "first": r["at"], "sites": {}, "items": [], "us": x["us"]}
                out.append(best)
            best["last"], best["us"] = r["at"], best["us"] or x["us"]
            if x["s"] not in {i["s"] for i in best["items"]}:
                best["items"].append(x)
            best["sites"][x["t"][:60]] = max(x["n"], best["sites"].get(x["t"][:60], 0))
    for g in out:
        g["n"] = sum(g.pop("sites").values())
        g["items"].sort(key=lambda x: -x["n"])
        g["key"] = "-".join(sorted(g.pop("w"))[:6])
    return sorted(out, key=lambda g: -(g["n"] * (2 if g["us"] else 1) * (1.5 if g["country"] else 1)))


@lru_cache(None)
def rules(called):
    """For a country's names: titles that say the US hit it, and titles that say it hit US forces."""
    x, gap = rf"({called})", lambda n: rf"(\W+[\w'-]+){{0,{n}}}\W+"
    hit = re.compile(rf"\b{US}\b{gap(5)}{ACT}\b{gap(5)}{x}\b|\b{x}{gap(3)}(hit|struck|bombed|attacked) by {US}\b", re.I)
    back = re.compile(rf"\b{x}{gap(3)}{ACT}\b{gap(8)}{FORCES}\b|\b{FORCES}{gap(6)}(hit|struck|attacked|targeted) by{gap(2)}{x}\b|\b{x}{gap(2)}retaliat(es|ed)\b.{{0,70}}\b(missiles?|rockets?|drones?|strikes?|attacks?|bases?|fire[ds]?|firing|barrage)\b", re.I)
    return hit, back


PARTNER = re.compile(rf"(?<!\bwar )(?<!\bconflict )\b(with|alongside|joined by|backed by) (the |its |ally )*({'|'.join(p for p, _ in STATES.values())})\b", re.I)


def deeds(rows, least=3):
    """{"us>cuba": 12, "iran>us": 5}: how many separate sites say in a title that this happened, without a "may", a "warns" or a "plans"."""
    seen = defaultdict(set)
    for site, t, _ in rows:
        if MAYBE.search(t):
            continue
        ours = PARTNER.sub(" ", t)  # "strikes with Israel against Iran": Israel strikes too, it is not the one hit
        for c in STATES:
            if not names(c).search(t):
                continue
            hit, back = rules(STATES[c][0])
            alone = lambda m: m and states(m[0]) == [c]  # no other state between the two, or that one is the one acting or being hit
            if alone(back.search(t)):
                seen[f"{c}>us"].add(site)
            elif alone(hit.search(ours)) and not AIMED.search(t) and re.search(r"\b(US|United States|Americans?|Pentagon|Trump|Hegseth)\b", t):  # not the word "us"
                seen[f"us>{c}"].add(site)
    return {k: len(v) for k, v in sorted(seen.items(), key=lambda x: -len(x[1])) if len(v) >= least}


def read(get, since=None, most=12):
    """All titles since the last look, at least half an hour and at most three hours of them, because GitHub starts the robot only about once an hour."""
    last = datetime.strptime(re.search(r"/(\d{14})\.gkg", get(INDEX + "lastupdate.txt").text)[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - last > timedelta(hours=2):
        raise ValueError("files are old")
    n = min(most, max(2, ceil((last - since) / QUARTER))) if since else 2
    n += n % 2

    def one(i):
        try:
            return index(last - QUARTER * i, get)
        except Exception:  # a file is missing now and then
            return []
    with ThreadPoolExecutor(4) as ex:
        files = list(ex.map(one, range(n)))
    rows, most_at_once = [x for f in files for x in f], defaultdict(int)
    if len(rows) < 100:
        raise ValueError("files nearly empty")
    for i in range(0, n, 2):  # counted per half hour, or a longer wait would look like a bigger event
        for k, v in deeds(files[i] + files[i + 1]).items():
            most_at_once[k] = max(v, most_at_once[k])
    return {"until": last.isoformat(), "files": sum(map(bool, files)), "read": len(rows), "stories": stories(rows), "deeds": dict(sorted(most_at_once.items(), key=lambda x: -x[1]))}
