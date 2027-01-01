"""Official statements, taken apart: who, does what, says why, and on what basis. Always a claim to be tested, never evidence."""
import re
from datetime import timedelta

from ...collect import ACTION, ROUTINE, clip
from ..signal import Geo
from .base import Collector, NoReading
from .feeds import items

# What a statement gives as its reason. Words are taken from the text itself, never filled in.
OBJECTIVE = re.compile(r"\b(?:in order to|so as to|aimed at|intended to|designed to|for the purpose of|in response to|in retaliation for|to (?=(?:deter|protect|defend|degrade|destroy|"
                       r"disrupt|prevent|restore|ensure|support|counter|send a message|secure|eliminate|dismantle|stop)\b))\s*([^.;]{8,160})", re.I)
BASIS = [("imagery released", r"(satellite|drone|aerial) (image|imagery|photo|video|footage)|imagery shows"), ("intelligence cited", r"intelligence (shows|indicates|suggests|reports?|assess\w*|community)|according to intelligence"),
         ("third party cited", r"according to (the )?(UN|United Nations|IAEA|independent|international)"), ("document cited", r"(court|indictment|report|documents?) (shows?|found|published)")]


def take_apart(title, text):
    both = f"{title}. {text}"
    why, act = OBJECTIVE.search(both), ACTION.search(title)
    return {"action": act[0].lower() if act else None, "stated_objective": clip(why[1].strip(), 160) if why else None,
            "evidentiary_basis": next((k for k, p in BASIS if re.search(p, both, re.I)), "none given")}


class NarrativeClaims(Collector):
    name, version, family = "narrative_claims", "1.0", "claim"
    kinds = {"rss_official": "feed"}

    def feed(self, src):
        r = self.ctx.fetch.get(src["url"])
        got = items(r.raw)
        if not got:
            raise NoReading("the feed is empty or changed")
        places = self.ctx.registry.collectors[self.name]["places"]
        out = []
        for x in got:
            if not x["at"] or not timedelta(0) <= self.ctx.now - x["at"] <= timedelta(hours=48) or not ACTION.search(x["title"]) or ROUTINE.search(x["title"]):
                continue
            region = next((k for k, words in places.items() if re.search(rf"\b({'|'.join(words)})\b", x["title"] + " " + x["text"], re.I)), "Worldwide")
            geo = self.ctx.geo.region(region) if region in self.ctx.geo.regions else Geo(region)
            out.append(self.signal(src, "official_claim", geo, 1, [r.provenance], at=x["at"], unit="statement",
                                   attributes={"claim_provenance": src["entity"], "entity": src["entity"], "title": clip(x["title"], 200), "link": x["link"]} | take_apart(x["title"], x["text"])))
        return out
