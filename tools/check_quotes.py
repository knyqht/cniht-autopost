"""Check data/quotes.json before anything new is pushed.

  python tools/check_quotes.py [--books FOLDER]   every quote, word for word, against the book it comes from
  python tools/check_quotes.py --left             how many quotes have not been posted yet
  python tools/check_quotes.py --find "words"     where those words stand in the books

The books are plain texts from Project Gutenberg, named by their number (205.txt is Walden). They are kept outside git.
Ends with an error if any quote is not in its book, is there twice, or names a scene that doesn't exist.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
BOOKS = ROOT.parent / "cniht-files" / "books"

# (author, how the "work" field starts) -> (translator as credited, Gutenberg numbers). Only these editions are allowed:
# all were published before 1929.
SOURCES = {
    ("Marcus Aurelius", "Meditations"): ("George Long", [15877]),
    ("Epictetus", "Enchiridion"): ("T. W. Higginson", [45109]),
    ("Epictetus", "Discourses"): ("George Long", [10661]),
    ("Henry David Thoreau", "Walden"): ("", [205]),
    ("Henry David Thoreau", "Civil Disobedience"): ("", [71]),
    ("Henry David Thoreau", "Walking"): ("", [1022]),
    ("Henry David Thoreau", "A Week on the Concord"): ("", [4232]),
    ("Ralph Waldo Emerson", "Nature"): ("", [29433, 2945]),
    ("Ralph Waldo Emerson", "The Conduct of Life"): ("", [39827]),
    ("Ralph Waldo Emerson", ""): ("", [2944, 2945]),  # the essays, each named by its title
    ("Lao Tzu", "Tao Te Ching"): ("James Legge", [216]),
    ("Friedrich Nietzsche", "Thus Spake Zarathustra"): ("Thomas Common", [1998]),
    ("Friedrich Nietzsche", "Beyond Good and Evil"): ("Helen Zimmern", [4363]),
    ("Friedrich Nietzsche", "Twilight of the Idols"): ("Anthony M. Ludovici", [52263]),
    ("Friedrich Nietzsche", "The Joyful Wisdom"): ("Thomas Common", [52881]),
    ("Friedrich Nietzsche", "The Dawn of Day"): ("J. M. Kennedy", [39955]),
    ("Friedrich Nietzsche", "Human, All Too Human"): ("Helen Zimmern", [51935]),
    ("Arthur Schopenhauer", "Counsels and Maxims"): ("T. Bailey Saunders", [10715]),
    ("Arthur Schopenhauer", "The Wisdom of Life"): ("T. Bailey Saunders", [10741]),
    ("Arthur Schopenhauer", "Studies in Pessimism"): ("T. Bailey Saunders", [10732]),
    ("Blaise Pascal", "Pensées"): ("W. F. Trotter", [18269]),
    ("Boethius", "The Consolation of Philosophy"): ("H. R. James", [14328]),
    ("Plato", "Apology"): ("Benjamin Jowett", [1656]),
    ("Plato", "The Republic"): ("Benjamin Jowett", [1497]),
    ("Plato", "Phaedo"): ("Benjamin Jowett", [1658]),
    ("Plato", "Symposium"): ("Benjamin Jowett", [1600]),
    ("Confucius", "Analects"): ("James Legge", [3330]),
    ("The Buddha", "Dhammapada"): ("F. Max Müller", [2017]),
    ("Søren Kierkegaard", ""): ("L. M. Hollander", [60333]),
    ("Kahlil Gibran", "The Prophet"): ("", [58585]),
}
# Seneca's letters (Gummere, 1917) are not on Gutenberg: the ones already in the list stay, new ones can't be checked.
NO_BOOK = {f"sen-{n:02d}" for n in range(1, 14)}
MOODS = {"golden", "dawn", "sunset", "autumn", "overcast", "dusk", "night"}
SHORT, LONG = 20, 185


def words(s: str) -> list[str]:
    s = re.sub(r"\[\w{1,4}\]|_", "", s.replace("’", "'").replace("‘", "'"))
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", s.lower())


@lru_cache
def book(folder: Path, n: int) -> tuple[str, list[str]]:
    p = folder / f"{n}.txt"
    if not p.exists():
        raise SystemExit(f"book {n} is missing from {folder}: https://www.gutenberg.org/ebooks/{n}")
    raw = p.read_text("utf8", errors="replace")
    a, b = raw.find("*** START OF"), raw.find("*** END OF")
    w = words(raw[a if a > 0 else 0:b if b > 0 else None])
    return " " + " ".join(w) + " ", w


def source(q: dict):
    best = [k for k in SOURCES if k[0] == q["author"] and q["work"].startswith(k[1])]
    return SOURCES[max(best, key=lambda k: len(k[1]))] if best else None


def nearest(folder: Path, ns: list[int], w: list[str]) -> str:
    """The passage in the book most like these words, to correct a quote from."""
    top = (0.0, "")
    for n in ns:
        bw = book(folder, n)[1]
        want = set(w)
        hits = [x in want for x in bw]
        size, run = len(w) + 4, 0
        cand = []
        for i, h in enumerate(hits):
            run += h - (hits[i - size] if i >= size else 0)
            cand.append((run, i))
        for _, i in sorted(cand, reverse=True)[:40]:
            seg = bw[max(i - size - 3, 0):i + 4]
            r = SequenceMatcher(None, seg, w, autojunk=False).ratio()
            if r > top[0]:
                top = (r, " ".join(seg))
    return f"{top[0]:.0%} like: {top[1]}"


def check(folder: Path) -> int:
    from autopost.render2d import KNIGHT, SCENERY, WORLD_ODDS
    quotes = json.loads((ROOT / "data" / "quotes.json").read_text("utf8"))
    bad, ids, seen, compared = [], set(), {}, 0
    for q in quotes:
        i, w = q.get("id", "?"), words(q.get("text", ""))
        say = lambda m, i=i: bad.append(f"{i}: {m}")  # noqa: E731
        if i in ids:
            say("this id is used twice")
        ids.add(i)
        if not all(k in q for k in ("text", "author", "work", "translator", "moods", "knight")) or not q["moods"] or not q["knight"]:
            say("something is missing (text, author, work, translator, moods, knight)")
            continue
        for name, got, known in (("mood", q["moods"], MOODS), ("knight scene", q["knight"], set(KNIGHT)),
                                 ("world", q.get("worlds", []), set(WORLD_ODDS) | {"land"})):
            if set(got) - known:
                say(f"unknown {name}: {sorted(set(got) - known)}")
        if not SHORT <= len(q["text"]) <= LONG:
            say(f"{len(q['text'])} characters; it should be {SHORT} to {LONG}")
        flat = " ".join(w)
        for other, o in seen.items():
            if flat in o or o in flat or (abs(len(o) - len(flat)) < 40 and SequenceMatcher(None, o, flat).ratio() > 0.85):
                say(f"the same words as {other}")
        seen[i] = flat
        src = source(q)
        if src is None:
            if i not in NO_BOOK:
                say(f"no allowed edition for {q['author']}, {q['work']}")
            continue
        if q["translator"] != src[0]:
            say(f"translator should be {src[0]!r}")
        compared += 1
        parts = [words(p) for p in re.split(r"\.\.\.|…", q["text"]) if words(p)]
        if not any(all(f" {' '.join(p)} " in book(folder, n)[0] for p in parts) for n in src[1]):
            say(f"not word for word in the book. {q['text']}\n      {nearest(folder, src[1], w)}")
    print("\n".join(bad))
    print(f"{len(quotes)} quotes, {compared} compared with their books, {len(bad)} problems")
    return 1 if bad else 0


def left() -> int:
    quotes = json.loads((ROOT / "data" / "quotes.json").read_text("utf8"))
    used = set(json.loads((ROOT / "state.json").read_text("utf8"))["used"])
    return sum(q["id"] not in used for q in quotes)


def main():
    sys.stdout.reconfigure(encoding="utf8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--books", type=Path, default=BOOKS)
    ap.add_argument("--left", action="store_true")
    ap.add_argument("--find")
    a = ap.parse_args()
    if a.left:
        print(left())
    elif a.find:
        for p in sorted(a.books.glob("*.txt")):
            text, want = book(a.books, int(p.stem))[0], " ".join(words(a.find))
            for m in list(re.finditer(re.escape(want), text))[:3]:
                print(f"{p.stem}: ...{text[max(m.start() - 160, 0):m.end() + 200]}...")
    else:
        sys.exit(check(a.books))


if __name__ == "__main__":
    main()
