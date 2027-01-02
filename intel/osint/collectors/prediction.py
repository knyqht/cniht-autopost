"""Moves on prediction markets: how fast the price moved, how much was traded, which side waits in the book.
A price is a hint that opinion shifted (`role: prior_shift`). It is never read as the chance or the time of an event."""
import json
import re
from collections import Counter, defaultdict

from .. import stats
from ..signal import Geo
from .base import Collector, NoReading

WINDOW = 6  # hours
NEAR = .05  # only orders this close to the middle price count


def velocity(points, now, z_floor=.5):
    """Points per hour over the last six hours, against the same market's own earlier six-hour moves. points: [(unix time, price 0 to 1)]"""
    pts = sorted(points)

    def at(t):
        """The last price at or before t, if it is not too old."""
        p = next((p for p in reversed(pts) if p[0] <= t), None)
        return p[1] if p and t - p[0] <= WINDOW * 3600 else None

    def move(t):
        a, b = at(t - WINDOW * 3600), at(t)
        return None if a is None or b is None else (b - a) * 100 / WINDOW
    v = move(now)
    if v is None:
        return None
    past = [m for i in range(1, 7 * 24 // WINDOW) if (m := move(now - i * WINDOW * 3600)) is not None]
    return {"observed_value": v} | stats.z(v, past, z_floor, 8)


def volume(hours, floor=50):
    """The last full hour against the hours before. hours: contracts traded, oldest first."""
    return None if not hours else {"observed_value": hours[-1]} | stats.z(hours[-1], hours[:-1], max(floor, .1 * max(stats.median(hours), 0)), 24)


def imbalance(bids, asks):
    """-1 all sellers to +1 all buyers, near the middle price. Levels are (price, size)."""
    if not bids or not asks:
        return None
    mid = (max(p for p, _ in bids) + min(p for p, _ in asks)) / 2
    b, a = sum(s for p, s in bids if mid - p <= NEAR + 1e-9), sum(s for p, s in asks if p - mid <= NEAR + 1e-9)
    return (b - a) / (a + b) if a + b else None


def actors(trades):
    """Share of the volume by the largest trader, and the share bought and sold again by the same one. trades: [(who, side, size)]. Names stay here."""
    by = defaultdict(Counter)
    for who, side, size in trades:
        by[who][side] += size
    total = sum(sum(c.values()) for c in by.values())
    if not total:
        return {}
    return {"top_actor_share": round(max(sum(c.values()) for c in by.values()) / total, 3),
            "round_trip_share": round(sum(2 * min(c["BUY"], c["SELL"]) for c in by.values()) / total, 3), "traders": len(by)}


class PredictionMarkets(Collector):
    name, version, family = "prediction_markets", "1.0", "market"
    kinds = {"polymarket": "polymarket", "kalshi": "kalshi"}

    def sort(self, title):
        """(event class, region) from the word lists in the registry, or None when the market is about something else."""
        c = self.ctx.registry.collectors[self.name]
        hit = lambda table: next((k for k, words in table.items() if re.search(rf"\b({'|'.join(words)})\b", title, re.I)), None)
        kind = hit(c["event_classes"])
        return (kind, hit(c["places"]) or "Worldwide") if kind else self.unmatched.append(title)

    def emit(self, src, title, points, hours, book, proofs, more, flags=()):
        kind, region = self.sort(title)
        geo = self.ctx.geo.region(region) if region in self.ctx.geo.regions else Geo(region)
        info = {"role": "prior_shift", "event_class": kind, "market": title} | more
        flags = (*flags, *(["single_actor"] if more.get("top_actor_share", 0) > .5 else []), *(["round_trips"] if more.get("round_trip_share", 0) > .4 else []))
        v, n, i = velocity(points, int(self.ctx.now.timestamp())), volume(hours), imbalance(*book)
        for what, unit, d in (("price_velocity", "points an hour", v), ("volume_hour", "contracts", n), ("book_imbalance", "-1 to 1", None if i is None else {"observed_value": i})):
            if d:
                d = dict(d)
                yield self.signal(src, what, geo, d.pop("observed_value"), proofs, unit=unit, attributes=info, flags=flags, complete=.5 if "single_actor" in flags else 1, **d)

    def each(self, src, found, read):
        """Largest markets first. One that cannot be read does not cost the others."""
        out, failed = [], 0
        for m in sorted(found, key=lambda m: -m[0])[:src["most_markets"]]:
            try:
                out += read(m)
            except Exception:
                failed += 1
        if failed and not out:
            raise NoReading(f"{failed} markets could not be read")
        return out + list(self.together(src, out))

    def together(self, src, out):
        """One number per region over all its markets: the price moves weighed by what was traded. No market is named in it."""
        sets, vol = defaultdict(list), {(s.geo.region, s.attributes["market"]): s.observed_value for s in out if s.signal_type == "volume_hour"}
        for s in out:
            if s.signal_type == "price_velocity":
                sets[s.geo].append((s, max(vol.get((s.geo.region, s.attributes["market"]), 0), 1)))
        for geo, xs in sets.items():
            yield self.signal(src, "aggregate_prior", geo, sum(s.observed_value * w for s, w in xs) / sum(w for _, w in xs), {p: None for s, _ in xs for p in s.provenance},
                              unit="points an hour", complete=min(1, len(xs) / 3), flags=tuple(sorted({f for s, _ in xs for f in s.flags})),
                              attributes={"role": "prior_shift", "markets": len(xs), "event_classes": sorted({s.attributes["event_class"] for s, _ in xs})})

    def polymarket(self, src):
        get, now = self.ctx.fetch.get, int(self.ctx.now.timestamp())
        ev = get(src["url"] + "/events", {"tag_slug": src["tag"], "closed": "false", "limit": 100, "order": "volume24hr", "ascending": "false"})
        found = [(float(m.get("volume24hr") or 0), m) for e in ev.json() for m in e.get("markets") or [] if not m.get("closed") and self.sort(m.get("question") or "")]

        def read(x):
            m = x[1]
            ids = m["positionIds"] if m.get("version") == "v2" else m["clobTokenIds"]
            yes = (json.loads(ids) if isinstance(ids, str) else ids)[0]
            points, cursor, proofs = [], None, [ev.provenance]
            for _ in range(6):
                h = get(src["data_url"] + "/v2/prices-history", {"token_id": yes, "start": now - 7 * 86400, "end": now, "bucket_seconds": 1800, "cursor": cursor})
                proofs.append(h.provenance)
                points += [(p["timestamp"], p["price"]) for p in h.json()["data"]]
                cursor = (h.json().get("pagination") or {}).get("next_cursor")
                if not cursor:
                    break
            tr, bk = get(src["data_url"] + "/v2/trades", {"condition": m["conditionId"], "limit": 1000}), get(src["book_url"] + "/book", {"token_id": yes})
            rows, b = tr.json()["data"], bk.json()
            who = actors([(t["proxy_wallet"], t["side"].upper(), float(t["size"])) for t in rows if t["timestamp"] > now - 86400])
            hours = []
            if rows:  # the newest 1000 trades: only whole hours inside them count, an hour without a trade is a true 0
                first = min(t["timestamp"] for t in rows)
                whole = min(int((now - first) // 3600), 168)
                size = Counter()
                for t in rows:
                    size[int((now - t["timestamp"]) // 3600)] += float(t["size"])
                hours = [size[i] for i in range(whole - 1, -1, -1)]
            book = [[(float(o["price"]), float(o["size"])) for o in b[side]] for side in ("bids", "asks")]
            return list(self.emit(src, m["question"], points, hours, book, [*proofs, tr.provenance, bk.provenance], who))
        return self.each(src, found, read)

    def kalshi(self, src):
        get, now, found, proofs, cursor = self.ctx.fetch.get, int(self.ctx.now.timestamp()), [], [], None
        for _ in range(src["pages"]):
            ev = get(src["url"] + "/events", {"status": "open", "with_nested_markets": "true", "limit": 200, "cursor": cursor})
            proofs.append(ev.provenance)
            for e in ev.json()["events"]:
                for m in e.get("markets") or []:
                    title = f"{e['title']} {m.get('yes_sub_title') or ''}".strip()
                    if self.sort(title):
                        found.append((float(m.get("volume_fp") or 0), e["series_ticker"], m["ticker"], title))
            cursor = ev.json().get("cursor")
            if not cursor:
                break

        def read(x):
            _, series, ticker, title = x
            c = get(f"{src['url']}/series/{series}/markets/{ticker}/candlesticks", {"start_ts": now - 7 * 86400, "end_ts": now, "period_interval": 60})
            o = get(f"{src['url']}/markets/{ticker}/orderbook")
            points, hours = [], []
            for k in c.json()["candlesticks"]:
                close = (k.get("price") or {}).get("close_dollars")
                if close is None:  # nobody traded in that hour: the middle of the quotes
                    close = (float(k["yes_bid"]["close_dollars"]) + float(k["yes_ask"]["close_dollars"])) / 2
                points.append((k["end_period_ts"], float(close)))
                hours.append(float(k["volume_fp"]))
            b = o.json()["orderbook_fp"]  # two lists of buyers; someone who bids p for No offers Yes at 1 - p
            book = [(float(p), float(n)) for p, n in b.get("yes_dollars") or []], [(1 - float(p), float(n)) for p, n in b.get("no_dollars") or []]
            return list(self.emit(src, title, points, hours, book, [*proofs, c.provenance, o.provenance], {}, ("actor_unknown",)))
        return self.each(src, found, read)
