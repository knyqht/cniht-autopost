"""Official statements, taken apart: who, does what, says why, and on what basis. Always a claim to be tested, never evidence."""
import re
from datetime import datetime, timedelta, timezone

from ...collect import ACTION, ROUTINE, clip, plain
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


EXERCISE = re.compile(r"\b(exercises?|war ?games?|drills|manoeuvres|maneuvers)\b", re.I)
SORTS = [("nuclear", r"nuclear|steadfast noon"), ("missile defence", r"missile"), ("naval", r"naval|navy|maritime|carrier|warships?|submarine|at sea"), ("air", r"\bair\b|aircraft|jets?|air force"),
         ("cyber", r"cyber"), ("land", r"troops|army|land|brigade|battalion|armou?red")]
LASTS = re.compile(r"\b(\d{1,2}|two|three|four|six)[- ](day|week)s?\b", re.I)


class NarrativeClaims(Collector):
    name, version, family = "narrative_claims", "1.0", "claim"
    kinds = {"rss_official": "feed", "cia_page": "page", "exercise_announcement": "exercises"}

    def feed(self, src):
        r = self.ctx.fetch.get(src["url"])
        return self.claims(src, r, items(r.raw))

    def page(self, src):
        """A plain list of links with "Published September 11, 2026" under each. Only the title is read."""
        r = self.ctx.fetch.get(src["url"])
        rows = re.findall(r'<a [^>]*href="(/stories/story/[^"]+)"[^>]*>([\s\S]{1,600}?)</a>\s*<p[^>]*>\s*Published (\w+ \d{1,2}, 20\d\d)', r.text)
        return self.claims(src, r, [{"title": plain(t), "text": "", "link": "https://www.cia.gov" + u, "at": datetime.strptime(d, "%B %d, %Y").replace(tzinfo=timezone.utc)} for u, t, d in rows])

    def exercises(self, src):
        """Announced exercises of the last two weeks. An announcement is a claim; whether anyone trains there the aircraft and ship counts must show."""
        r = self.ctx.fetch.get(src["url"])
        got = items(r.raw)
        if not got or not any(x["at"] for x in got):
            raise NoReading("the feed is empty or changed")
        places, out = self.ctx.registry.collectors[self.name]["places"], []
        for x in got:
            if not x["at"] or not timedelta(0) <= self.ctx.now - x["at"] <= timedelta(days=14) or not EXERCISE.search(x["title"]):
                continue
            both = f"{x['title']}. {x['text']}"
            region = next((k for k, words in places.items() if re.search(rf"\b({'|'.join(words)})\b", both, re.I)), "Worldwide")
            long = LASTS.search(both)
            n = long and {"two": 2, "three": 3, "four": 4, "six": 6}.get(long[1].lower(), long[1])
            out.append(self.signal(src, "exercise_announcement", self.ctx.geo.region(region) if region in self.ctx.geo.regions else Geo(region), 1, [r.provenance], at=x["at"], unit="announcement",
                                   attributes={"claim_provenance": src["entity"], "title": clip(x["title"], 200), "link": x["link"], "type": next((k for k, p in SORTS if re.search(p, both, re.I)), "not said"),
                                               "duration_days": int(n) * (7 if long[2].lower() == "week" else 1) if long else None}))
        return out

    def claims(self, src, r, got):
        if not got:
            raise NoReading("the feed is empty or changed")
        if not any(x["at"] for x in got):  # else a new way of writing dates would look like officials who say nothing
            raise NoReading("no date could be read")
        about = re.compile(rf"\b({'|'.join(src['words'])})\b", re.I) if "words" in src else ACTION
        places = self.ctx.registry.collectors[self.name]["places"]
        out = []
        for x in got:
            if not x["at"] or not timedelta(0) <= self.ctx.now - x["at"] <= timedelta(hours=48) or not about.search(x["title"]) or ROUTINE.search(x["title"]):
                continue
            region = next((k for k, words in places.items() if re.search(rf"\b({'|'.join(words)})\b", x["title"] + " " + x["text"], re.I)), "Worldwide")
            geo = self.ctx.geo.region(region) if region in self.ctx.geo.regions else Geo(region)
            out.append(self.signal(src, "official_claim", geo, 1, [r.provenance], at=x["at"], unit="statement",
                                   attributes={"claim_provenance": src["entity"], "entity": src["entity"], "title": clip(x["title"], 200), "link": x["link"]} | take_apart(x["title"], x["text"])))
        return out
