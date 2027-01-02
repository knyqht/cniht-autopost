# What was added on 2 January 2027

28 new sources: 17 on (three of them wait for a key), 11 off with the reason beside them. The use is non-commercial, for the owner's own analysis (owner, 2 January 2027). 22 new kinds of signal, 8 automations. Everything only collects: no piece is made from it, and the live robot does not read it.
No rule of `intel/ROBOT.md` was changed. None of the new code asks a language model.

## New sources

`floor` is the smallest spread that makes sense for a kind of signal. It was set by judgement, and every kind is "learning" until it has 14 different days of its own past; until then it raises nothing.

| id | collector | kind | on | emits | floor | trust | keys | terms |
|---|---|---|---|---|---|---|---|---|
| faa-launches | local_media_notams | notam_launch | **yes** | launch_window | 0.5 | 0.85 | none | US public domain |
| firms | thermal_hotspots | firms_thermal | **yes** | thermal_cluster | 3.0 | 0.85 | none | NASA open data, shared without restriction; credit NASA FIRMS |
| sentinel-1 | satellite_imagery | stac_sar | **yes** | sar_change | 0.03 | 0.85 | none | free and open, credit Copernicus |
| rail-yards | satellite_imagery | stac_rail | **yes** | rail_movement | 0.03 | 0.8 | none | free and open, credit Copernicus |
| gfw-ships | ais_vessels | gfw_ais | **yes**, waits for its key | dark_gaps, vessels_moving | 2.0, 5.0 | 0.75 | GFW_TOKEN | CC BY-NC 4.0: for the owner's own analysis only, never in a piece; credit Powered by Global Fishing Watch |
| gfw-night-lights | ais_vessels | gfw_viirs | **yes**, waits for its key | dark_vessel_density | 3.0 | 0.65 | GFW_TOKEN | CC BY-NC 4.0: for the owner's own analysis only, never in a piece; credit Powered by Global Fishing Watch |
| ioda | cyber_outages | ioda_outage | **yes** | internet_outage | 1.0 | 0.8 | none | used with permission of Georgia Tech (IODA), as told by the owner on 2 January 2027 |
| eurepoc | cyber_outages | eurepoc | no | cyber_incident | 1.0 | 0.8 | none | CC BY-NC 4.0: the licence allows the owner's own analysis, but no address with a current file was found |
| gpsjam | navigation_interference | gpsjam | **yes** | gps_jamming | 1.0 | 0.7 | none | used with permission of the maker of gpsjam.org, as told by the owner on 2 January 2027 |
| unhcr | ground_movement | unhcr_flow | **yes** | refugee_flow | 100.0 | 0.8 | none | CC BY 4.0, UNHCR Operational Data Portal |
| ofac | official_records | ofac_sanctions | **yes** | sanction_designation | 2.0 | 0.95 | none | US public domain |
| uk-sanctions | official_records | uk_sanctions | **yes** | sanction_designation | 2.0 | 0.95 | none | Open Government Licence 3.0 |
| eu-sanctions | official_records | eu_sanctions | no | sanction_designation | 2.0 | 0.95 | none | NOT READ: no licence found |
| uk-contracts | official_records | ocds_awards | **yes** | procurement_award | 3.0 | 0.9 | none | Open Government Licence 3.0 |
| eu-contracts | official_records | ted_awards | **yes** | procurement_award | 3.0 | 0.9 | none | notices may be reused freely, also commercially (ted.europa.eu/en/legal-notice) |
| us-contracts | official_records | dod_awards | no | procurement_award | 3.0 | 0.9 | none | US public domain |
| gpr | official_records | gpr_index | **yes** | gpr_shift | 10.0 | 0.8 | none | CC BY, Dario Caldara and Matteo Iacoviello |
| us-exercises | narrative_claims | exercise_announcement | **yes** | exercise_announcement | 1.0 | 0.95 | none | US public domain |
| uk-exercises | narrative_claims | exercise_announcement | **yes** | exercise_announcement | 1.0 | 0.95 | none | Open Government Licence 3.0 |
| nato-exercises | narrative_claims | exercise_announcement | no | exercise_announcement | 1.0 | 0.95 | none | NOT READ: the terms page was not found |
| eurocontrol-notams | local_media_notams | notam_eurocontrol | no | airspace_closure | 2.0 | 0.85 | none | NOT READ: needs an account or a permission, address unconfirmed |
| uk-notams | local_media_notams | notam_caa | no | airspace_closure | 2.0 | 0.85 | none | NOT READ: needs an account or a permission, address unconfirmed |
| india-notams | local_media_notams | notam_dgca | no | airspace_closure | 2.0 | 0.85 | none | NOT READ: needs an account or a permission, address unconfirmed |
| japan-notams | local_media_notams | notam_jcab | no | airspace_closure | 2.0 | 0.85 | none | NOT READ: needs an account or a permission, address unconfirmed |
| taiwan-notams | local_media_notams | notam_caa_tw | no | airspace_closure | 2.0 | 0.85 | none | NOT READ: needs an account or a permission, address unconfirmed |
| eia-brent | defense_markets | eia_spot | **yes**, waits for its key | commodity_price | 1.0 | 0.85 | EIA_API_KEY | US public domain, credit EIA |
| sovereign-cds | defense_markets | sovereign_cds | no | sovereign_cds | 2.0 | 0.8 | CDS_API_KEY | NOT READ: needs a contract |
| telegram | telegram_public | telegram_public | no | telegram_mention | 2.0 | 0.3 | TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_SESSION | NOT ALLOWED: no collecting of content for use with language models (read 2 January 2027) |

Gone, and marked so in the registry (`[gone]`, shown by `--list`): AISStream (closed on 31 December 2026) and AISHub (only for those who run a receiver).

## New kinds of signal

| signal | family | floor | a fall counts too | flags seen | can raise an event |
|---|---|---|---|---|---|
| tanker_orbit | air | 0.7 | no | none | yes |
| isr_loiter | air | 0.7 | no | none | yes |
| squawk_event | air | 0.67 | no | none | yes |
| sts_event | sea | 1.0 | no | sanctions_risk | yes |
| launch_window | notice | 0.5 | no | none | yes |
| aggregate_prior | market | 0.5 | yes | actor_unknown, single_actor | yes, not when flagged |
| thermal_cluster | thermal | 3.0 | no | fire_or_flare_possible | no: always doubtful, shown beside an event |
| sar_change | imagery | 0.03 | no | speckle_or_wind_possible | no: always doubtful, shown beside an event |
| rail_movement | imagery | 0.03 | no | season_shadow_or_haze_possible | no: always doubtful, shown beside an event |
| dark_vessel_density | sea | 3.0 | no | small_boats_need_not_send | no: always doubtful, shown beside an event |
| airspace_closure | notice | 2.0 | no | none | yes |
| internet_outage | cyber | 1.0 | no | single_provider_outage_possible | yes, not when flagged |
| cyber_incident | cyber | 1.0 | no | none | yes |
| gps_jamming | air | 1.0 | no | none | yes |
| refugee_flow | ground | 100.0 | yes | none | yes |
| commodity_price | market | 1.0 | yes | none | yes |
| sovereign_cds | market | 2.0 | no | none | yes |
| sanction_designation | claim | 2.0 | no | none | no: a claim |
| procurement_award | claim | 3.0 | no | none | no: a claim |
| exercise_announcement | claim | 1.0 | no | none | no: a claim |
| gpr_shift | claim | 10.0 | yes | none | no: a claim |
| telegram_mention | claim | 2.0 | no | none | no: a claim |

Counts only. Aircraft, ships, people, firms and channels are never named; `Signal` refuses such fields and a test checks the output. Loops, loiterers and ships side by side need the memory of single aircraft and ships in `.osint_state/`, which GitHub does not keep, so **`tanker_orbit`, `isr_loiter` and `sts_event` only work on a computer that keeps that folder**.

## Automations

All are called by `intel/osint/automations.py` after a saved run. A fault in them is printed and never costs the readings.

| What | File, function | Reads | Writes, in `data/osint/` | When |
|---|---|---|---|---|
| What changed | `digest.py`, `compare` | this run and the one before | `digest/YYYY-MM-DD.jsonl`, `digest/last.json` | each run |
| How far an event has come | `escalation.py`, `grade` | the linked signals | in the digest | each run |
| Who fell silent when it mattered | `shadow.py`, `update` | the last 14 days | `missing_signals.jsonl` | when an event climbs to two kinds of evidence |
| How long before an event | `lead_time.py`, `update` | the digest, `data/studies/strikes.json`, the robot's earthquake readings | `lead_times.jsonl`, `lead_times_summary.json` | daily, summary monthly |
| In which order | `precursors.py`, `update` | `lead_times.jsonl` | `precursors.jsonl` | when there is a new event |
| Has normal itself moved | `contamination.py`, `update` | 60 days | `baseline_alerts.jsonl`, signal `baseline_shift` | daily |
| Sources that agree too well | `anomaly.py`, `suspects` | 60 days of digest | `digest/last.json`, flag `source_anomaly` | daily |
| How far to trust each source | `reliability.py`, `update` | 30 days of digest | `source_reliability.json`, a recommendation nobody applies but you | monthly |

Also new: `accounts.py` with `data/accounts.json` (empty), and the commands `--digest DAYS` and `--lead-times`.

## Tested

| Command | Result |
|---|---|
| `python -m unittest tests.test_osint` | 94 tests, all pass |
| `python -m unittest tests.test_osint_more` (new) | 34 tests, all pass |
| `python -m unittest tests.test_unit`, `tests.test_desk` | 52 and 42, all pass |
| `python -m unittest tests.test_intel` | 70 tests, 7 fail. The same 7 fail on `main` without this work |
| `python -m intel.osint --dry-run`, and `--only` for each of the 14 collectors | every source gives signals |
| one real run with `--save`, before IODA and gpsjam were on, into an empty folder | 25 seconds of the 5 minutes allowed; 9 of the 12 new sources gave signals, 3 had nothing to say yet (below) |
| each new source that could be reached, read for real | FIRMS, Sentinel-1, rail yards, IODA, gpsjam, UNHCR, OFAC, UK and EU sanctions, UK and EU contracts, risk index, US and UK exercises, FAA launches |

Nothing to say yet in that run: OFAC and UNHCR need a second look on a later day to tell what is new, so their signals were only seen on test data; the British feed had no recent exercise. Of four rail yards, one had two clear pictures: winter clouds.

The real run found what test data had hidden: ships newly listed by OFAC were refused by the guard against identities. Testing found that a source that had just spoken was listed as silent. Both are fixed and covered by tests.

## Could not be confirmed

- **Global Fishing Watch, EIA, Telegram**: never tried, for want of a key. Their readers follow documents.
- **EuRepoC**: its address is a web page without a file; the files linked there are from 2023, too old for the reader.
- **Foreign notices to pilots (5)**: no address that serves a program was found. The reader understands the international way of writing notices, tested on invented text only.
- **NATO exercises**: no feed found; the address in the registry is a placeholder that is switched off.
- **US defence contracts**: the feed works, the pages it points to refuse robots (HTTP 403).
- **Alpaca**: its address could not be reached from where this was built, so its format still rests on documents. **Cboe**: on since 2 January 2027, for the owner's own analysis; its file was read for real.
- **Terms seen as quoted by a search engine, not on the page itself**: NASA FIRMS, the EU's contract notices, Telegram. Open the first two once: earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance and ted.europa.eu/en/legal-notice.
- **adsb.lol, Digitraffic**: unreachable from where this was built; `squawk_event` and the changed ship code were tested on test data only.

## Left for you, in this order

1. **Ask for permission or find the terms.** Each is one line in `source_registry.toml` afterwards. Most useful first:
   1. Done: gpsjam.org and IODA said yes. Keep both answers, and check them for conditions.
   2. Done: Global Fishing Watch allows the owner's non-commercial analysis. Only the key is missing.
   3. EU sanctions list (works now): its licence, data.europa.eu.
   4. EuRepoC: ask for the address of a current file, eurepoc.eu/contact. The licence is no obstacle.
2. **Free keys**, as GitHub secrets: Global Fishing Watch `GFW_TOKEN` (globalfishingwatch.org/our-apis/tokens), oil price `EIA_API_KEY` (eia.gov/opendata/register.php). Telegram (my.telegram.org) only if it allows this in writing.
   A new secret must also be named under `env:` in `.github/workflows/osint.yml`; these two are.
3. **The list of X accounts.** Give Grok the text below, put the answer into `data/accounts.json`, run `python -m intel.osint.accounts --resolve`.
   > List up to 60 X accounts that are first with verifiable news on military action in the Middle East, Eastern Europe, Taiwan and the Red Sea. Only institutions, newsrooms, and analysts or journalists who publish under their own name as their work. No private persons, no anonymous accounts. Answer as JSON: {"accounts": [{"handle": "without @", "entity": "who it is", "kind": "official, media, analyst or institute", "why": "what it was first or right about, in one sentence", "regions": ["Middle East"], "added": "today, YYYY-MM-DD", "review_by": "30 days later"}]}. Region names must be exactly: Middle East, Eastern Europe, Taiwan and East Asia, East Africa and Red Sea, South Asia, Northern South America, Caribbean and Florida, Northern Europe, Worldwide.
4. **What costs money.** Nothing was bought. Prices not named here were not checked.

   | Service | Adds | Cost | Replaces |
   |---|---|---|---|
   | BestTime | crowds at named places near the Pentagon with their normal hour | from $29 a month (seen 1 January) | the free tracker as only source |
   | Alpaca | arms makers against the market, options | has a free plan; terms not read | nothing |
   | Cboe | fear index, near against far | the free file is used for own analysis; commercial use needs a licence | nothing |
   | Sovereign default insurance (S&P, ICE) | what markets charge for a state's default | on request | nothing |
   | X interface | reading posts | not built, by your order | nothing |
5. **`.gitignore`**: `.osint_state/` is in it, checked. It now also holds numbers of ships on sanctions lists. Keep it out of git.

## What I could not do

- **AIS away from the Baltic, and NOTAMs outside the US**: no free source that may be used.
- **Telegram mentions**: built, but its terms forbid this use, non-commercial or not.
- **UNHCR per border**: it publishes Sudan and Afghanistan as totals, not per crossing. New figures come every few weeks, so its normal takes months to learn. Radar comes every 12 days and takes about half a year.
- **Heat and radar never raise an event.** They cannot tell a strike from a burning field, or a parade from wind, so they are shown beside an event.

## Proposed amendments to rules (none made)

1. *Memory of single ships and aircraft on GitHub.* Today: only in `.osint_state/`, never on GitHub. Proposal: keep that folder in an Actions cache, encrypted with a key from the secrets and deleted after 72 hours. Why: three new signals would then work without your computer. Against: caches of a public repository can be read by its workflows, so without encryption this must not be done.
2. *"Two independent sources for a judgement."* No change needed: `probable` and `confirmed` only add steps above it.
