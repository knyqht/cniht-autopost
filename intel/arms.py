"""US arms sales put before Congress: who buys what, and for how much. From the Defense Department's notices in the Federal Register, kept in data/studies/arms.json.

The notices are printed in batches, weeks or months after Congress was told, so a piece always names the day of the report. An amount is the most a sale may
cost, not a signed contract. Notices that only upgrade an older sale give no amount and are left out.
"""
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from .collect import ROOT, get

FILE = ROOT / "data" / "studies" / "arms.json"
API = "https://www.federalregister.gov/api/v1/documents.json"
REGION = {"the Gulf": "Saudi Arabia|Kuwait|United Arab Emirates|Qatar|Bahrain|Oman", "Israel": "Israel", "East Asia": "South Korea|Japan|Taiwan|Philippines|Singapore|Vietnam|Australia|New Zealand",
          "Europe": "Ukraine|Poland|Germany|Denmark|Norway|Netherlands|United Kingdom|Italy|Belgium|Spain|Greece|Sweden|Romania|France|Bulgaria|Lithuania|Latvia|Estonia|Finland|Austria|Slovakia|Czech.*|Ireland|Bosnia.*|Türkiye|Georgia|NATO.*|Portugal|Hungary|Croatia|Slovenia|Switzerland"}
KIND = {"air defence": r"patriot|discrimination radar|long range radar|integrated battle command|PAC-3|THAAD|NASAMS|air (and missile )?defen[cs]e|stinger|counter[- ](unmanned|drone|uas)|c-s?uas|anti-drone|drone defeat|standard missile|SM-\d|aegis|hawk (phase|missile)|IBCS|LTAMDS|low(er)?[- ]tier|ESSM|sea sparrow|early warning",
        "aircraft": r"F-35|F-1[56]|F/A-18|F-22|aircraft(?! (carrier|munition))|P-8|C-130|C-17|KC-|E-7|E-2D|helicopter|apache|black ?hawk|AH-|UH-|CH-|MH-|MQ-9|osprey",
        "missiles and bombs": r"missile|precision kill weapon|projectile|excalibur|JASSM|JDAM|bomb|munition|hellfire|HIMARS|GMLRS|ATACMS|tomahawk|javelin|TOW|AMRAAM|AIM-|GBU|rocket|torpedo|ammunition|warhead|fuze|artillery"}


def buyer(t):
    t = re.sub(r"\s+", " ", t.replace("[uuml]", "ü")).split(" [[Page")[0].split(" Major Defense")[0].strip(" .,")
    t = re.sub(r"^(the )?(Government|Kingdom|Republic|State|Sultanate|Hashemite Kingdom|Arab Republic) of (the )?", "", t, flags=re.I)
    return {"Korea": "South Korea"}.get(t, "Taiwan" if "Taipei" in t else "NATO group" if t.startswith("NATO") else t)


def parse(text):
    """One notice, or None when it is a correction, an upgrade without an amount, or cannot be read with certainty."""
    text = re.sub(r"\(U\) ?", "", text)  # "unclassified", in front of every paragraph of some notices
    f = lambda k, how=0: m[1].strip() if (m := re.search(k, text, how)) else ""
    if re.search(r"^ACTION: .*correction|^\s*Correction\s*$", text, re.M | re.I):
        return None
    who, day = f(r"Purchaser:?\s*([\s\S]*?)\n\s*\(ii\)"), re.search(r"Date Report Delivered to Congress:?\s*(?:([A-Z][a-z]+) (\d+),|(\d+) ([A-Z][a-z]+)) (\d{4})", text)
    what = re.sub(r"\s+", " ", f(r"POLICY JUSTIFICATION\s+([\s\S]*?)\n\s{4}(?=The |This |As |It |On )"))
    who = who or what.split("--")[0]
    usd = re.match(r"\$ ?([\d.,]+) ?(billion|million)?", f(r"TOTAL[ .]*\s*\\?\d?\\?\s*(\$ ?[\d.,]+ ?(?:billion|million)?)", re.I))
    if not (who and day and usd and what) or len(who) > 260:
        return None
    n = float(usd[1].replace(",", "").rstrip(".")) * {"billion": 1e9, "million": 1e6}.get(usd[2], 1)
    if n < 1e5:
        return None
    return {"no": f(r"Transmittal No\. ([\w-]+)"), "day": f"{datetime.strptime(f'{day[1] or day[4]} {day[2] or day[3]} {day[5]}', '%B %d %Y'):%Y-%m-%d}", "buyer": buyer(who), "usd": round(n), "what": what.split("--", 1)[-1][:110],
            **({"waived": True} if re.search(r"emergency exists", text, re.I) else {})}


def load():
    return json.loads(FILE.read_text("utf8"))


def update(s):
    """Add the notices printed since the last look. Returns the new rows."""
    since = date.fromisoformat(s["until"]) - timedelta(days=7)
    r = get(API, **{"per_page": 100, "order": "newest", "conditions[term]": '"arms sales notification"', "conditions[publication_date][gte]": f"{since}",
                    "fields[]": ["title", "publication_date", "raw_text_url", "document_number"]}).json()
    known = {x["doc"] for x in s["rows"]} | set(s["skipped"])
    todo = [x for x in r.get("results", []) if x["title"].startswith("Arms Sales") and x["document_number"] not in known]
    with ThreadPoolExecutor(4) as ex:
        texts = list(ex.map(lambda x: re.sub("<[^>]+>", "", get(x["raw_text_url"]).text), todo[:60]))
    new = []
    for x, t in zip(todo, texts):
        if row := parse(t):
            new.append(row | {"doc": x["document_number"]})
        else:
            s["skipped"].append(x["document_number"])
    if new:
        s["rows"] = sorted(s["rows"] + new, key=lambda x: (x["day"], x["no"]))
    if todo and len(todo) <= 60:
        s["until"] = max(x["publication_date"] for x in todo)
    return new


def save(s):
    head = {k: v for k, v in s.items() if k != "rows"}
    rows = ",\n  ".join(json.dumps(r, ensure_ascii=False) for r in s["rows"])
    FILE.write_text(json.dumps(head, indent=1, ensure_ascii=False)[:-2] + f',\n "rows": [\n  {rows}\n ]\n}}\n', "utf8", newline="\n")


def region(name):
    return next((k for k, v in REGION.items() if re.fullmatch(v, name)), "elsewhere")


def kind(what):
    return next((k for k, v in KIND.items() if re.search(v, what, re.I)), "support and other")


def total(rows, by):
    out = defaultdict(int)
    for r in rows:
        out[by(r)] += r["usd"]
    return dict(sorted(out.items(), key=lambda x: -x[1]))
