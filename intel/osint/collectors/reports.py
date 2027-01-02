"""Reports of armed violence, counted per region: GDELT's machine reading of the world's press, and the Uppsala programme's monthly record of conflict deaths.

All of them go back to journalists, so they are one family, `report`: however many of these sources say it, it is one kind of evidence and never two. What is counted are separate stories, not articles:
ten sites that print one agency's text are one. GDELT also guesses who did it to whom. That guess is often wrong ("US and Israel strike Iran" was read as a strike on Israel) and it names people, so those
columns are never looked at."""
import io
import re
import zipfile
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from urllib.parse import unquote, urlsplit

from ...leads import core
from .. import incidents, ledger, stats
from ..net import FetchError
from .base import Collector, NoReading

QUARTER, FILES, LEAST_FILES = timedelta(minutes=15), 12, 9  # three hours: GitHub starts an hourly job up to 2.1 hours late, so a shorter look would miss some
STORIES, SITES = 3, 5  # fewer separate stories or sites than this may be one mistake, copied
MONTHS, AT_ONCE, ABSENT, KNOWN = 24, 3, 6, 12  # months kept of UCDP, months read in one run, months not out (yet) after which a run stops asking, months needed before one can be compared

NAMES = re.compile(r"(?<![a-z])(?:uss|usns|uscgc|hms|hmcs|hmas|rfa|ins|roks|mv|m-v|mmsi|imo)[-_+ ]|(?<![a-z])(?:rch|reach|cnv|spar|forte|lagr|jake|homer)[-_]?\d{2,4}(?!\d)", re.I)  # a ship or a flight named in an address


def words(link):
    """The words of a link, which are nearly always those of the title."""
    path = re.sub(r"\.\w{2,5}$", "", unquote(urlsplit(link).path))
    return re.sub(r"[^\w]+|_", " ", max(path.split("/"), key=len))


def fit(link, kind, foreign):
    """May this address be shown beside the count? Not when it names a ship or a flight, nor when it may be about a crime, because such a title names private people. Words in another language cannot be read here:
    of those only the ones with a plain kind."""
    w = words(link)
    return link.startswith("https://") and not NAMES.search(unquote(link)) and not incidents.CRIME.search(w) and (kind not in ("force_not_specified", "occupation") if foreign else incidents.armed(w))


def articles(raw, english=True):
    """One file of events as {link: (kind of incident, country, place)}. Each article once, at the place most of its rows give."""
    z, rows = zipfile.ZipFile(io.BytesIO(raw)), defaultdict(list)
    for line in z.read(z.namelist()[0]).decode("utf8", "replace").splitlines():
        f = line.split("\t")  # 1 day of the event, 26 code, 51 how exact the place is, 53 its country, 56 and 57 where, 59 when it was read, 60 the article
        if len(f) < 61 or f[51] == "0" or not f[56] or not f[57] or not f[60].startswith("http"):
            continue
        # a place in the US is mostly "Washington strikes ...", and old events are looked back on
        if f[53] == "US" or datetime.strptime(f[59][:8], "%Y%m%d") - datetime.strptime(f[1], "%Y%m%d") > timedelta(days=2):
            continue
        if k := incidents.kind(f[26], w := words(f[60]), english and len(core(w)) >= 3):
            rows[f[60]].append((k, f[53], (float(f[56]), float(f[57]))))
    out = {}
    for link, got in rows.items():
        land = Counter(c for _, c, _ in got).most_common(1)[0][0]
        out[link] = min((k for k, _, _ in got), key=incidents.KINDS.index), land, Counter(p for _, c, p in got if c == land).most_common(1)[0][0]
    return out


def stories(found):
    """Articles about one thing put together: by the words they share, and where a link has no readable words by place and kind. [{"kind", "place", "sites", "links"}]"""
    out = []
    for link, (kind, land, place) in sorted(found.items()):
        w, site = core(words(link)), (urlsplit(link).hostname or "").removeprefix("www.")
        w = {x for x in w if not x.isdigit()}
        if len(w) < 3:
            same = next((g for g in out if not g["w"] and (g["land"], g["place"], g["kinds"].most_common(1)[0][0]) == (land, place, kind)), None)
        else:
            same = max((g for g in out if g["w"] and g["land"] == land), key=lambda g: len(w & g["w"]) / min(len(w), len(g["w"])), default=None)
            same = same if same and len(w & same["w"]) >= max(3, .5 * min(len(w), len(same["w"]))) else None
        if not same:
            out.append(same := {"w": w if len(w) >= 3 else set(), "land": land, "place": place, "kinds": Counter(), "sites": set(), "links": []})
        same["kinds"][kind] += 1
        same["sites"].add(site)
        same["links"].append(link)
    return [{"kind": g["kinds"].most_common(1)[0][0], "place": g["place"], "sites": g["sites"], "links": g["links"], "unread": not g["w"]} for g in out]


class ConflictReports(Collector):
    name, version, family = "conflict_reports", "1.0", "report"
    kinds = {"gdelt_events": "gdelt", "ucdp_deaths": "ucdp"}

    def gdelt(self, src):
        ask, tail = self.ctx.fetch, src.get("tail", "")
        first = ask.get(src["url"] + src["newest"])
        if not (m := re.search(r"/(\d{14})[\w.]*\.export", first.text)):
            raise NoReading("the list of files has changed")
        last = datetime.strptime(m[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        if self.ctx.now - last > timedelta(hours=2):
            raise NoReading("the newest file is old")
        proofs, found, read = [first.provenance], {}, 0
        for i in range(FILES):
            try:
                r = ask.ask("GET", f"{src['url']}{last - QUARTER * i:%Y%m%d%H%M%S}{tail}.export.CSV.zip", gap=.25)
                found |= articles(r.raw, not tail)
            except (FetchError, zipfile.BadZipFile):  # one is missing now and then
                continue
            proofs.append(r.provenance)
            read += 1
        if read < FILES // 2 or not found:
            raise NoReading(f"{read} of {FILES} files could be read, with {len(found)} reports of violence on earth")
        told, out = stories(found), []
        for name, (s, w, n, e) in self.ctx.geo.regions.items():
            if name in self.ctx.geo.inside or name == "Washington DC":  # a part of a region counted already; and places in the US are left out above, so nothing can be said about it, not even 0
                continue
            here = sorted((x for x in told if s <= x["place"][0] <= n and w <= x["place"][1] <= e), key=lambda x: -len(x["sites"]))
            sites = set().union(*(x["sites"] for x in here)) if here else set()
            flags = ["machine_translated"] * bool(tail and here) + ["coverage_drop"] * (read < LEAST_FILES) + ["few_separate_reports"] * (bool(here) and (len(here) < STORIES or len(sites) < SITES)) + ["at_least"] * any(x["unread"] for x in here)
            out.append(self.signal(src, "conflict_reports", self.ctx.geo.region(name), len(here), proofs, read / FILES, at=last, unit="separate stories in 3 h", flags=tuple(flags),
                                   attributes={"sites": len(sites), "kinds": dict(Counter(x["kind"] for x in here).most_common()), "links": [a[0] for x in here if (a := [y for y in x["links"] if fit(y, x["kind"], bool(tail))])][:3], "original_language": "not English" if tail and here else None}))
        return out

    def ucdp(self, src):
        """Deaths in organised violence per region and month, as researchers coded them: the long view that says what an ordinary month looks like. It comes weeks late, so it can never raise an event (no rule under [baselines]).
        Each month is read once; only the totals per region are remembered (public), and its events go to the ledger of incidents (ledger.py)."""
        name, now, head, proofs, missing, found, done = "ucdp", self.ctx.now, self.key(src), [], 0, [], []
        known = dict(self.ctx.state.recall(name))
        ago = lambda i: divmod(now.year * 12 + now.month - 1 - i, 12)
        wanted = [f"{ago(i)[0]}-{ago(i)[1] + 1:02d}" for i in range(1, MONTHS + 1)]  # the newest first
        for month in [m for m in wanted if m not in known]:
            if len(done) == AT_ONCE or missing == ABSENT:  # the newest months are often not out yet, and must not stand in the way of the older ones
                break
            url, page, rows, mine = f"{src['url']}{int(month[2:4])}.0.{int(month[5:])}", 1, [], []
            try:
                while True:
                    r = self.ctx.fetch.get(url, {"pagesize": 1000, "page": page}, head)
                    d, page = r.json(), page + 1
                    rows += d["Result"]
                    mine.append(r.provenance)
                    if page > d["TotalPages"]:
                        break
            except FetchError as x:
                if "HTTP 404" not in str(x):
                    raise
                missing += 1
                continue
            if not rows:
                raise NoReading(f"{month} is empty, which is not believable")
            proofs += mine
            found += ledger.recorded(rows, mine[0], self.ctx.geo)
            done.append((name, month))
            known[month] = {k: [sum(1 for _ in here), sum(int(x["best"]) for x in here)] for k, (s, w, n, e) in self.ctx.geo.regions.items() if k not in self.ctx.geo.inside
                            for here in [[x for x in rows if s <= float(x["latitude"]) <= n and w <= float(x["longitude"]) <= e]]}
        if not proofs:
            if known:
                return []  # nothing new since the last month that was read: no fault
            raise NoReading("no month could be read")
        known = {m: known[m] for m in sorted(known) if m in wanted}
        self.ctx.state.note(name, known)
        self.events, self.complete = found, done  # only now, when every month asked for was read to its end
        newest, out = max(known), []
        at = datetime(int(newest[:4]), int(newest[5:]), monthrange(int(newest[:4]), int(newest[5:]))[1], 12, tzinfo=timezone.utc)
        for region, (events, deaths) in known[newest].items():
            before = [v[region][1] for m, v in known.items() if m != newest and region in v]
            out.append(self.signal(src, "conflict_deaths", self.ctx.geo.region(region), deaths, proofs, at=at, unit="deaths in the month", **stats.z(deaths, before, src["floor"], KNOWN),
                                   attributes={"month": newest, "events": events, "months_known": len(before) + 1, "middle_month": median(before) if before else None}))
        return out
