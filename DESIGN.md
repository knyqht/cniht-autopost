# Signal-to-brief system: design

Status, 2 January 2027: the collectors, the baselines and the linking of signals (A and B) are built and tested in `intel/osint/`.
Everything marked *next* is designed here and not written yet. `.github/workflows/osint.yml` collects into `data/osint/`, by GitHub's timer once an hour and by the desk's timer (`desk/worker.js`) every 15 minutes once that is deployed; each collector keeps to its own timetable. It makes and posts nothing. The live robot (`intel/run.py`) reads of it only the events the owner ordered a piece about in the situation room (`queue/event-.../event.json`), without their grade.

    collectors -> Signal + Provenance -> store -> baseline -> CorrelationWindow -> hypotheses -> gate -> brief -> reel
    [------------------------ built ------------------------]    [------------------- next -------------------]

## 1. Where each module lives

| Module | File | Class or function | State |
|---|---|---|---|
| Signal schema, provenance | `intel/osint/signal.py` | `Signal`, `Provenance`, `Geo` | built |
| Outside calls: retry, rate limit, provenance log, fixtures | `intel/osint/net.py` | `Fetcher`, `Limiter` | built |
| Robust statistics (median/MAD) | `intel/osint/stats.py` | `robust`, `z` | built |
| `source_registry`, `priority_geo` | `intel/osint/source_registry.toml`, `priority_geo.toml`, read by `config.py` | `Registry`, `PriorityGeo` | built |
| Schedules, failure isolation, `dry_run` | `intel/osint/runner.py` | `run`, `due`, `Report` | built |
| Signal and provenance files, heartbeat | `intel/osint/store.py` | `save`, `load`, `State`, `beat`, `health` | built |
| `adsb_military` | `collectors/adsb.py` | `AdsbMilitary` | built |
| `ais_vessels` | `collectors/ais.py` | `AisVessels` | built |
| `proximity_activity` | `collectors/proximity.py` | `ProximityActivity` | built |
| `prediction_markets` | `collectors/prediction.py` | `PredictionMarkets` | built |
| `defense_markets` | `collectors/defense.py` | `DefenseMarkets` | built |
| `satellite_imagery` | `collectors/imagery.py` | `SatelliteImagery`, `tasking_request` | built |
| `narrative_claims` | `collectors/claims.py` | `NarrativeClaims` | built |
| `local_media_notams` | `collectors/notices.py`, `language.py` | `LocalMediaNotams`, `detect`, `Translator` | built |
| `thermal_hotspots`, `cyber_outages`, `navigation_interference`, `ground_movement` | `collectors/thermal.py`, `cyber.py`, `jamming.py`, `ground.py` | `ThermalHotspots`, `CyberOutages`, `NavigationInterference`, `GroundMovement` | built |
| `official_records`, `telegram_public` | `collectors/records.py`, `telegram.py` | `OfficialRecords`, `TelegramPublic` | built, Telegram not allowed |
| Grades of an event | `intel/osint/escalation.py` | `grade` | built |
| Learning from its own readings, once a day | `intel/osint/automations.py`, which calls `digest.py`, `lead_time.py`, `precursors.py`, `reliability.py`, `contamination.py`, `anomaly.py`, `shadow.py` | `before`, `after` | built |
| The owner's list of X accounts | `intel/osint/accounts.py`, `data/accounts.json` | `load`, `rotate`, `resolve` | built, list empty |
| Rolling baseline per (source, signal_type, geo) | `intel/osint/baseline.py` | `BaselineEngine` | built |
| Reports of armed violence | `collectors/reports.py`, `intel/osint/incidents.py` | `ConflictReports`, `kind` | built; both switch themselves on: GDELT when `terms_confirmed` is set, UCDP when its key is there |
| Sources that switch themselves on | `config.py` (`GATE`), `collectors/base.py` (`probe`), `store.py` (`beat`, `health`), `terms.py` | `Registry`, `look` | built |
| Ledger of verified incidents, base rates | `intel/osint/ledger.py`, `data/incidents.jsonl` | `verify_incident`, `add`, `load`, `base_rate` | built, empty until UCDP is on |
| Can a signal stand as it is? | `intel/osint/verify.py` | `check` | built |
| Earlier episodes, fading with time | `intel/osint/episodes.py`, `data/osint/episodes.jsonl` | `update`, `prior` | built |
| 12-hour cross-family window | `intel/osint/correlate.py` | `CorrelationWindow`, `Event` | built |
| Hypotheses | `intel/mind.py`, `intel/llm.py`, `patterns.py`, `patterns.toml` | `think`, `cycle`, `Client`, `fitting` | built, in shadow: nothing uses its results |
| Verification gate | `intel/osint/gate.py` | `problems` | built for briefs of the mind; the checks of pictures and markets in section 7 are not |
| Brief, reel hook, beats | `intel/osint/briefs.py` | `build`, `write` | internal brief built; hook and beats next |

Tests: `tests/test_osint.py`, `tests/test_osint_more.py`, `tests/test_mind.py`, `tests/test_llm.py`, `tests/test_redteam.py`, `tests/test_incidents.py`, `tests/test_ledger.py`, `tests/test_gates.py`. What was added on 2 January 2027, with every source and its terms: `data/osint/ADDITIONS.md`. By hand: `python -m intel.osint --dry-run` (fixtures, no network, no keys), `--list` (what is on, off or lacks a key, or what is wrong with the settings), `--replay DAYS` (judges and links the stored signals again, no network, nothing saved), `--unmatched` (market titles that fit no word list), `--health`, `--digest DAYS` (what changed), `--lead-times`.

## 2. The Signal

`source, signal_type, family, geo, timestamp, observed_value, baseline_value, z_score, direction, confidence, provenance_hash`, plus `unit`, `provenance` (the full records), `flags` and `attributes`.

- **No provenance, no signal.** The constructor raises without at least one record of URL, time, collector, version and the SHA-256 of the raw bytes. `provenance_hash` is that hash, or the hash of the sorted hashes when a signal rests on several payloads; the constructor recomputes it.
- **Unknown stays unknown.** Without a baseline, `baseline_value` and `z_score` are `None` and `direction` is `unknown`. A source that fails gives no signal and a line in the report, never a zero.
- **Confidence** is a fixed product: the source's `reliability` in the registry, times how complete this reading is. It says how far to trust the reading, not how likely an event is.
- **Claims are not evidence.** The family `claim` carries `claim_provenance` and `is_evidence` is false, so `CorrelationWindow` can never count it.
- **Families** are `air, sea, proximity, market, imagery, notice, thermal, cyber, ground, claim`. Prediction and defence markets share `market`, because one headline moves both, so together they are not two independent families.
- **No identities.** Hex codes, call signs, MMSI numbers, ship names and wallets are refused in `attributes`. Only regional counts and shares are kept (the repository is public, and the robot's rules forbid live positions).

## 3. Sources, access and what they cost

"On" needs terms that were read and allow this use. "Off" sources have working code and a fixture, and are switched on in `source_registry.toml`.

| Collector | Source and endpoint | Access | Default | Checked 1 January 2027 |
|---|---|---|---|---|
| adsb | adsb.lol `GET api.adsb.lol/v2/mil` | none (500 requests a day per address) | on | live reply read; ODbL 1.0 |
| adsb | OpenSky `GET opensky-network.org/api/states/all` | OAuth2 client, `OPENSKY_CLIENT_ID`, `OPENSKY_CLIENT_SECRET` | **not allowed** | an automated system needs a written agreement |
| adsb | ADS-B Exchange | paid | not built | |
| ais | Digitraffic `meri.digitraffic.fi/api/ais/v1/locations`, `/vessels`, `/api/port-call/v1/port-calls` | none | on | live reply read; CC BY 4.0; Baltic only |
| ais | AISStream | | **gone** | closed on 31 December 2026 |
| ais | Global Fishing Watch | `GFW_TOKEN` | on, waits for its key | non-commercial only: own analysis, never in a piece |
| ais | BarentsWatch (Norwegian waters) | free OAuth client | not built | terms read: commercial use allowed, credit needed |
| ais | AISHub | only for those who run a receiver | not built | |
| proximity | pentagonpizzaalert.com | none | on | already used by the robot |
| proximity | BestTime `POST besttime.app/api/v1/forecasts/live` | `BESTTIME_KEY`, from $29 a month | off | documents read; path written two ways there, test first |
| proximity | any JSON number (parking and so on), kind `json_number` | per source | none listed | no lawful free source found |
| prediction | Polymarket `gamma-api.../events`, `data-api.../v2/prices-history`, `/v2/trades`, `clob.../book` | none | **not allowed** | no data gathering tools without written consent |
| prediction | Kalshi `external-api-read.kalshi.com/trade-api/v2` `/events`, `/candlesticks`, `/orderbook` | none | **not allowed** | agreement read: only for one's own trading there |
| prediction | Manifold, Metaculus | key | **not allowed** | terms read: non-commercial, no database without permission |
| defense | Alpaca `data.alpaca.markets/v2/stocks/bars`, `/v1beta1/options/snapshots/{symbol}` | `ALPACA_KEY_ID`, `ALPACA_SECRET` | off | shape from documents; terms not read |
| defense | Cboe `VIX_History.csv`, `VIX3M_History.csv` | none | on | live file read; personal, non-commercial use only: own analysis, never in a piece |
| imagery | Copernicus `stac.dataspace.copernicus.eu/v1/search` | none for metadata | on | live reply read |
| imagery | Earth Search `earth-search.aws.element84.com/v1/search`, Sentinel-2 pixels and Landsat metadata | none | on | already used by the robot |
| imagery | SkyFi, Planet | paid, per order | request only | never orders by itself |
| claims | war.gov, White House, UK government, European Commission feeds | none | on | already used by the robot |
| claims | State Department | none | off | refuses GitHub's servers (HTTP 405, 2 January 2027), though it answers elsewhere |
| claims | CIA press releases, `cia.gov/stories/press-releases-and-statements/`, kind `cia_page` | none | on | page and its rules for robots read; a handful a year |
| claims | NSA, DIA, Director of National Intelligence | | not possible | NSA's feed is empty, DIA's answers with nothing, the Director's site refuses robots |
| notices | FAA `tfr.faa.gov/tfrapi/getTfrList` | none | on | live reply read |
| notices | NGA `msi.nga.mil/api/publications/broadcast-warn` | none | off | down (503), field names unconfirmed |
| notices | local RSS, kind `rss_local` | none | none listed | add one after reading its terms |
| claims | Telegram | account, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION` | **not allowed** | built; its terms forbid collecting for use with language models |
| thermal, imagery, ground, claims | NASA FIRMS, Sentinel-1, rail yards, UNHCR, sanctions, contracts, risk index, exercises | none | see `ADDITIONS.md` | 2 January 2027: live replies read |
| cyber, air | IODA, gpsjam.org | none | on | live replies read; used with permission, as told by the owner |
| reports | GDELT events, English and translated, `data.gdeltproject.org/gdeltv2/` | none | off | 2 January 2027: live files read; its terms page is gone, see `terms_note` |
| reports | UCDP candidate events `ucdpapi.pcr.uu.se/api/gedevents/YY.0.M` | `UCDP_TOKEN`, free by e-mail | on from the run after the key is saved | terms read: CC BY 4.0. API down for maintenance; its files of October and November 2026 read instead |
| | ACLED, Liveuamap, adsb.fi, airplanes.live, ReliefWeb, ISW, DeepStateMap, ConflictZone.io, UNOSAT | | not built | reasons under `[refused]` in the registry |
| translation | Workers AI `@cf/meta/m2m100-1.2b` | `CF_ACCOUNT_ID`, `CF_AI_TOKEN` | off | without it, text is marked untranslated and not scored |
| C, E (next) | Claude API, `claude-opus-5-6`, tool use | `ANTHROPIC_API_KEY`, **paid** | | price to be checked before that step |

Keys live in GitHub Secrets and are read from the environment. They are removed from every logged URL and error.

## 4. The first three signals

1. **Military flights surge** (`adsb_military`): per region `military_aircraft`, `tanker_aircraft` and `operator_convergence`, the number of countries whose military is in the box at once. Operators come from the military address blocks in the registry (all that readsb lists) and, because adsb.lol's feed holds only military aircraft, from the blocks ICAO gives to each state (`national_blocks.toml`). A zero can also mean no receivers, so it is flagged and trusted less.
2. **Crowds near the Pentagon** (`proximity_activity`): `venue_busyness`, the mean over reporting places inside radius R, and no reading below three. BestTime brings its own normal for the hour; for the tracker, `BaselineEngine` builds it from the store.
3. **Prediction-market velocity** (`prediction_markets`): `price_velocity` in points an hour over six hours, `volume_hour`, `book_imbalance`. Each is compared with the market's own last seven days by median/MAD. All carry `role = prior_shift`: a price is never read as the chance or the timing of an event.

## 5. Where the order and the robot's standing rules meet

These are decisions, each easy to reverse.

1. **Google Popular Times is not read directly.** Google's terms forbid it and the robot's rules already say so. The tracker (free) and BestTime (paid) take its place.
2. **Prediction markets are off, for another reason than before.** "No betting odds" is a rule about pieces, and `intel/check.py` enforces it there; collecting breaks no rule. Two things still stand in the way. The terms of Polymarket and Kalshi do not allow this use (2 January 2027). And `data/osint/` is public, so writing market titles and moves there is publishing them: before they are switched on, this family needs a private store.
3. **Ships: the Baltic only.** With AISStream gone there is no free feed for Hormuz, Bab el-Mandeb or Taiwan. A new feed is one registry entry, plus a parser if its format is new.
4. **Ship gaps count only inside good reception**, where ships are still heard on all four sides. The first live run showed why: 46 "gaps" in the Northern Baltic were ships leaving receiver range. They need memory of single ships. That memory stays in `.osint_state/`, outside git, and is deleted after 72 hours. On GitHub it would need a private cache, never the repository.
5. **Commercial imagery is never ordered by the system**, because that spends money. Above the threshold it writes a request.
6. **Review queue.** The owner does not approve single posts, so a brief that fails the gate is held with its reason and dropped after 48 hours. It never asks.
7. **Brief schema.** It is to be provided and is not in the repository yet. Step E waits for it.

## 6. Baselines and linking

**BaselineEngine.** Key (source, signal_type, geo). A reading is compared with the medians of earlier days at a similar hour: median and 1.4826 x MAD, with a smallest spread per type under `[baselines]` in the registry. At least 14 such days, at most 60. Signals that bring their own normal keep it. Normals are worked out at every run and never stored.

**Storage.** One line per run in `data/osint/YYYY-MM.jsonl`; each payload's provenance is written once and the signals point to it. Failed calls are kept too. `heartbeat.json` keeps when the last run finished and when each source last gave each kind of signal. `intel.yml` looks at it at every run and sends one phone alert per new fault: no run for 3 hours (GitHub starts an hourly job up to 2.1 hours late), a source unread for 26 hours, or a kind of signal missing for a week. Single ships are not remembered on GitHub, so `loitering` is only read on a computer that keeps `.osint_state/`.

**CorrelationWindow.** Places are linked to their wide region (`inside` in `priority_geo.toml`), then grouped in 12-hour windows that begin every 6 hours, so two signals either side of a boundary still meet. A signal counts with |z| of 3 or more, in a direction that matters for its type, and without a known doubt (`DOUBTFUL` in `correlate.py`). Unusual readings with a doubt are shown beside the event, like claims, and never counted. `at_least` is no such doubt: that count can only be too low. Per family the strongest counts: |z| (at most 10) x confidence x weight of the place; the score is their sum. Escalation needs two evidence families, whatever the score. Claims are shown beside an event and never counted. Worldwide market signals stay by themselves until an event gives them a place.

**Sources that switch themselves on.** The owner does one thing, and the next run of `osint.yml` does the rest. UCDP: save its key as the GitHub secret `UCDP_TOKEN`. GDELT: quote the clause in `terms_note` and set `terms_confirmed = true` in `source_registry.toml`; the flag without the clause is refused, and nothing is read until that is mended. Before its first reading such a source is asked once (`probe`). If that fails it stays off for this run, `ID_probe_failed` stands in `heartbeat.json`, and it is asked again at the next. From the second failure in a row the phone hears of it, once. `python -m intel.osint --dry-run` says which would be on. This is about `conflict_reports` only: the older reading of GDELT in `intel/collect.py` and `intel/leads.py` knows no flag.

**The ledger of incidents.** `data/incidents.jsonl` holds what somebody else has verified, one line an incident, only ever added to. So far only UCDP feeds it. Its months are noted as complete in `data/incidents_covered.jsonl`, because only in a month that was read to its end does "no incident" mean that there was none. Each has `settled_at`, and whoever looks back with `--at` sees only what was there by then. Two things are made of it. A forecast is settled by an incident that fits without a doubt; one that may fit makes it wait for the owner. And `patterns.py` counts from it how often incidents of a pattern's kinds happen in a region, or says "unknown". It raises no confidence. UCDP comes one to two months late, so most forecasts will be settled from the news before it speaks.

**Reports of armed violence.** All sources that go back to journalists (GDELT, UCDP, and ACLED if it ever came) are one family, `report`. So two of them on one strike stay one kind of evidence, by the same rule that makes ten air signals one kind. What is counted are separate stories: copies of one text are put together by the words of their links. A report raises an event only together with a sensor or a notice, and for the mind and for pieces it is a lead, never evidence. GDELT's guess at who did it is never read. Its two vaguest codes, 190 and 192, also catch crime and film news, so an English link must bear them out with a word of armed force. The translated feed always carries a doubt: nobody here can check the translation.

**What can change the weight of a signal.** Verified: a reading that fails `verify.py` is kept, marked `unverified` and not counted. Trusted: a source whose code broke on days of the last 30 counts less at once (`reliability.trust`), never more. Late: a reading belongs to the time it is about (`latency_hours` in the registry says how late is normal), and `CorrelationWindow.back` fetches the readings of that time, up to ten days back.

**Words.** A brief gives the reason for its confidence in one fixed sentence, and a chance by the words of Intelligence Community Directive 203. The gate refuses both in one sentence, a word that does not fit its number, and a reason the rule does not give. After 20 settled expectations for one reading in one region, `mind.corrected` scales the next chance by how the earlier ones turned out; `p_raw` and `p` are both kept. Confidence stays a fixed rule.

## 7. The next modules

**HypothesisEngine.** H1 is the stated objective of a matching claim, if there is one. H2 to Hn come from `patterns.toml` (force-posture signalling, diversion, negotiation leverage, asset protection, testing a response, domestic use). Each lists observables with the direction it expects. Claude proposes wording and picks observables through two tools, `query_signals` and `submit_hypotheses`; it never returns a number. Code scores: support and contradiction weighted by confidence, a missing reading counts for neither. H1 starts level with the others. If the lead over the second is under the margin, the output is `insufficient discrimination`.

**Gate.** Imagery: EXIF, perceptual hash against earlier images, synthetic-artefact heuristics, and a second family in the same place. A plausible place without an event in other data fails. Markets: the collector already measures `top_actor_share` and `round_trip_share`; Kalshi trades are anonymous, so it carries `actor_unknown` and cannot pass alone. Claims: every sentence names a corroborating evidence signal or is labelled `SPECULATIVE`.

**BriefGenerator.** JSON to your schema, then a hook of 8 to 12 words without adjectives (word list and tagger, checked in code) and 3 to 5 beats, each bound to a signal's hash. Labels are copied by code from brief to reel, so wording cannot upgrade them.

Tests still to come with these: the falsification case (H1 false, H2 true) and the gate refusing an uncorroborated image.
