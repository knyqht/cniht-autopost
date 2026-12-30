"""Daily signal check reel, built only from recorded readings: python -m intel.post_daily"""
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import analyse, design as D, pieces as P

WORD = {"up": "UP", "down": "DOWN", "normal": "NORMAL", "learning": "LEARNING", "no reading": "NO READING"}


def headline(res):
    moved = [r for r in res if r["state"] in ("up", "down")]
    if not analyse.ready(res):
        return "Still learning what normal looks like."
    if not moved:
        return "Nothing unusual in the signals today."
    r = max(moved, key=lambda r: abs(r["z"]))
    return f"{r['label']}: {'above' if r['state'] == 'up' else 'below'} normal."


def build(recs, res, now, out: Path, handle):
    """The headline, the board, and the last 14 days of the two signals furthest from normal."""
    out.mkdir(parents=True, exist_ok=True)
    S, et = P.Size(True), now.astimezone(ZoneInfo("America/New_York"))
    stamp = f"{et:%d %B %Y, %I:%M %p} ET".replace(", 0", ", ").lstrip("0")
    head, src = headline(res), "Sources in caption"
    keep = sorted(res, key=lambda r: (r["state"] not in ("up", "down"), r["value"] is None))[:11]  # what fits: moved signals first, silent ones last
    rows = []
    for r in (r for r in res if any(r is k for k in keep)):
        v = "" if r["value"] is None else f"{P.num(r['value'])} {r['unit']}"
        v += "" if r["normal"] is None else f", normal {P.num(r['normal'])}"
        rows.append((r["label"], v or "not enough fresh data", WORD[r["state"]], r["state"]))
    pages = [P.cover(S, src, handle, "DAILY SIGNAL CHECK", head, stamp), P.board(S, src, handle, "THE BOARD", rows)]
    for r in sorted((r for r in res if r["state"] in ("up", "down")), key=lambda r: -abs(r["z"]))[:2]:
        s = [(t, v) for t, v in analyse.series(recs, r["key"]) if now - t < timedelta(days=14)]
        if len(s) >= 12:
            pages.append(P.chart(S, src, handle, "THE LAST 14 DAYS", r["label"], s, r["normal"], "now", "Gaps are times without a reading.", et.tzinfo))
    P.reel(out, pages, S)
    cap = (f"Daily signal check, {stamp}.\n\n{head}\n\nUnusual is not a prediction, and one signal alone proves nothing. "
           "Aircraft and ship figures are regional counts. Coverage has gaps, and most military drones do not broadcast. "
           "No reading means too little fresh data, not that it was quiet.\n\n"
           "Sources: Pentagon Pizza Alert (Google crowd data), adsb.lol (ODbL), Fintraffic / digitraffic.fi (CC BY 4.0), GDELT Project, US State Department.\n\nSend this to someone who follows the news closely.\n\n"
           "#osint #geopolitics #defense #worldnews #dataanalysis")
    (out / "caption.txt").write_text(cap, "utf8")


if __name__ == "__main__":
    recs = analyse.load()
    now = datetime.fromisoformat(recs[-1]["at"])
    res = analyse.judge(recs, now)
    print("ready to post:", analyse.ready(res), "|", headline(res))
    build(recs, res, now, D.ROOT / "previews" / "daily", "@cniht")
