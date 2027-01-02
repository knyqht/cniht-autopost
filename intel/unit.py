"""The analysis unit: the pieces the robot makes from its own research. Rules: intel/ROBOT.md.

outlook  a forecast with its basis, scored later          assess   a judgement on a lead about the Pentagon, the CIA or another service
signs    what was seen before US strikes, as it stands    study    a pattern in past cases
arms     who was offered US arms, and what it adds up to  fleet    where the US carriers moved this week          score    how good the forecasts were
Each maker fills a folder with reel.mp4 and caption.txt and returns a key for the state file, or raises Skip when it has nothing new to say.
"""
import re
from datetime import datetime, timedelta, timezone
from functools import partial

from . import analyse, arms, blocked, brain, brief as B, calls, forecast, leads, pieces as P, scene, watch

KINDS = {"intelligence": "INTELLIGENCE", "record": "OFFICIAL RECORD", "sensor": "OWN COUNT", "research": "RESEARCH", "case": "PAST CASES", "claim": "SAID IN PUBLIC"}
SENT = {"tankers": "Refuelling planes gather", "carrier": "An aircraft carrier is sent", "staff": "Embassy staff leave", "airspace": "A US flight warning"}
CAME = {"tankers": "refuelling planes gathered", "carrier": "an aircraft carrier was sent", "staff": "embassy staff left", "airspace": "a US flight warning came"}
ON = "on a foreign government"  # first strikes only: attacks on armed groups and later rounds of a war are not in the table
IN = "Sources in caption"
SENDS = "Send this to someone who follows defence and intelligence. Add what you know in the comments."
when = datetime.fromisoformat


class Skip(Exception):
    pass


def named(c):
    return c.replace("-", " ").title()


def day(d, year=True):
    d = when(d) if isinstance(d, str) else d
    return f"{d.day} {d:%B %Y}" if year else f"{d.day} {d:%B}"


def join(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def up(t):
    return t[:1].upper() + t[1:]


def low(t):
    return t if t[1:2].isupper() else t[:1].lower() + t[1:]


def plural(n, one):
    return f"{n} {one}{'s' * (n != 1)}"


def write(folder, pages, S, head, body, sources, tags="pentagon"):
    P.reel(folder, pages, S)
    end = f"\n\n{SENDS}\n\n#osint #geopolitics #intelligence #defense #{tags.replace('-', '')}"
    src = "\n\nSources: " + "\n".join(dict.fromkeys(sources))
    room = 2150 - len(head) - len(end) - len(src)
    (folder / "caption.txt").write_text(f"{head}\n\n{body if len(body) <= room else body[:room].rsplit('. ', 1)[0] + '.'}{src}{end}", "utf8")


def used(state, start, days, now):
    """Whether a piece whose name starts like this went out in the last days, as a normal piece or as an alert."""
    return any(n.removeprefix("alert-").startswith(start) and now - when(p["at"]) < timedelta(days=days) for n, p in state["posted"].items())


def credits(cases):
    return dict.fromkeys(by for c in cases for by, _ in c["src"])


# ---- past cases

def newest(s, n=4):
    """The last strikes for which the signs beforehand were looked up."""
    return [c for c in s["cases"] if c.get("signs")][-n:]


def columns(cases):
    return [(c["country"], f"{when(c['day']):%b %Y}") for c in cases]


def before(S, handle, cases):
    rows = [(SENT[k], B.SHOW[k], [bool(c["signs"].get(k)) for c in cases]) for k in SENT]
    rows.sort(key=lambda r: -sum(r[2]))
    always = [CAME[k] for k in SENT if all(c["signs"].get(k) for c in cases)]
    head = up(join(always)) + f" before all {len(cases)} strikes" if always else "No sign was there every time"
    return B.table(S, IN, handle, "WHAT COULD BE SEEN BEFOREHAND", head, columns(cases), rows, "Reported in public before the strike")


def times(S, handle, cases):
    rows = [(f"{a}, {b}", {k: v["days"] for k, v in c["signs"].items() if v}, (c["said"]["days"], c["said"]["limit"]) if c.get("said") else None) for (a, b), c in zip(columns(cases), cases)]
    spoke = [c for c in cases if c.get("said")]
    early = sum(c["said"]["days"] < c["said"]["limit"] for c in spoke)
    head = "The strike came before the time given in public ran out" if early == len(spoke) else f"In {early} of {len(spoke)} cases the strike came before the time given in public ran out"
    return B.lanes(S, IN, handle, "DAYS BEFORE THE STRIKE", head, rows, "time given in public for a decision")


def answered(S, handle, s, only=None):
    """Who hit back, and when. `only`: the group that counts for one state."""
    alone = set(s["alone"])
    row = lambda c: (c["country"], c["day"][:4], c["back"] and c["back"]["days"])
    done = [c for c in s["cases"] if not c.get("open")]
    groups = [(name.upper(), [row(c) for c in done if c["country"] == name]) for name in s["alone"]]
    groups.insert(0, ("OTHER STATES", [row(c) for c in done if c["country"] not in alone]))
    if only:
        groups = [g for g in groups if (g[0].title() == only) == (only in alone)][:1]
    rows = [r for _, g in groups for r in g]
    yes = sum(r[2] is not None and r[2] <= 7 for r in rows)
    note = "Attacks on US forces, bases, ships or a partner"
    if only in alone:
        head = f"{only} hit back within a week {yes} of {len(rows)} times"
    elif only:
        head = f"{yes or 'Not one'} of {len(rows)} earlier US strikes was answered within a week" if yes < 2 else f"{yes} of {len(rows)} earlier US strikes were answered within a week"
        own = [c for c in done if c["country"] in alone]
        note += f". {join(s['alone'])} is counted apart: it answered {sum(bool(c['back']) for c in own)} of {len(own)}."
    else:
        head = join(f"{n} always hit back" for n in s["alone"]) + ". Most others did not."
    return B.replies(S, IN, handle, "WHO HITS BACK AFTER A US STRIKE", head, groups, note)


# ---- signs as they stand

def standing(c, w, recs, now):
    s = watch.signs(c, w, recs, now)
    return s, [k for k in s if s[k]["on"]], [k for k in s if s[k]["on"] is not None]


def board(S, handle, c, w, recs, now):
    s, on, readable = standing(c, w, recs, now)
    rows = [(watch.SIGNS[k], v["say"], v["on"], f"{v['by']}, {day(v['day'], False)}") for k, v in s.items()]
    n = f"{len(on) or 'no'} of {len(readable)} signs" if len(readable) == len(rows) else f"{len(on) or 'none'} of the {len(readable)} signs we can read"
    return B.board(S, IN, handle, "THE FOUR SIGNS, AS THEY STAND NOW", f"Around {named(c)}: {n}", rows, "Yellow: it is there. Empty: it is not." if len(readable) == len(rows) else "Yellow: it is there. Dimmed: not known yet.")


def around(S, handle, states, w, recs, now):
    """The states where most of the signs stand today."""
    rows = []
    for c in states:
        s, on, readable = standing(c, w, recs, now)
        rows.append((len(on), (named(c), up(join(low(watch.SIGNS[k]) for k in on))[:46] if on else "none of them", bool(on), f"{len(on)} of the {len(readable)} signs we can read")))
    rows = [r for _, r in sorted(rows, key=lambda r: -r[0])][:4]
    return B.board(S, IN, handle, f"WHERE THESE SIGNS STAND ON {day(now, False).upper()}", "The same signs, looked up today", rows)


def tense(recs, now, w):
    """The states most worth a look: a strike not long ago, or the most leads about them in the last day and a half."""
    s = [forecast.slug(c["country"]) for c in forecast.strikes()["cases"] if c.get("open")]
    lead = [g["country"] for g in leads.recent(recs, now) if g["country"] and g["us"]]
    return [c for c in dict.fromkeys([*s, *lead, "iran", "venezuela", "yemen", "north-korea"]) if c in leads.STATES]


AREA = {"Middle East": "the Middle East", "Caribbean and Florida": "the Caribbean and Florida", "Northern South America": "northern South America", "East Africa and Red Sea": "East Africa and the Red Sea",
        "Northern Europe": "northern Europe", "Eastern Europe": "eastern Europe"}
# what would move the estimate that a struck state hits back
WAYS = "Arrow up: more likely. Arrow down: less likely."
BACK = [("A second US strike", "A reason to answer", "for"), ("US families leave bases nearby", "Washington expects an attack", "for"), ("Talks are announced with a date and a place", "Both sides have a reason to wait", "against")]
HINTS = {"tankers": ("Refuelling planes gather near {c}", "Seen before each of the last strikes"), "carrier": ("An aircraft carrier sails towards {c}", "Seen before most of the last strikes"),
         "staff": ("US embassy staff are told to leave", "Washington expects danger there"), "airspace": ("The US warns or bans its airlines", "Military activity is expected or goes on")}


def hints(S, handle, c, w, recs, now):
    """The signs that do not stand yet are the ones to watch for."""
    s = watch.signs(c, w, recs, now)
    rows = [(HINTS[k][0].format(c=named(c)), HINTS[k][1], "for") for k in s if not s[k]["on"]][:2]
    rows += [(t, m, "against") for k, t, m in (("carrier", "The carrier there sails home", "Less force is kept ready"), ("airspace", "The flight ban ends without a new one", "The US sees less danger in the air"),
                                               ("tankers", "The refuelling planes fly home", "Less force is kept ready")) if s[k]["on"]][:1]
    rows += [("Talks are announced with a date and a place", "Both sides have a reason to wait", "against")]
    return B.markers(S, IN, handle, rows[:3], "WHAT TO WATCH", "What would make a US strike more likely, or less", WAYS)


# ---- the pieces

def basis(f):
    n, d = f["of"], f["held"]
    quiet = f" that stayed quiet for {d} day{'s' * (d != 1)}" if d else ""
    return f"{f['yes']} of {n} earlier states{quiet} hit back within {'a week' if f['within'] == 7 else 'two weeks'}."


def outlook(folder, now, state, handle):
    """A forecast that is still open and was not shown yet."""
    recs, w, s = analyse.load(now), watch.load(), forecast.strikes()
    book = forecast.load()
    todo = [(i, f) for i, f in book.items() if f["kind"] == "back" and f["outcome"] is None and not f.get("void") and when(f["by"]) - now > timedelta(hours=30) and f"outlook-{i}" not in state["posted"]]
    if not todo:
        raise Skip("no new forecast")
    i, f = todo[0]
    S, c, word = P.Size(True), f["country"], forecast.scale(f["p"])
    case = next(x for x in s["cases"] if x["id"] == f["case"])
    end = day(f["by"], False)
    head = f"{named(c)} hitting back at US forces by {end}: {word[0]}."
    pages = [B.front(S, IN, handle, "FORECAST", head, f"Estimate of {day(f['asked'])}", figure=(f"{word[1]} to {word[2]}", "chances in 100")), answered(S, handle, s, case["country"]),
             B.gauge(S, IN, handle, "THE ESTIMATE", f["text"], word, basis(f), f"It will be scored after {end}, whatever the result."),
             B.markers(S, IN, handle, BACK, "WHAT TO WATCH", "What would change this estimate", WAYS)]
    like = forecast.alike(c, s)
    write(folder, pages, S, head,
          f"The US struck {case['country']} on {day(case['day'])}. We looked up what other governments did after a first US strike on them since 1986: an attack on US forces, bases, ships or a partner counts as hitting back.\n\n"
          f"{basis(f)} With so few cases the chance is set at {word[1]} to {word[2]} in 100, never at zero." + ("" if case["country"] in s["alone"] else f" {join(s['alone'])} is left out of this count, because it answered every time.")
          + f"\n\nWhat this cannot see: secret plans, and actions nobody reports, such as hacking. It will be scored after {end}, whatever the result.\n\nEstimate made on {day(f['asked'])}.",
          [", ".join(credits([*like, case])) + ". News watch: GDELT Project, https://www.gdeltproject.org"], c)
    return f"outlook-{i}"


def rounds(state, now, most=3):
    """How often an assessment may be written and checked (two calls each time) with the calls that are free now. An assessment that would run out halfway is not begun."""
    left = calls.free(state, now)
    if left < calls.PIECE:
        raise Skip(f"too few calls of the language model are free now: {left} of {calls.CALLS} a day" + (f", {state['calls']['kept']} are kept for later pieces" if state["calls"]["kept"] else ""))
    return min(most, left // 2)


def assess(folder, now, state, handle):
    """The language model's judgement on the best lead, after every check in brain.py."""
    think = brain.desk(partial(calls.count, state, now))
    if not think:
        raise Skip("the language model is not connected")
    recs, w = analyse.load(now), watch.load()
    if sum(n.startswith("assess-") and now - when(p["at"]) < timedelta(hours=20) for n, p in state["posted"].items()) >= 2:
        raise Skip("two assessments today already")
    files = {}
    for g in leads.recent(recs, now):
        files.setdefault(g["country"] or g["key"], []).append(g)
    best = sorted(files.items(), key=lambda x: -sum(g["n"] * (2 if g["us"] else 1) for g in x[1]))
    todo = [(k, gs) for k, gs in best if sum(g["n"] for g in gs) >= 3 and not used(state, f"assess-{k}-", 3, now) and not judged_lately(state, k, now, 10)][:2]
    for k, gs in todo:
        if look(folder, k, gs, recs, w, now, think, handle, state):
            return f"assess-{k}-{now:%Y-%m-%d}"
    raise Skip("no lead that holds up" if todo else "no new lead")


def judged_lately(state, k, now, hours):
    """Whether this lead was weighed in the last hours, also when nothing came of it: asking again at once would only use up the language model."""
    seen = state.setdefault("judged", {})
    for old in [x for x, t in seen.items() if now - when(t) > timedelta(hours=24)]:
        del seen[old]
    return k in seen and now - when(seen[k]) < timedelta(hours=hours)


def look(folder, k, groups, recs, w, now, think, handle, state, since=None):
    """Gather the evidence on one lead, have it judged, and make the piece. False when it does not hold up. `since`: when fighting was first reported, if that is what it is about."""
    c, tries = groups[0]["country"], rounds(state, now)
    ev = brain.evidence(brain.lead(groups), recs, w, now)
    a = brain.assess(ev, named(c) if c else "", now, think, tries)
    state.setdefault("judged", {})[k] = now.isoformat(timespec="minutes")
    if a:
        judged(folder, a, ev, c, now, handle, seen=scene.now_(P.Size(True), handle, folder, state, c, c, since, recs, now) if since and c else ((), ()))
    return bool(a)


def ordered(folder, e, now, state, handle):
    """An event the owner pressed "Brief this event" for in the situation room (queue/event-.../event.json): an assessment of its readings, with what is reported from that region, under the same checks as any other."""
    if e["region"] in blocked.REGIONS:
        raise Skip("the robot makes nothing about this region")
    think = brain.desk(partial(calls.count, state, now))
    if not think:
        raise Skip("the language model is not connected")
    tries = rounds(state, now)
    region, start, end = e["region"], when(e["from"]).astimezone(timezone.utc), when(e["to"]).astimezone(timezone.utc)
    readings = brain.measured(e, f"around {AREA.get(region, region)}")
    if not readings:
        raise Skip("no reading of the event is stored that could be used")
    recs, w, files = analyse.load(now), watch.load(), {}
    for g in leads.recent(recs, now):
        if g["country"] in leads.STATES and leads.STATES[g["country"]][1] == region:
            files.setdefault(g["country"], []).append(g)
    c, groups = max(files.items(), key=lambda x: sum(g["n"] * (2 if g["us"] else 1) for g in x[1]), default=("", []))
    ev = brain.evidence(brain.lead(groups) if c else None, recs, w, now, first=readings)
    about = f"An event around {AREA.get(region, region)}, {day(start)} {start:%H:%M} to {day(end)} {end:%H:%M} UTC." + (f" The state there with the most reports now: {named(c)}." if c else "")
    a = brain.assess(ev, about, now, think, tries, must=[x["id"] for x in ev if x.get("event")])
    if c:
        state.setdefault("judged", {})[c] = now.isoformat(timespec="minutes")  # the normal assessment does not ask about the same lead again at once
    if not a:
        raise Skip("no judgement that holds up")
    judged(folder, a, ev, c or forecast.slug(region), now, handle)


def asked(folder, now, state, handle, c, within=14):
    """A forecast the owner asked for: will the US use force against this state by the last day. It rests only on what was reported or read now
    and bears on that question. Returns (its name, the forecast to keep for scoring)."""
    if blocked.state(c):
        raise Skip("the robot makes nothing about this state")
    think = brain.desk(partial(calls.count, state, now))
    if not think:
        raise Skip("the language model is not connected")
    recs, w = analyse.load(now), watch.load()
    end = now + timedelta(days=within)
    text = f"A US strike on {named(c)} by {day(end)}"
    ev = brain.about(c, recs, w, now)
    a = brain.assess(ev, f"{named(c)}. The question: {text}", now, think, tries=5, ask=(text, day(end, False)))
    if not a:
        raise Skip("no forecast that holds up")
    lo, hi = next((x, y) for word, x, y in forecast.ranges() if word == brain.chance(a["judgement"]))
    f = {"kind": "strike", "country": c, "p": round((lo + hi) / 200, 2), "by": end.isoformat(timespec="minutes"), "text": text, "asked": now.isoformat(timespec="minutes"), "outcome": None}
    judged(folder, a, ev, c, now, handle, f)
    return f"asked-{c}-{now:%Y-%m-%d}", f


def judged(folder, a, ev, c, now, handle, f=None, seen=((), ())):
    """The pages and the caption of one assessment, or of a forecast `f` made from one. `seen`: pages with pictures of the event, and their credits."""
    S, by = P.Size(True), {x["id"]: x for x in ev}
    level, n, k = brain.confidence(a, ev)
    def credit(ids):
        return join(dict.fromkeys(by[i]["root"] for i in ids if by[i]["kind"] != "claim" or len(ids) == 1))[:52]
    basis = f"{n} separate sources, {k} kind{'s' * (k != 1)} of evidence"
    pages = [B.front(S, IN, handle, "FORECAST" if f else "ASSESSMENT", a["judgement"], day(now), level, basis)]
    if f:
        word, end = forecast.scale(f["p"]), day(f["by"], False)
        pages.append(B.gauge(S, IN, handle, "THE ESTIMATE", f["text"], word, f"It rests on {basis}.", f"It will be scored after {end}, whatever the result."))
    pages += seen[0]
    if a["claim"]:
        said = next((by[i] for i in a["claim_ids"] if by[i]["kind"] == "claim"), by[a["claim_ids"][0]])
        pages.append(B.versus(S, IN, handle, a["claim"], f"{said['who'][0].upper()}{said['who'][1:]}, via {said['by']}, {day(said['day'])}" if "who" in said else f"{said['by']}, {day(said['day'])}", a["why"][0]["text"], credit(a["why"][0]["ids"])))
    rest = a["why"][1:] if a["claim"] else a["why"]
    kind = lambda ids: KINDS[next((by[i]["kind"] for i in ids if by[i]["kind"] != "claim"), "claim")]
    pages.append(B.stack(S, IN, handle, "WHAT IT RESTS ON", [(kind(x["ids"]), x["text"], f"{credit(x['ids'])}, {day(max(by[i]['day'] for i in x['ids']), False)}") for x in rest]))
    pages.append(P.text(S, IN, handle, "ANOTHER EXPLANATION", a["other"], "What else the same evidence could mean"))
    pages.append(B.markers(S, IN, handle, [(m["sign"], m["means"], m["way"]) for m in a["markers"]], "WHAT TO WATCH", "What would settle it", "Arrow up: speaks for it. Arrow down: speaks against it."))
    sure = f"Confidence: {level}. It rests on {basis}."
    if f:
        sure = f"The estimate: {f['text']} is {word[0]}, {word[1]} to {word[2]} in 100. It is a judgement, not a certainty, and will be scored after {end}. {sure}"
    rests = [by[i] for i in dict.fromkeys([*a["ids"], *(i for x in a["why"] for i in x["ids"])])]
    write(folder, pages, S, a["judgement"], f"{a['caption']}\n\nAnother explanation: {a['other']}\n\n{sure} Assessment of {day(now)}.",
          [", ".join(dict.fromkeys(x["root"] for x in rests)) + ". Published or last checked: " + days(x["day"] for x in rests) + ".", *seen[1]], c or "pentagon")


def days(xs):
    xs = sorted(xs)
    return day(xs[0]) if xs[0] == xs[-1] else f"{day(xs[0], xs[0][:4] != xs[-1][:4])} to {day(xs[-1])}"


def signs(folder, now, state, handle):
    """The warning signs around one state, against what was seen before the last strikes. One sign alone is not worth a piece."""
    recs, w, s = analyse.load(now), watch.load(), forecast.strikes()
    for c in tense(recs, now, w):
        now_on = standing(c, w, recs, now)
        mark = "".join(k[0] for k in now_on[1]) or "0"
        if len(now_on[2]) >= 3 and len(now_on[1]) >= 2 and not used(state, f"signs-{c}-{mark}-", 14, now) and not used(state, f"signs-{c}-", 3, now):
            break
    else:
        raise Skip("no state with new signs")
    S, cases, n = P.Size(True), newest(s), len(now_on[1])
    head = f"{named(c)}: {n} of the 4 signs seen before US strikes stand now."
    say = {k: v["say"] for k, v in now_on[0].items()}
    pages = [B.front(S, IN, handle, "WARNING SIGNS", head, day(now), figure=(f"{n} of 4", "signs stand today" if len(now_on[2]) == 4 else "signs stand today, one cannot be read yet")), board(S, handle, c, w, recs, now), before(S, handle, cases), times(S, handle, cases), hints(S, handle, c, w, recs, now)]
    write(folder, pages, S, head,
          f"Before the last {len(cases)} US strikes {ON} ({join(f'{a} {b}' for a, b in columns(cases))}), some things could be seen in public days ahead. These are the same signs around {named(c)} on {day(now)}:\n\n"
          + "\n".join(f"{watch.SIGNS[k]}: {v}." for k, v in say.items())
          + "\n\nThis is not a forecast. Planes and ships also move for exercises, and signs have stood before without a strike.",
          ["adsb.lol, USNI News, US State Department, US aviation regulator FAA. Past cases: " + ", ".join(dict.fromkeys(v["by"] for x in cases for v in x["signs"].values() if v)) + "."], c)
    return f"signs-{c}-{mark}-{now:%Y-%m-%d}"


def study(folder, now, state, handle):
    """What past cases have in common. Each study is made once, and again when the table of cases has grown."""
    recs, w, s = analyse.load(now), watch.load(), forecast.strikes()
    cases, done, S = newest(s), [c for c in s["cases"] if not c.get("open")], P.Size(True)
    if (key := f"study-signs-{len(cases)}-{cases[-1]['id']}") not in state["posted"]:
        both = [k for k in SENT if all(c["signs"].get(k) for c in cases)]
        if not both:
            raise Skip("no sign came before every strike")
        spoke = [c for c in cases if c.get("said")]
        ahead, early = sorted(c["signs"][both[0]]["days"] for c in cases), sum(c["said"]["days"] < c["said"]["limit"] for c in spoke)
        head = up(join(CAME[k] for k in both)) + f" before each of the last {len(cases)} US strikes {ON}."
        pages = [B.front(S, IN, handle, "PATTERN STUDY", head, f"{when(cases[0]['day']):%B %Y} to {when(cases[-1]['day']):%B %Y}", figure=(f"{ahead[0]} to {ahead[-1]} days", "ahead, and in plain sight")), before(S, handle, cases), times(S, handle, cases),
                 B.stack(S, IN, handle, "WORDS AND DEEDS", [(f"{c['country']}, {when(c['said']['day']):%B %Y}".upper(), f"Said: \u201c{up(c['said']['words'])}.\u201d Done: {plural(c['said']['days'], 'day')} later.", f"{c['said']['by']}, {day(c['said']['day'])}") for c in spoke]),
                 around(S, handle, tense(recs, now, w)[:6], w, recs, now)]
        write(folder, pages, S, head,
              f"We looked up what could be seen in public before the US struck {join(f'{a} ({b})' for a, b in columns(cases))}.\n\n"
              + "\n".join(f"{SENT[k]}: {sum(bool(c['signs'].get(k)) for c in cases)} of {len(cases)}." for k in SENT)
              + f"\n\nIn {len(spoke)} of the {len(cases)} cases a time for the decision had been given in public. {'Each time' if early == len(spoke) else f'In {early} of them'} the strike came sooner.\n\n"
              "What this does not show: the same signs have also stood without a strike, because planes and ships move for exercises too. "
              f"{len(cases)} cases are few. Strikes on armed groups and later rounds of a war are not counted. Checked on {day(s['checked'])}.",
              [", ".join(dict.fromkeys([*(v["by"] for c in cases for v in c["signs"].values() if v), *(c["said"]["src"][0] for c in spoke)])) + "."])
        return key
    if (key := f"study-back-{len(done)}") not in state["posted"]:
        other = [c for c in done if c["country"] not in s["alone"]]
        soon, own = sum(bool(c["back"]) and c["back"]["days"] <= 7 for c in other), [c for c in done if c["country"] in s["alone"]]
        head = f"After a US strike, {join(s['alone'])} hits back. Most other states do not."
        pages = [B.front(S, IN, handle, "PATTERN STUDY", head, f"{len(done)} strikes since 1986", figure=(f"{soon} of {len(other)}", "other states did within a week")), answered(S, handle, s),
                 B.stack(S, IN, handle, "WHAT HITTING BACK LOOKED LIKE", [(f"{c['country'].upper()}, {c['day'][:4]}", c["back"]["what"] + ".", f"{c['back']['days']} day{'s' * (c['back']['days'] != 1)} after the strike") for c in own[-4:]])]
        write(folder, pages, S, head,
              f"We looked up what governments did after a first US strike on them since 1986, in {len(done)} cases. Hitting back means an attack on US forces, bases, ships or a partner's territory.\n\n"
              f"{join(s['alone'])} did so {sum(bool(c['back']) for c in own)} of {len(own)} times, each time within {max(c['back']['days'] for c in own if c['back'])} days. Among the other states it was {soon} of {len(other)} within a week.\n\n"
              f"Left out: strikes on armed groups, and long campaigns with allies such as Iraq in 2003 or Libya in 2011. Checked on {day(s['checked'])}.", [", ".join(credits(done)) + "."])
        return key
    raise Skip("no new study")


NUMBER = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
CLOSE = {"the Gulf": "Iran|Iraq|Syria|Yemen", "Israel": "Iran|Iraq|Syria|Lebanon", "East Asia": "North Korea|China", "Europe": "Russia"}


def after(region, by_day, whole):
    """A large batch of offers within 45 days of a US strike nearby: (its day, the amount, "19 days after the US struck Iran"), or None. Two dates side by side, not a claim about the reason."""
    for d, v in by_day.items():
        for c in reversed(forecast.strikes()["cases"]):
            gap = (when(d) - when(c["day"])).days
            if v >= .1 * whole and 0 < gap <= 45 and re.fullmatch(CLOSE[region], c["country"]):
                return d, f"${v / 1e9:.1f} billion", f"{plural(gap, 'day')} after the US struck {c['country']}"


def offers(folder, now, state, handle):
    """US arms offers of the last twelve months to the region with the most new ones."""
    s = arms.load()
    if used(state, "arms-", 10, now):
        raise Skip("an arms piece went out lately")
    first = max("2026-01-01", f"{now - timedelta(days=365):%Y-%m-%d}")  # the table is complete from January 2026 on
    rows = [r for r in s["rows"] if r["day"] >= first]
    sums = {k: v for k, v in arms.total(rows, lambda r: arms.region(r["buyer"])).items() if k != "elsewhere"}
    region = next((k for k in sums if f"arms-{forecast.slug(k)}-{s['until']}" not in state["posted"] and not used(state, f"arms-{forecast.slug(k)}-", 60, now)), None)
    if not region or sums[region] < 3e9:
        raise Skip("no new arms notices")
    mine = [r for r in rows if arms.region(r["buyer"]) == region]
    S, bn, last = P.Size(True), lambda v: f"${v / 1e9:.1f} billion", max(r["day"] for r in mine)
    kinds, buyers = arms.total(mine, lambda r: arms.kind(r["what"])), arms.total(mine, lambda r: r["buyer"])
    by_day = arms.total(mine, lambda r: r["day"])
    top_day = next(iter(by_day))
    y, m, bars = int(first[:4]), int(first[5:7]), []
    while f"{y}-{m:02d}" <= s["until"][:7]:
        bars.append((datetime(y, m, 1).strftime("%b"), sum(r["usd"] for r in mine if r["day"].startswith(f"{y}-{m:02d}")) / 1e9))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    peak = max(bars, key=lambda b: b[1])[0]
    whom = f"{NUMBER.get(len(buyers), len(buyers))} Gulf states" if region == "the Gulf" else {"East Asia": "East Asia and the Pacific"}.get(region, region)
    head = f"US arms worth up to {bn(sums[region])} were offered to {whom}."
    big = sorted(mine, key=lambda r: -r["usd"])[:3]
    war = after(region, by_day, sums[region])
    many = len({r["buyer"] for r in mine if r["day"] == top_day})
    pages = [B.front(S, "US Defense Department", handle, "ARMS FILE", head, f"Told to Congress, {when(first):%B} to {when(last):%B %Y}", figure=(f"${sums[region] / 1e9:.0f} bn", f"in {len(mine)} offers")),
             B.months(S, "US Defense Department", handle, "BY MONTH, BILLION DOLLARS", f"{war[1]} in one day, {war[2]}" if war else f"{bn(by_day[top_day])} on one day: {day(top_day)}", bars[-12:],
                      (peak, f"{when(war[0]):%b}") if war else (peak,), "The month Congress was told. An amount is the most a sale may cost."),
             P.bars(S, "US Defense Department", handle, "WHO, IN BILLION DOLLARS", f"{next(iter(buyers))} leads", [(k, v / 1e9) for k, v in list(buyers.items())[:5]]) if len(buyers) > 1 else None,
             P.bars(S, "US Defense Department", handle, "WHAT, IN BILLION DOLLARS", f"{next(iter(kinds)).capitalize()} come first", [(k.capitalize(), v / 1e9) for k, v in kinds.items()]),
             B.stack(S, "US Defense Department", handle, "THE LARGEST OFFERS", [(f"{r['buyer']}, {bn(r['usd'])}".upper(), r["what"].replace("--", ", "), f"Told to Congress on {day(r['day'])}") for r in big])]
    write(folder, [p for p in pages if p], S, head,
          f"The Pentagon must tell Congress before it sells major arms abroad. These notices show who is being armed, with what, and how fast. They appear in print weeks or months later, so few people add them up.\n\n"
          + "\n".join(f"{k}: up to {bn(v)}" for k, v in list(buyers.items())[:6])
          + f"\n\nThe busiest day was {day(top_day)}: {bn(by_day[top_day])}" + (f" to {many} buyers" if many > 1 else "") + "." + (f" On {day(war[0])} it was {war[1]}, {war[2]}." if war and war[0] != top_day else f" That was {war[2]}." if war else "") + "\n\nAn offer is not yet a signed contract, and the amounts are upper limits. Upgrades of older sales come without an amount and are not counted. "
          f"Printed until {day(s['until'])}.", ["US Defense Department, Arms Sales Notifications in the Federal Register, https://www.federalregister.gov"], "arms")
    return f"arms-{forecast.slug(region)}-{s['until']}"


def fleet(folder, now, state, handle):
    """Carriers that changed seas since the week before."""
    w = watch.load()
    days = sorted(w["fleet"])
    if len(days) < 2 or now - when(days[-1]).replace(tzinfo=timezone.utc) > timedelta(days=6) or f"fleet-{days[-1]}" in state["posted"]:
        raise Skip("no new fleet count")
    a, b = w["fleet"][days[-2]], w["fleet"][days[-1]]
    get = lambda d, sea: d.get(sea, [0, 0])
    moved = [sea for sea in dict.fromkeys([*b, *a]) if get(a, sea)[0] != get(b, sea)[0]]
    if not moved:
        raise Skip("no carrier changed seas")
    S, total, cases = P.Size(True), sum(v[0] for v in b.values()), newest(forecast.strikes())
    top = max(b, key=lambda sea: b[sea][0])
    up = next((sea for sea in moved if get(b, sea)[0] > get(a, sea)[0]), None)
    head = f"A US aircraft carrier is now in the {up}." if up and re.search("Sea|Gulf|Ocean|Atlantic|Pacific", up) else f"A US aircraft carrier is now near {up}." if up else f"A US aircraft carrier has left the {moved[0]}."
    rows = sorted(((sea, *get(b, sea), *get(a, sea)) for sea in dict.fromkeys([*b, *a]) if sum(get(a, sea)) + sum(get(b, sea))), key=lambda r: (-r[1], -r[2]))[:7]
    recs = analyse.load(now)
    near = [c for c in tense(recs, now, w) if up and re.search(watch.NEAR[leads.STATES[c][1]], up)][:1]
    pages = [B.front(S, "USNI News", handle, "FLEET WATCH", head, f"Count of {day(days[-1])}", figure=(f"{b[top][0]} of {total}", f"carriers on the list are in the {top}") if b[top][0] > 1 else (str(total), "carriers are away from the US")),
             B.fleet(S, "USNI News", handle, "US SHIPS BY SEA", "What changed in one week", rows, f"{day(days[-2])} to {day(days[-1])}"), *([board(S, handle, near[0], w, recs, now)] if near else [])]
    write(folder, pages, S, head, f"The count of {day(days[-1])}, compared with {day(days[-2])}:\n\n" + "\n".join(f"{sea}: {n} carrier{'s' * (n != 1)}, {m} large landing ship{'s' * (m != 1)}" for sea, n, m, *_ in rows if n + m)
          + f"\n\nBefore {sum(bool(c['signs'].get('carrier')) for c in cases)} of the last {len(cases)} US strikes {ON} a carrier had been sent near. A carrier that moves is not yet a sign of a strike: they also relieve each other.", ["USNI News Fleet and Marine Tracker, https://news.usni.org"], "navy")
    return f"fleet-{days[-1]}"


def scorecard(folder, now, state, handle):
    """How good the forecasts were, after every five that were settled."""
    book = forecast.load()
    r = forecast.score(book)
    if not r or r["n"] < 5 or (key := f"score-{r['n'] // 5 * 5}") in state["posted"]:
        raise Skip("too few settled forecasts")
    S, done = P.Size(True), sorted((f for f in book.values() if f["outcome"] is not None), key=lambda f: f["settled"])[-4:]
    head = f"We checked our own forecasts: {r['right']} of {r['n']} were on the right side."
    pages = [B.front(S, "Own forecasts", handle, "SCORECARD", head, day(now), figure=(f"{r['right']} of {r['n']}", "on the right side of 50 in 100")),
             B.stack(S, "Own forecasts", handle, "THE NEWEST ONES", [(f"{forecast.scale(f['p'])[0]}, {round(f['p'] * 100)} in 100".upper(), f["text"], "It happened" if f["outcome"] else "It did not happen") for f in done]),
             P.text(S, "Own forecasts", handle, "THE SCORE", f"Brier score {r['brier']:.2f}. Zero would be perfect. Tossing a coin gives 0.25.", "The usual measure for forecasts")]
    write(folder, pages, S, head, "Anyone can make forecasts. What counts is whether somebody checks them afterwards. We score every one, also those that went wrong.\n\n"
          + "\n".join(f"{f['text']}: we said {round(f['p'] * 100)} in 100, it {'happened' if f['outcome'] else 'did not happen'}." for f in done)
          + f"\n\nBrier score over {r['n']} forecasts: {r['brier']:.2f}. Zero is perfect, 0.25 is a coin toss. As of {day(now)}.", ["own forecasts and readings"], "forecast")
    return key


# ---- at once, when something happens: (event, folder, time, handle, state)

def struck(e, folder, now, handle, state):
    """A new US strike: who struck, what such strikes led to before, the chance now, and what to watch."""
    recs, w, s = analyse.load(now), watch.load(), forecast.strikes()
    S, c, n = P.Size(True), e["country"], e["sites"]
    p, yes, of = forecast.back(c, -1, 7, s)
    word = forecast.scale(p)
    head = f"The US has struck {named(c)}, {n} news sites report."
    base = f"{yes} of {of} earlier US strikes {'was' if yes == 1 else 'were'} answered within a week." if named(c) not in s["alone"] else f"{named(c)} hit back within a week {yes} of {of} times."
    shown, by = scene.now_(S, handle, folder, state, c, c, e.get("since", now), recs, now)
    pages = [B.front(S, "GDELT Project", handle, "US STRIKE", head, f"{day(now)}, {now:%H:%M} UTC", figure=(str(n), "news sites say so within half an hour")), *shown, answered(S, handle, s, named(c)),
             *([B.gauge(S, IN, handle, "THE ESTIMATE", f"{named(c)} hits back at US forces, a US base or a US partner within a week", word, base, "First estimate. It changes as days pass.")] if of >= 4 else []),
             B.markers(S, IN, handle, BACK, "WHAT TO WATCH", "What would change this estimate", WAYS), *([board(S, handle, c, w, recs, now)] if standing(c, w, recs, now)[1] else [])]
    write(folder, pages, S, head, f"First reports of {day(now)}, {now:%H:%M} UTC. Details often change in the first hours, so we give none that rest on one report.\n\nWhat past cases say: {base} " + ("" if named(c) in s["alone"] else f"{join(s['alone'])} is left out of this count, because it answered every time. ") + f"The chance is set at {word[1]} to {word[2]} in 100.\n\n"
          "The robot reads the titles of world news day and night. It counts reports, it does not see the event itself.", ["GDELT Project, https://www.gdeltproject.org, " + ", ".join(credits(forecast.alike(c, s))) + ".", *by], c)


def gathering(e, folder, now, handle, state):
    """Far more refuelling planes than usual in one region: the sign that came before each of the last strikes."""
    recs, w, s, r = analyse.load(now), watch.load(), forecast.strikes(), e["row"]
    S, cases, region = P.Size(True), newest(s), AREA.get(e["region"], e["region"])
    head = f"Refuelling planes gather: {r['value']:.0f} in view around {region}, {r['normal']:.0f} is usual."
    past = [(t, v) for t, v in analyse.series(recs, r["key"]) if now - t < timedelta(days=14)]
    near = [c for c in tense(recs, now, w) if leads.STATES[c][1] == e["region"]][:1]
    pages = [B.front(S, "adsb.lol", handle, "WARNING SIGN", head, f"{day(now)}, {now:%H:%M} UTC", figure=(f"{r['value']:.0f}", f"refuelling planes, {r['normal']:.0f} is usual")),
             P.chart(S, "adsb.lol", handle, "THE LAST 14 DAYS", f"Refuelling planes in view around {region}", past, r["normal"], "now", "Gaps are times without a reading."), before(S, handle, cases),
             *([board(S, handle, near[0], w, recs, now), hints(S, handle, near[0], w, recs, now)] if near else [])]
    write(folder, pages, S, head, f"Refuelling planes let fighters and bombers fly far. Before each of the last {len(cases)} US strikes {ON} they gathered near the target, days ahead.\n\nCounted on {day(now)} at {now:%H:%M} UTC, in two readings in a row: "
          f"{r['value']:.0f}. Usual at this hour: {r['normal']:.0f}, from {r['days']} days of counting.\n\nA high count does not say why. Exercises and transfers raise it too, and planes of other countries with the same models are in it. Only the number for the region is stored, never a position.",
          ["adsb.lol (ODbL). Past cases: " + ", ".join(dict.fromkeys(c["signs"]["tankers"]["by"] for c in cases if c["signs"].get("tankers"))) + "."], near[0] if near else "defense")


def told(x, staff):
    """A change in the travel warnings, in words that say no more than the list does."""
    name, t = x["name"], x["staff"].lower()
    if staff:
        act = "suspends its embassy work in" if "suspend" in t else "closes its embassy in" if "closed" in t else "orders embassy staff to leave" if "order" in t else "allows embassy staff to leave"
        return {"sign": "staff", "head": f"The US {act} {name}.", "text": f"The State Department's page on {name} now says so. Its travel warning stands at level {x['level']} of 4."}
    return {"sign": "", "head": f"The US raises its warning for {name} to the highest level.", "text": f"The State Department now tells Americans: do not travel to {name}. That is level 4 of 4."}


def grounded(name, number, r):
    """A new flight ban or warning."""
    what, where = "bans its airlines from" if r["kind"] == "ban" else "warns its airlines about", f"{'part of ' if r['area'] == 'part' else ''}the airspace of {name}"
    ends = f" It runs until {day(r['until'])}." if r.get("until") else ""
    return {"sign": "airspace", "head": f"The US {what} {where}.", "text": f"Notice {number}." + (f" The reason it gives: {r['why']}." if r.get("why") else " It gives no reason that we could read.") + ends}


def changed(e, folder, now, handle, state):
    """An official list changed: embassy staff leave, the highest travel warning, or a new flight ban."""
    recs, w, s = analyse.load(now), watch.load(), forecast.strikes()
    S, c, cases = P.Size(True), e["country"], newest(s)
    had = sum(bool(x["signs"].get(e["sign"])) for x in cases)
    pages = [B.front(S, e["by"], handle, "OFFICIAL RECORD", e["head"], day(now), figure=(f"{had} of {len(cases)}", f"of the last US strikes {ON} had this sign") if e["sign"] else ()),
             P.text(S, e["by"], handle, "WHAT CHANGED", e["text"], f"{e['by']}, {day(now)}"), *([board(S, handle, c, w, recs, now), hints(S, handle, c, w, recs, now)] if c in leads.STATES else [])]
    write(folder, pages, S, e["head"], f"{e['text']}\n\nSuch lists change quietly and rarely, often before a speech explains them. They can also follow crime, unrest or illness, and this one alone does not say what comes next.\n\nSeen on {day(now)}.", [e["by"]], c)


KOREA = (("October 2006", 4.3), ("May 2009", 4.7), ("February 2013", 5.1), ("January 2016", 5.1), ("September 2016", 5.3), ("September 2017", 6.3))  # US Geological Survey


def explosion(e, folder, now, handle, state):
    """An explosion on the earthquake list, close to a place where nuclear weapons were tested."""
    S, q, by = P.Size(True), e["quake"], "US Geological Survey"
    at, head = when(q["at"]), f"Explosion listed at {e['place']}."
    shown, more = scene.now_(S, handle, folder, state, e.get("key") or f"explosion-{at:%Y-%m-%d}", "", at, [], now, {"name": up(e["place"]), "lat": q["lat"], "lon": q["lon"]})
    pages = [B.front(S, by, handle, "SEISMIC RECORD", head, f"{day(at)}, {at:%H:%M} UTC", figure=(f"{q['mag']:.1f}", "magnitude, first reading")), *shown,
             P.text(S, by, handle, "WHAT THE LIST SAYS", f"The US earthquake service calls this event an explosion, not an earthquake. Magnitude {q['mag']:.1f}, {q['place']}.", "Automatic listings are sometimes corrected")]
    if "Korea" in e["place"]:
        pages.append(P.bars(S, by, handle, "EARLIER TESTS THERE", "Magnitude of the six known tests", (("This event", q["mag"]), *KOREA), top=7))
    write(folder, pages, S, head, f"The US Geological Survey lists an explosion of magnitude {q['mag']:.1f} on {day(at)} at {at:%H:%M} UTC, {q['place']}.\n\nThe list does not say what exploded or who caused it. First readings are often corrected within hours.", [by, *more], "nuclear")


def at_once(e, folder, now, handle, state):
    """A lead that many news sites carry, or a jump in reports of fighting: judged now instead of at the next normal piece."""
    think = brain.desk(partial(calls.count, state, now))
    if not think:
        raise Skip("the language model is not connected")
    k = e["key"].removeprefix("assess-")
    if used(state, e["key"] + "-", 2, now) or judged_lately(state, k, now, 3):
        raise Skip("judged lately")
    recs, w = analyse.load(now), watch.load()
    more = [g for g in leads.recent(recs, now) if g["country"] == e["country"] and g["country"] and g["key"] != e["groups"][0]["key"]]
    if not look(folder, k, [*e["groups"], *more], recs, w, now, think, handle, state, e.get("since")):
        raise Skip("does not hold up")


FIRST, REST = ("outlook", "assess"), ("signs", "study", "arms", "fleet", "score")  # what is tried first in every slot, and what takes turns
MAKERS = {"outlook": outlook, "assess": assess, "signs": signs, "study": study, "arms": offers, "fleet": fleet, "score": scorecard}
