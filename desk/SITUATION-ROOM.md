# The situation room
`/situation` on the desk: what the robot collects, links, alerts on and makes. It reads what the robot wrote down in public and changes nothing. Status 2 January 2027: phases 0 to 2 are built, 3 to 5 are *next*.
It is a page of its own because the desk's tab holds opened media and wipes itself after 30 idle minutes.

## What is shown
Every panel names its files and their age. STALE: no change for 90 minutes, with the file's own timetable beside it. NO DATA: the file is missing, broken, or GitHub did not answer. LAST SEEN: an older copy, and from when.

| Panel | `GET /api/situation/` | Parameters | Reads | Returns beside `files` |
|---|---|---|---|---|
| Top line | `summary` | | `data/osint/YYYY-MM.jsonl`, `digest/`, `data/intel_state.json` | `signals, escalated, alerts, left`, each null without its file |
| Alerts, 24 hours | `alerts` | | `data/intel_state.json`: `posted`, `log` | `rows, diary` |
| Escalated events | `events` | `window` 1h 6h 24h 7d, `grade` 1 to 4 | `data/osint/digest/YYYY-MM-DD.jsonl` | `rows`, and `below`: how many are of a lower grade |
| One event opened | `event` | `region`, `from` | the same and `data/osint/YYYY-MM.jsonl` | `event, evidence, doubted, claims` |
| Signal feed | `signals` | `window, theater, family, type, grade, source, hash, sort, dir, limit` (to 500), `page` | `data/osint/YYYY-MM.jsonl`, `digest/`, `heartbeat.json` | `evidence, claims, silent, totals, total, runs, facets, page, limit` |
| Live robot | `live` | | `data/signals/YYYY-MM.jsonl` | `rows, runs` |
| Briefs | `briefs`, `slide` | `slide`: `piece`, `n` | `queue/`, `data/intel_state.json`, `intel.toml` | `rows, autopost`; `slide` gives a JPEG |
| Forecasts | `forecasts` | `country` | `data/forecasts.json` | `active, score, last` |
| Official record | `watch` | | `data/watch.json`, `data/studies/arms.json` | `travel, flights, fleet, arms` |

An unknown value is a 400, a missing sign-in a 401. Every answer has an ETag.

- **Claims stand below a line**, whatever the order. Counts of news titles are claims too: they tell what was written, not what happened.
- **z-score.** The store keeps readings without it. It is shown when the signal brought its own, or when the digest listed the reading as far from normal. Otherwise: LEARNING (no normal yet; the days are the most there can be), NOT COMPARED (the robot
  has no rule for this kind), or Z NOT STORED (a normal exists, the robot kept no score). "Here or in a place inside it": the digest names only the wide region.
- **Grades** are numbers, because the robot's word for the fourth is banned on pieces. 3 is `probable`. The rail shows 3 and 4 and counts the others.
- **Alerts**: the robot does not store what `alert.find()` returned. The reason is the finder's rule, known from the piece's name, with the piece's first line. Alerts looked into and left are shown with the reason.
- **Settled correctly**: a chance of 0.50 or more and it happened, or less and it did not, as in `intel/forecast.py`.

## What is not shown, and why
- Names, call signs and numbers of aircraft and ships: refused in attributes, cut out of titles. A market's price: only its z-score.
- The caption beyond its first line. A picture of a reel: the repo keeps none. Memes from the desk: they are private.
- No score over several signals, no dismissing, no posting.

## To deploy
`cd desk && npx wrangler deploy`, then open `/situation` on the phone. Watch the CPU time in Cloudflare's numbers on the first day: a first look parses up to a day of readings (about 0.5 MB), the 7-day window several MB. The free plan allows 10 ms a request.
If that is not enough, the next step is one KV copy written by the existing timer (option B of the order).

## Next
Phase 3: health, sources, provenance panel. Phase 4: phone alert and stub for a brief, each done by a GitHub workflow so that the worker still writes nothing. Phase 5: the full self-check.
Later, if wanted: the robot storing its z-scores and days of history, lead times and precursors, which are collected but have no panel.
