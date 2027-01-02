import copy
from datetime import datetime, timedelta, timezone

from intel import collect
from intel.osint import corroborate, entities, explain, insight, priority, subnational, tradecraft

T0 = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)


def rep(title, site, minutes, region="Middle East"):
    return {"t": title, "s": site, "at": (T0 + timedelta(minutes=minutes)).isoformat(), "r": region}


# ---- 1. corroboration clustering

def test_twelve_reports_two_roots_is_a_cascade():
    core = "US strikes Iranian missile site near the coast officials say"
    reports = [rep(core + f" as told by outlet{n}", f"site{n}.com", n * 3) for n in range(8)]
    reports += [rep("Refuelling planes over the gulf rise sharply, tracking site reports", f"a{n}.com", n * 4) for n in range(4)]
    s = corroborate.summarise(reports)
    assert s["reports"] == 12 and s["roots"] == 2 and s["ratio"] == round(2 / 12, 3)
    assert s["cascade"] is True
    assert s["coordinated"] is False          # two texts, not one chain within 30 minutes
    kinds = [n["kind"] for n in corroborate.notice(s, "Middle East")]
    assert "single_origin_cascade" in kinds


def test_three_independent_reports_are_not_a_cascade():
    reports = [rep("US strikes Iranian missile site near the coast officials say", "a.com", 0),
               rep("Refuelling planes over the gulf rise sharply, tracking site reports", "b.com", 10),
               rep("Flight ban announced over Iranian airspace for three days", "c.com", 20)]
    s = corroborate.summarise(reports)
    assert s["roots"] == 3 and s["cascade"] is False and s["coordinated"] is False
    assert corroborate.notice(s, "Middle East") is None
    assert corroborate.factor(s) == 1.0


def test_coordinated_amplification_flag():
    text = "Reports claim US strikes Iranian missile site near the coast"
    reports = [rep(text + f" witness{n} gives account", f"s{n}.com", n) for n in range(10)]
    s = corroborate.summarise(reports)
    assert s["coordinated"] is True and s["cascade"] is True
    assert [n["kind"] for n in corroborate.notice(s, "Middle East")] == \
        ["single_origin_cascade", "possible_coordinated_amplification"]


def test_weigh_discounts_duplicates():
    reports = [rep("US strikes Iranian missile site near the coast officials say", f"s{n}.com", n) for n in range(6)]
    s = corroborate.summarise(reports)
    ev = [{"id": f"L{i}", "kind": "lead", "root": f"s{i}", "weight": 0.2,
           "text": "US strikes Iranian missile site near the coast officials say"} for i in range(6)]
    cut = corroborate.discount(ev, s)
    assert all(x["weight"] < 0.2 for x in cut)            # one root, six items: each speaks less
    assert corroborate.discount(ev, corroborate.summarise([rep(f"old n{n} report", f"s{n}", n)
                                                            for n in range(2)])) == ev  # no change without clusters


# ---- 2. explanatory cards

def ev(kind, family, w, root, i):
    return {"id": f"X{i}", "kind": kind, "family": family, "weight": w, "root": root, "text": f"t{i}"}


def test_card_two_families():
    evs = [ev("sensor", "air", .8, "adsb.lol", 1), ev("sensor", "notice", .9, "faa", 2)]
    c = explain.card(evs)
    assert [m["family"] for m in c["which_factors_mattered"]] == ["notice", "air"]
    assert "thermal" in c["which_factors_were_silent"] and "air" not in c["which_factors_were_silent"]
    assert c["confidence"] == "moderate"
    # removing the top family leaves one kind of evidence: the confidence falls
    assert c["counterfactual_sensitivity"][0] == {"family": "notice", "without": "low", "with": "moderate"}


def test_card_one_family_silence_is_populated():
    c = explain.card([ev("sensor", "air", .8, "adsb.lol", 1)])
    assert len(c["which_factors_mattered"]) == 1
    assert len(c["which_factors_were_silent"]) == len(explain.FAMILIES) - 1
    assert set(c["which_factors_were_silent"]).isdisjoint({"air", "claim"})


def test_claims_and_memory_never_count():
    evs = [ev("sensor", "air", .8, "adsb.lol", 1), ev("claim", "claim", .0, "pentagon", 2),
           ev("memory", "memory", .0, "own", 3)]
    c = explain.card(evs)
    assert [m["family"] for m in c["which_factors_mattered"]] == ["air"]


# ---- 3. priority panel

def item(i, conf, roots, families, age_h, region="Middle East", forecast=None):
    return {"id": f"ev{i}", "type": "event", "region": region, "families": families, "confidence": conf,
            "roots": roots, "first_signal": (T0 - timedelta(hours=age_h)).isoformat(),
            "forecast": forecast, "question": f"Will the US strike {region} within 14 days"}


def test_panel_sorts_and_limits():
    items = [item(1, "high", 3, ["air", "notice"], 1), item(2, "low", 1, ["report"], 1),
             item(3, "moderate", 2, ["air", "imagery"], 2), item(4, "high", 2, ["report"], 30),
             item(5, "high", 3, ["air", "notice"], 40)]
    p = priority.panel(items, T0)
    scores = [i["score"] for i in p["items"]]
    assert scores == sorted(scores, reverse=True) and len(scores) == 5
    assert p["items"][0]["id"] == "ev1"               # strong, fresh, two families
    assert p["items"][-1]["id"] == "ev5"              # equally strong, but old
    assert len(priority.panel(items * 4, T0)["items"]) == 10
    for i in p["items"]:
        assert {"score", "region", "type", "families", "confidence", "since_first_hours",
                "first_signal", "forecast"} <= set(i)


def test_blocked_region_never_scores():
    assert priority.score(item(1, "high", 3, ["air", "notice"], 0, region="South Asia"), T0) == 0


def test_spawn_creates_a_forecast_only_with_a_basis():
    book = {}
    key, entry = priority.spawn(item(1, "high", 3, ["air", "notice"], 1), T0, p=.3, yes=3, of=10,
                                basis="strikes.json: 3 of 10", by="2027-01-16T00:00+00:00", book=book)
    assert key in book and book[key]["p"] == .3 and book[key]["outcome"] is None
    try:
        priority.spawn(item(1, "high", 3, ["air", "notice"], 1), T0, p=.5, yes=None, of=None, basis="", by="x")
    except ValueError:
        pass
    else:
        raise AssertionError("spawn without a basis must raise")
    try:
        priority.spawn(item(1, "high", 3, ["air", "notice"], 1), T0, p=.3, yes=3, of=10, basis="b", by="x", book=book, key=key)
    except ValueError:
        pass
    else:
        raise AssertionError("a forecast once made is never changed")


# ---- 4. sub-national taxonomy

def test_taxonomy_is_sound_against_the_regions_that_exist():
    tax = subnational.load()
    assert tax and all(k.startswith("sn:") for k in tax)
    assert subnational.validate(tax, set(collect.REGIONS)) == []


def test_bad_taxonomy_is_reported():
    tax = {"x": {"region": "Nowhere", "box": [1, 2, 3, 4], "names": "a"},
           "sn:a": {"region": "Middle East", "box": [3, 2, 1, 4], "names": "("}}
    bad = subnational.validate(tax, set(collect.REGIONS))
    assert any("must start with sn:" in b for b in bad)
    assert any("does not exist" in b for b in bad) and any("well formed" in b for b in bad)


def test_subnational_forecast_settles_at_its_own_granularity():
    tax = subnational.load()
    fc = {"region": "sn:khuzestan", "kind": "strike"}
    assert subnational.district({"lat": 30.2, "lon": 48.7}, tax) == "sn:khuzestan"
    assert subnational.settles(fc, [{"lat": 30.2, "lon": 48.7}], tax) is True
    assert subnational.settles(fc, [{"lat": 35.0, "lon": 51.0}], tax) is False    # Tehran, not the coast
    assert subnational.settles(fc, [], tax) is None                              # unknown stays unknown
    assert subnational.settles({"region": "Middle East"}, [{"lat": 30.2, "lon": 48.7}], tax) is None
    assert subnational.district({"place": "Near the Strait of Hormuz"}, tax) == "sn:hormuz"


# ---- 5. time-to-insight

def test_time_to_insight_measure_and_aggregate():
    m = insight.measure(T0, [T0 + timedelta(hours=2), T0 + timedelta(hours=1)], brief_at=T0 + timedelta(hours=5))
    assert m["lag_hours"] == 1.0 and m["to_brief_hours"] == 4.0 and m["signals"] == 2
    assert insight.measure(T0, []) is None
    rows = [{"source": "adsb.lol", "lag_hours": h, "to_brief_hours": None} for h in (1, 2, 3, 4, 10)]
    a = insight.aggregate(rows)
    assert a["adsb.lol"]["median_lag_hours"] == 3 and a["adsb.lol"]["p90_lag_hours"] == 10
    assert insight.line(a) == "median time-to-insight: 3.0 hours"
    assert insight.line({}) == "median time-to-insight: not known yet"


# ---- 7. entities

TAB = {"actor:irgc": {"kind": "actor", "name": "IRGC", "alias": ["Islamic Revolutionary Guard Corps", "Sepah"]},
       "actor:us": {"kind": "actor", "name": "United States", "alias": ["US", "the US"]},
       "place:natanz": {"kind": "place", "name": "Natanz", "alias": ["Isfahan Nuclear Site"]}}


def test_entities_disambiguate():
    assert entities.resolve("Sepah", TAB) == "actor:irgc"
    assert entities.resolve("Islamic Revolutionary Guard Corps", TAB) == "actor:irgc"
    assert entities.resolve("Isfahan Nuclear Site", TAB) == "place:natanz"
    assert entities.resolve("Some New Group", TAB) is None          # never invented (rule 5)


def test_identity_is_refused():
    for row in ({"kind": "actor", "name": "MR-04", "alias": ["MR-04"]},     # a callsign
                {"kind": "actor", "name": "0x1234abcd", "alias": []},        # a wallet
                {"kind": "actor", "name": "412345678", "alias": []}):        # an MMSI
        try:
            entities.clean(row)
        except ValueError:
            pass
        else:
            raise AssertionError(f"identity not refused: {row}")


def test_edges_and_decay():
    rows = entities.edges([{"at": T0 - timedelta(days=14), "actor": "Sepah", "target": "the US"}], T0, TAB)
    assert {(r["edge"], r["a"], r["b"]) for r in rows} == {("opposed_to", "actor:irgc", "actor:us"),
                                                          ("co_occurred_with", "actor:irgc", "actor:us")}
    assert entities.decay(rows[0], T0) == 0.5                       # one half-life
    assert entities.decay(rows[0], T0 - timedelta(days=14)) == 1.0   # at the moment it was made


# ---- 6. tradecraft metric

BRIEF = {"judgement": "Refuelling planes rose sharply according to tracking site data.", "ids": ["S1"], "why": [{"text": "x", "ids": ["S1"]}],
         "claim": "Officials said strikes may follow", "claim_ids": ["C1"], "other": "An exercise looks similar",
         "what_would_falsify": "No surge in the next reading", "which_factors_were_silent": ["thermal"], "caption": "May be routine."}


def test_tradecraft_score_is_computed_and_never_blocks():
    r = tradecraft.score(BRIEF)
    assert 0 <= r["score"] <= 100 and r["marks"]["sourced"] and r["marks"]["falsifier"]
    assert r["marks"]["silence_shown"] and r["marks"]["claim_not_finding"]
    low = tradecraft.score({"judgement": "Strikes happened because they wanted to.", "ids": ["S1"], "claim_ids": ["S1"]})
    assert low["score"] < r["score"]                     # a poor brief scores lower...
    assert isinstance(low["score"], (int, float))        # ...and is still a number, not a refusal
    assert tradecraft.score(None) is None                # a broken input is no score, never an exception
    assert tradecraft.score(BRIEF)["marks"].keys() == set(tradecraft.STANDARDS)
