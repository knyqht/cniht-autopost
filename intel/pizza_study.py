"""Save the pizza tracker's published spike list as a small dataset: python -m intel.pizza_study"""
import json
import re

from .collect import ROOT, get, page_text

URL = "https://pentagonpizzaalert.com/history"
OUT = ROOT / "data" / "studies" / "pizza_index.json"


def fetch():
    t = page_text(get(URL).content.decode("utf8"))
    rows = re.findall(r"((?:January|February|March|April|May|June|July|August|September|October|November|December) \d+, "
                      r"\d{4}) \| (\w{3}) \| ([\d:–]+) \| ([\w ]+?) \| (\d+) \| ([\d.]+) \| ([\d.]+) \| σ", t)
    ep = [{"date": a, "day": b, "time": c, "hour": int(c[:2]), "peak": int(e), "normal": float(f), "sigma": float(g)}
          for a, b, c, _, e, f, g in rows]
    stated = int(re.search(r"Notable episodes \| (\d+)", t)[1])
    if len(ep) != stated:
        raise ValueError(f"page says {stated} episodes but lists {len(ep)}")
    return {"url": URL, "episodes": ep, "midday": sum(10 <= x["hour"] < 15 for x in ep),
            "days": int(re.search(r"Days \| (\d+)", t)[1]), "readings": re.search(r"Readings \| ([\d,]+)", t)[1]}


if __name__ == "__main__":
    d = fetch()
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False), "utf8")
    print(len(d["episodes"]), d["midday"], d["days"], d["readings"])
