"""Entities: one name per actor and per place, and the edges that connect them.

Canonical ids come from a closed alias table (entities.toml). resolve() never invents an entity: a name it does
not know stays unknown (law 5). Public states and named units only (law 9) — no individual, call sign, MMSI or
wallet can be in the table, and the loader refuses a row that looks like one.

Edges, with the same 14-day half-life the episode table uses:
    co_occurred_with   two entities in one event
    opposed_to         an event names them as actor and target
Stored append-only (data/osint/entities.jsonl, data/osint/edges.jsonl). Not a graph database.
"""
import json
import re
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

from .gate import SHAPES

HALF = timedelta(days=14)
FORBIDDEN = re.compile(r"(?i:0x[0-9a-f]{6,})|\b\d{9}\b|\b(?i:(?=[0-9a-f]*\d)[0-9a-f]{6,})\b|(?i:\bmmsi\b)|\b[A-Z]{1,3}-?\d{2,4}\b")  # beside the shapes of gate.py


def when(t):
    return t if isinstance(t, datetime) else datetime.fromisoformat(str(t).replace("Z", "+00:00"))


def norm(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def clean(row):
    """Refuse a table row that carries an identity (law 9) or a kind that is not allowed."""
    blob = " ".join([row.get("name", ""), *row.get("alias", ())])
    if FORBIDDEN.search(blob) or SHAPES.search(blob):
        raise ValueError("an identity is not an entity")
    if row.get("kind") not in ("actor", "place"):
        raise ValueError("kind must be actor or place")
    return row


def table(path=None):
    raw = tomllib.loads(Path(path or Path(__file__).with_name("entities.toml")).read_text("utf8")).get("entity", {})
    return {k: clean(v) for k, v in raw.items()}


def resolve(name, tab=None):
    """The canonical id of a name, or None. It never invents an entity."""
    tab = tab if tab is not None else table()
    n = norm(name)
    if not n:
        return None
    for cid, row in tab.items():
        if n in {norm(a) for a in [row.get("name", ""), *row.get("alias", ())]}:
            return cid
    return None


def edges(events, now, tab=None):
    """Edges from events ([{"at", "actor", "target"}]), deduplicated, oldest first."""
    tab = tab if tab is not None else table()
    seen, out = set(), []
    for e in events:
        a, t = resolve(e.get("actor"), tab), resolve(e.get("target"), tab)
        if a and t and a != t:
            rows = [("opposed_to", a, t)]
        else:
            rows = []
        pair = sorted({x for x in (a, t) if x})
        rows += [("co_occurred_with", x, y) for i, x in enumerate(pair) for y in pair[i + 1:]]
        for edge, x, y in rows:
            k = (edge, x, y, when(e["at"]).date().isoformat())
            if k not in seen:
                seen.add(k)
                out.append({"at": when(e["at"]).isoformat(timespec="minutes"), "edge": edge, "a": x, "b": y,
                            "half_life_days": HALF.days})
    return sorted(out, key=lambda r: r["at"])


def decay(edge, now):
    """How much an edge still counts: halves every HALF. The same rule as the episode table."""
    age = max(timedelta(0), when(now) - when(edge["at"]))
    return round(0.5 ** (age.total_seconds() / HALF.total_seconds()), 3)


def append(rows, path):
    """Append-only: entities and edges are never rewritten, as the readings are never rewritten."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
