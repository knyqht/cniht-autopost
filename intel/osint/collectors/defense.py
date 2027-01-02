"""Arms makers against the whole market, options trading in them, and the fear index near against far."""
import csv
import io
from datetime import datetime, timedelta, timezone
from statistics import mean

from .. import stats
from ..signal import Geo
from .base import Collector, NoReading

US = Geo("US markets")
SPAN = 5  # trading days


def strength(bars, basket, benchmark, span=SPAN):
    """Return of the basket over `span` days minus the benchmark's, for every day, and who led on the last one. bars: {symbol: {day: close}}"""
    have = [s for s in basket if s in bars]
    days = sorted(set(bars.get(benchmark, {})).intersection(*(bars[s] for s in have))) if have else []
    gain = lambda s, i: (bars[s][days[i]] / bars[s][days[i - span]] - 1) * 100
    rows = [(days[i], {s: gain(s, i) - gain(benchmark, i) for s in have}) for i in range(span, len(days))]
    return [(d, mean(g.values()), g) for d, g in rows]


class DefenseMarkets(Collector):
    name, version, family = "defense_markets", "1.0", "market"
    kinds = {"alpaca_bars": "bars", "alpaca_options": "options", "cboe_vix": "term", "eia_spot": "oil", "sovereign_cds": "default_risk"}

    def head(self):
        return {"APCA-API-KEY-ID": self.ctx.registry.secret("ALPACA_KEY_ID"), "APCA-API-SECRET-KEY": self.ctx.registry.secret("ALPACA_SECRET")}

    def pages(self, url, params):
        token = None
        for _ in range(10):
            r = self.ctx.fetch.get(url, params | {"page_token": token}, headers=self.head())
            yield r
            token = r.json().get("next_page_token")
            if not token:
                return
        raise NoReading("more pages than expected")

    def bars(self, src):
        closes, proofs = {}, []
        since = f"{self.ctx.now - timedelta(days=130):%Y-%m-%d}"
        for r in self.pages(src["url"], {"symbols": ",".join([*src["basket"], src["benchmark"]]), "timeframe": "1Day", "start": since, "adjustment": "all", "feed": "iex", "limit": 10000}):
            proofs.append(r.provenance)
            for s, rows in r.json()["bars"].items():
                closes.setdefault(s, {}).update({x["t"][:10]: x["c"] for x in rows})
        rows = strength(closes, src["basket"], src["benchmark"])
        if not rows:
            raise NoReading("not enough days")
        day, v, each = rows[-1]
        ahead = sorted((s for s in each if each[s] > 0), key=lambda s: -each[s])
        d = stats.z(v, [x for _, x, _ in rows[:-1]], .5, 30)
        # a rise carried by a few names while the rest stand still is the pattern worth flagging
        narrow = d.get("z_score", 0) >= 3 and len(ahead) <= len(each) / 2
        return [self.signal(src, "relative_strength", US, v, proofs, len(each) / len(src["basket"]), at=datetime.fromisoformat(day).replace(hour=21, tzinfo=timezone.utc),
                            unit="% over 5 days", flags=("narrow",) if narrow else (), attributes={"breadth": round(len(ahead) / len(each), 2), "leaders": ahead[:3]}, **d)]

    def options(self, src):
        """Options traded today and how many of them bet on a rise. What is usual comes from the robot's own earlier readings."""
        calls = puts = 0
        proofs = []
        for symbol in src["symbols"]:
            for r in self.pages(f"{src['url']}/{symbol}", {"feed": "indicative", "limit": 1000}):
                proofs.append(r.provenance)
                for contract, x in r.json()["snapshots"].items():
                    bar = x.get("dailyBar") or {}
                    if bar.get("t", "")[:10] != f"{self.ctx.now:%Y-%m-%d}":
                        continue  # an untouched contract still shows its last traded day
                    if contract[-9] == "C":  # symbol, date, C or P, then the price in 8 digits
                        calls += bar["v"]
                    else:
                        puts += bar["v"]
        if not calls + puts:
            raise NoReading("no options traded today")
        return [self.signal(src, "options_volume", US, calls + puts, proofs, unit="contracts"),
                self.signal(src, "call_share", US, calls / (calls + puts), proofs, unit="of volume")]

    def oil(self, src):
        """Price of Brent crude. It is on and waits for a free key from eia.gov/opendata/register.php, as the secret EIA_API_KEY. Spot prices, one day or more late; oil futures cost money."""
        r = self.ctx.fetch.get(src["url"], {"api_key": self.ctx.registry.secret("EIA_API_KEY"), "frequency": "daily", "data[0]": "value", "facets[series][]": src["series"], "sort[0][column]": "period",
                                            "sort[0][direction]": "desc", "length": 120})
        return self.close(src, "commodity_price", r, sorted((x["period"], float(x["value"])) for x in r.json()["response"]["data"] if x.get("value") is not None), "dollars a barrel")

    def default_risk(self, src):
        """What insurance against a state's default costs. There is no free source that may be used: S&P Global Market Intelligence and ICE sell these prices, on request.
        To switch on: a contract, its address and key in the registry, and an answer in this shape: [{"date", "country", "spread_bp"}]."""
        r = self.ctx.fetch.get(src["url"], headers={"Authorization": f"Bearer {self.ctx.registry.secret('CDS_API_KEY')}"})
        by = {}
        for x in r.json():
            by.setdefault(x["country"], []).append((x["date"], float(x["spread_bp"])))
        if not by:
            raise NoReading("empty answer")
        return [s for c, rows in by.items() for s in self.close(src, "sovereign_cds", r, sorted(rows), "basis points", c)]

    def close(self, src, kind, r, rows, unit, place=None):
        """The change of the last five days against the earlier ones."""
        if len(rows) <= SPAN:
            raise NoReading("not enough days")
        day = datetime.fromisoformat(rows[-1][0]).replace(hour=21, tzinfo=timezone.utc)
        if self.ctx.now - day > timedelta(days=10):
            raise NoReading("the prices are old")
        moves = [(rows[i][1] / rows[i - SPAN][1] - 1) * 100 for i in range(SPAN, len(rows))]
        return [self.signal(src, kind, Geo(place) if place else US, moves[-1], [r.provenance], at=day, unit="% over 5 days", attributes={"last": rows[-1][1], "in": unit}, **stats.z(moves[-1], moves[:-1], self.ctx.registry.baselines[kind]["floor"], 30))]

    def term(self, src):
        a, b = self.ctx.fetch.get(src["url"]), self.ctx.fetch.get(src["far_url"])
        near, far = ({datetime.strptime(x["DATE"], "%m/%d/%Y"): float(x["CLOSE"]) for x in csv.DictReader(io.StringIO(r.text))} for r in (a, b))
        days = sorted(set(near) & set(far))[-250:]
        if not days or self.ctx.now.replace(tzinfo=None) - days[-1] > timedelta(days=6):
            raise NoReading("the file is old")
        ratio = [near[d] / far[d] for d in days]
        return [self.signal(src, "volatility_term", US, ratio[-1], [a.provenance, b.provenance], at=days[-1].replace(hour=21, tzinfo=timezone.utc), unit="1 month / 3 months",
                            flags=("inverted",) if ratio[-1] > 1 else (), **stats.z(ratio[-1], ratio[:-1], .02, 60))]
