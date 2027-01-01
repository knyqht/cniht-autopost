"""Airspace closures, warnings to ships, and local news in its own language. Counts of notices, not their reasons."""
import re
from collections import Counter
from datetime import timedelta

from ..net import FetchError
from ..signal import Geo
from .base import Collector, NoReading
from .feeds import items
from .language import Translator, detect

HAZARD = re.compile(r"\b(missile|rocket|gunnery|firing|live fire|hazardous operations|space debris|naval exercise|military exercise|mines?|unexploded)\b", re.I)
ARMED = re.compile(r"\b(troops?|convoys?|missiles?|air ?strikes?|explosions?|mobili[sz]\w+|airspace|air defen[cs]e|evacuat\w+|warships?|fighter jets?|sirens?)\b", re.I)


class LocalMediaNotams(Collector):
    name, version, family = "local_media_notams", "1.0", "notice"
    kinds = {"faa_tfr": "flights", "nga_navarea": "seas", "rss_local": "media"}

    def flights(self, src):
        r = self.ctx.fetch.get(src["url"])
        rows = r.json()
        if not rows:
            raise NoReading("empty list")
        safe = [x for x in rows if x["type"] in ("SECURITY", "SPECIAL")]
        dc = [x for x in safe if x.get("state") == "DC" or re.search(r"washington,? d|pentagon|arlington, va", x["description"], re.I)]
        new = lambda xs: sum(x.get("is_new") == "Y" for x in xs)
        return [self.signal(src, "security_closures", geo, len(xs), [r.provenance], unit="in force", attributes={"new": new(xs), "of_all": len(rows)})
                for geo, xs in ((self.ctx.geo.region("Washington DC"), dc), (Geo("United States"), safe))]

    def seas(self, src):
        r = self.ctx.fetch.get(src["url"])
        d = r.json()
        rows = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
        if not rows:
            raise NoReading("empty list")
        n = Counter(str(x["navArea"]) for x in rows if HAZARD.search(x["text"]))
        return [self.signal(src, "hazard_warnings", Geo(name), n[code], [r.provenance], unit="in force") for code, name in src["areas"].items()]

    def media(self, src):
        """How many new items of one local feed speak of armed force. Text that could not be translated is counted as unread, not as quiet."""
        r, tr = self.ctx.fetch.get(src["url"]), Translator(self.ctx)
        new = [x for x in items(r.raw) if x["at"] and timedelta(0) <= self.ctx.now - x["at"] <= timedelta(hours=12)][:src.get("most_items", 30)]
        if not new:
            raise NoReading("nothing new in the feed")
        hits, unread, langs, proofs = 0, 0, Counter(), [r.provenance]
        for x in new:
            text, lang = x["title"], detect(x["title"])
            lang = src.get("language", "und") if lang == "und" else lang
            langs[lang] += 1
            if lang != "en":
                try:
                    text, proof = tr.english(text, lang)
                except (FetchError, KeyError, TypeError):
                    text = proof = None
                if text is None:
                    unread += 1
                    continue
                proofs.append(proof)
            hits += bool(ARMED.search(text))
        if unread == len(new):
            raise NoReading("no translation")
        return [self.signal(src, "local_reports", self.ctx.geo.region(src["region"]), hits, proofs, (len(new) - unread) / len(new) * (1 if set(langs) == {"en"} else .8), unit="items in 12 h",
                            flags=("machine_translated",) if len(proofs) > 1 else (), attributes={"items": len(new), "unread": unread, "languages": dict(langs)})]
