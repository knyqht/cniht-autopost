"""What governments put on paper: sanctions, arms contracts, and the newspaper index of geopolitical risk. Counts only, never a name of a person, firm or ship.
All of it is in the family `claim`: an act or a text of a government, or the words of newspapers, is shown beside an event and never counted as evidence of one."""
import csv
import io
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from ...collect import plain
from .. import stats
from ..signal import Geo
from .base import Collector, NoReading
from .feeds import items

WEEK = timedelta(days=7)
KINDS = {"vessel": "ship", "person": "individual", "enterprise": "organisation", "entity": "organisation", "-0-": "organisation", "": "organisation"}  # one word for the same thing on all three lists
ARMS = {"350": "not specified", "351": "emergency and security", "352": "police", "353": "weapons and ammunition", "354": "military vehicles", "355": "warships", "356": "military aircraft and missiles",
        "357": "military electronics", "358": "personal equipment"}  # the EU's list of goods, group 35


class OfficialRecords(Collector):
    name, version, family = "official_records", "1.0", "claim"
    kinds = {"ofac_sanctions": "ofac", "uk_sanctions": "uk", "eu_sanctions": "eu", "ocds_awards": "ocds", "ted_awards": "ted", "dod_awards": "dod", "gpr_index": "gpr"}

    # ---- sanctions
    def designations(self, src, rows, proofs, **more):
        """rows: (programme, kind) of every new entry. One signal per region, also when it is 0: the list was read."""
        places = self.ctx.registry.collectors[self.name]["places"]
        by = {k: [] for k in [*places, "Worldwide"]}
        for programme, kind in rows:
            by[next((k for k, words in places.items() if re.search("|".join(words), programme, re.I)), "Worldwide")].append((programme, kind))
        return [self.signal(src, "sanction_designation", self.ctx.geo.region(k) if k in self.ctx.geo.regions else Geo(k), len(xs), proofs, unit="new in 7 days",
                            attributes={"claim_provenance": src["entity"], "programmes": dict(Counter(p for p, _ in xs).most_common(8)), "kinds": dict(Counter(KINDS.get(t, t) for _, t in xs))} | more) for k, xs in by.items()]

    def remember(self, src, ships):
        """Numbers of listed ships, for ais.py. Private, never in the repository."""
        have = self.ctx.state.read("sanctioned-ships")
        self.ctx.state.write("sanctioned-ships", have | {f"from-{src['id']}": sorted(ships)})

    def ofac(self, src):
        """This list gives no dates, but its numbers only rise: what is above the highest number of a week ago is new."""
        r = self.ctx.fetch.get(src["url"])
        rows = [x for x in csv.reader(io.StringIO(r.raw.decode("latin1"))) if len(x) >= 12 and x[0].strip().isdigit()]
        if (len(rows) < src["least_entries"] and not self.ctx.dry):
            raise NoReading("the list is far too short")
        if not self.ctx.dry:
            self.remember(src, {m for x in rows if x[2].strip() == "vessel" for m in re.findall(r"(?:IMO|MMSI)\D{0,3}(\d{7,9})\b", x[11])})
        today, top = f"{self.ctx.now:%Y-%m-%d}", max(int(x[0]) for x in rows)
        marks = self.ctx.state.recall(f"marks-{src['id']}")
        keep = {d: n for d, n in (marks | {today: marks.get(today, top)}).items() if self.ctx.now.date() - datetime.fromisoformat(d).date() <= WEEK}
        self.ctx.state.note(f"marks-{src['id']}", keep)
        first = min(keep)
        if first == today:
            return []  # the first look: nothing to compare with yet
        new = [x for x in rows if int(x[0]) > keep[first]]
        return self.designations(src, [(re.split(r"\] \[", x[3].strip())[0].strip("[] "), x[2].strip()) for x in new], [r.provenance], days=(self.ctx.now.date() - datetime.fromisoformat(first).date()).days)

    def dated(self, src, r, rows):
        """rows: {id: (day, programme, kind)}"""
        days = [d for d, _, _ in rows.values() if d]
        if (len(rows) < src["least_entries"] and not self.ctx.dry) or not days:
            raise NoReading("the list is far too short or has no dates")
        return self.designations(src, [(p, k) for d, p, k in rows.values() if d and timedelta(0) <= self.ctx.now - d <= WEEK], [r.provenance])

    def uk(self, src):
        r, rows, ships = self.ctx.fetch.get(src["url"]), {}, set()
        text = r.raw.decode("utf-8-sig", "replace")
        for x in csv.DictReader(io.StringIO(text[text.index("\n") + 1:])):  # the first line is the date of the report
            d = x["Date Designated"]
            rows[x["Unique ID"]] = (datetime.strptime(d, "%d/%m/%Y").replace(tzinfo=timezone.utc) if d.strip() else None, x["Regime Name"], x["Designation Type"].lower())
            ships |= set(re.findall(r"\b\d{7}\b", x.get("IMO number") or ""))
        if not self.ctx.dry:
            self.remember(src, ships)
        return self.dated(src, r, rows)

    def eu(self, src):
        r, rows, names = self.ctx.fetch.get(src["url"]), {}, self.ctx.registry.collectors[self.name]["eu_programmes"]
        for x in csv.DictReader(io.StringIO(r.raw.decode("utf-8-sig", "replace")), delimiter=";"):
            d, p = x["Entity_DesignationDate"] or x["Entity_Regulation_PublicationDate"], x["Entity_Regulation_Programme"]
            rows[x["Entity_LogicalId"]] = (datetime.fromisoformat(d).replace(tzinfo=timezone.utc) if d else None, names.get(p, p), x["Entity_SubjectType_ClassificationCode"])
        return self.dated(src, r, rows)

    # ---- contracts
    def awards(self, src, groups, proofs, **more):
        """groups: for each award the set of its groups of goods."""
        return [self.signal(src, "procurement_award", Geo(src["region"]), len(groups), proofs, unit="awards in 7 days",
                            attributes={"claim_provenance": src["entity"], "goods": dict(Counter(ARMS.get(g, "other") for gs in groups for g in gs).most_common())} | more)]

    def ocds(self, src):
        url, proofs, groups, read = src["url"], [], [], 0
        params = {"publishedFrom": f"{self.ctx.now - WEEK:%Y-%m-%dT%H:%M:%S}", "stages": "award", "limit": 100}
        for _ in range(20):
            r = self.ctx.fetch.get(url, params)
            d, params = r.json(), None
            proofs.append(r.provenance)
            read += len(d["releases"])
            for x in d["releases"]:
                t = x.get("tender", {})
                codes = {str(c.get("id", "")) for c in [t.get("classification") or {}, *(t.get("additionalClassifications") or [])]}
                if g := {c[:3] for c in codes if c.startswith("35")}:
                    groups.append(g)
            url = (d.get("links") or {}).get("next")
            if not url or self.ctx.dry:
                break
        else:
            raise NoReading("more pages than expected")
        if not read:
            raise NoReading("no award of any kind in a week")
        return self.awards(src, groups, proofs, of_all=read)

    def ted(self, src):
        body = {"query": f"classification-cpv IN (35000000) AND publication-date>={self.ctx.now - WEEK:%Y%m%d} AND form-type IN (result)",
                "fields": ["publication-number", "classification-cpv", "buyer-country", "total-value", "total-value-cur"], "limit": 250, "paginationMode": "ITERATION"}
        rows, proofs, token = [], [], None
        for _ in range(20):
            r = self.ctx.fetch.ask("POST", src["url"], body=body | ({"iterationNextToken": token} if token else {}))
            d = r.json()
            proofs.append(r.provenance)
            rows += d["notices"]
            token = d.get("iterationNextToken")
            if self.ctx.dry or not token or not d["notices"]:
                break
        else:
            raise NoReading("more pages than expected")
        if not rows:
            raise NoReading("no arms contract in the whole EU in a week, which is not believable")
        euro = sum(x["total-value"] for x in rows if isinstance(x.get("total-value"), (int, float)) and set(x.get("total-value-cur") or []) == {"EUR"})
        return self.awards(src, [{c[:3] for c in x.get("classification-cpv") or [] if c.startswith("35")} for x in rows], proofs, buyers=dict(Counter(c for x in rows for c in set(x.get("buyer-country") or [])).most_common(10)),
                           million_euro=round(euro / 1e6, 1))

    def dod(self, src):
        """The daily page of US defence contracts: one paragraph per award, under the name of the service that pays."""
        feed = self.ctx.fetch.get(src["url"])
        new = [x for x in items(feed.raw) if x["at"] and timedelta(0) <= self.ctx.now - x["at"] <= WEEK]
        if not new:
            raise NoReading("no page of contracts in a week")
        n, dollars, proofs = Counter(), 0.0, [feed.provenance]
        for x in new:
            r = self.ctx.fetch.get(x["link"])
            proofs.append(r.provenance)
            service = "other"
            for p in map(plain, re.findall(r"<p[^>]*>([\s\S]*?)</p>", r.text)):
                if re.fullmatch(r"[A-Z .,&-]{4,60}", p):
                    service = p.title()
                elif (m := re.search(r"\$([\d,]{7,})", p)) and re.search(r"\b(awarded|contract)\b", p):
                    n[service] += 1
                    dollars += float(m[1].replace(",", ""))
        if not n:
            raise NoReading("no award could be read")
        return [self.signal(src, "procurement_award", Geo(src["region"]), sum(n.values()), proofs, unit="awards in 7 days", attributes={"claim_provenance": src["entity"], "paid_by": dict(n.most_common()), "million_dollars": round(dollars / 1e6, 1)})]

    # ---- newspapers
    def gpr(self, src):
        """The daily index of Caldara and Iacoviello: how much ten newspapers write about wars and threats. 100 is the mean of 1985 to 2019."""
        r = self.ctx.fetch.get(src["url"])
        if self.ctx.dry:
            rows = [(x["day"], x["all"], x["acts"], x["threats"]) for x in json.loads(r.raw)]
        else:
            import xlrd  # the file is an old Excel workbook
            s = xlrd.open_workbook(file_contents=r.raw).sheet_by_index(0)
            col = {n: i for i, n in enumerate(s.row_values(0))}
            rows = [tuple(s.cell_value(i, col[k]) for k in ("DAY", "GPRD", "GPRD_ACT", "GPRD_THREAT")) for i in range(max(1, s.nrows - 70), s.nrows)]
        rows = [x for x in rows if isinstance(x[1], (int, float))]
        if not rows:
            raise NoReading("no values")
        at = datetime.strptime(str(rows[-1][0])[:8], "%Y%m%d").replace(hour=12, tzinfo=timezone.utc)
        if self.ctx.now - at > timedelta(days=14):
            raise NoReading("the index is old")
        return [self.signal(src, "gpr_shift", Geo("Worldwide"), rows[-1][1], [r.provenance], at=at, unit="100 = 1985-2019", attributes={"claim_provenance": src["entity"], "acts": round(rows[-1][2], 1), "threats": round(rows[-1][3], 1)},
                            **stats.z(rows[-1][1], [x[1] for x in rows[:-1]], self.ctx.registry.baselines["gpr_shift"]["floor"], 30))]
