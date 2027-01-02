# The situation room
`/situation` on the desk: what the robot collects, links, alerts on and makes. It reads what the robot wrote down in public and writes nothing. Two buttons start a workflow on GitHub. Status 2 January 2027: phases 0 to 5 are built and deployed (17:01 UTC). Steps 3 and 4 under "To deploy" are still open.
It is a page of its own because the desk's tab holds opened media and wipes itself after 30 idle minutes.

## Two views
**Simple** opens first: one sentence on what stands out, four numbers, and pictures. **All details** holds the panels below. The browser remembers the choice; a link to the signal feed opens the details.
- **Three colours, three kinds**: blue was measured or stands in an official list, amber is what news sites say, pink is what the robot estimates. No picture holds two kinds. The colours were checked for colour-blind readers.
- **The sentences are fixed rules over counts** (`sentences()`), no model writes one. News stands out when two readings in a row have 10 sites or more and three times the middle value of 3 days.
- **An alert that rests on news or a statement is shown without its headline**, with CLAIM and the line "The robot has not seen it itself".
- **A line breaks where a reading is missing.** The middle value is the median of the 3 days without the newest reading. It is no normal: that needs 14 days (`intel/osint/baseline.py`).
- India, Pakistan and aircraft counts of South Asia are left out, as in `intel/blocked.py`.
- Every line has its numbers as a table, a readout under the finger or pointer, and works with the arrow keys.

## What is shown, and from where
Every panel names its files and their age. STALE: no change for 90 minutes. NO DATA: the file is missing, broken, or GitHub did not answer. LAST SEEN: an older copy, and from when.

| Panel | `GET /api/situation/` | Parameters | Reads | Returns beside `files` |
|---|---|---|---|---|
| Top line | `summary` | | `data/osint/YYYY-MM.jsonl`, `digest/`, `data/intel_state.json` | `signals, escalated, alerts, left`, each null without its file |
| Alerts, 24 hours | `alerts` | | `data/intel_state.json`: `posted`, `log` | `rows, diary` |
| Escalated events | `events` | `window` 1h 6h 24h 7d, `grade` 1 to 4 | `data/osint/digest/YYYY-MM-DD.jsonl`, `queue/`, `data/intel_state.json` | `rows`, each with its `brief`, and `below`: how many are of a lower grade |
| One event opened | `event` | `region`, `from` | digest and `data/osint/YYYY-MM.jsonl` | `event, evidence, doubted, claims` |
| Signal feed | `signals` | `window, theater, family, type, grade, source, hash, sort, dir, limit` (to 500), `page` | `data/osint/YYYY-MM.jsonl`, `digest/`, `heartbeat.json` | `evidence, claims, silent, totals, total, runs, facets, page, limit` |
| Provenance, at the side | `provenance` | `id`, as in every row | `data/osint/YYYY-MM.jsonl` | `signal, run, hash, joined, payloads, fixture, flags, attributes` |
| Live robot | `live` | | `data/signals/YYYY-MM.jsonl` | `rows, runs` |
| Lines of the simple view | `trends` | | `data/signals/YYYY-MM.jsonl`, 3 days | `aircraft, ships, regions, news, since, learning` |
| System health | `health` | | `heartbeat.json`, `data/signals/`, `digest/` (7 days), `baseline_alerts.jsonl`, `data/intel_state.json`, GitHub's list of runs | `workflows, sources, whole, counted, shifts, broke` |
| Briefs | `briefs`, `slide` | `slide`: `piece`, `n` | `queue/`, `data/intel_state.json`, `intel.toml` | `rows, autopost`; `slide` gives a JPEG |
| Forecasts | `forecasts` | `country` | `data/forecasts.json` | `active, score, last` |
| Thoughts about linked events | `mind` | | `data/mind/state.json`, `briefs.jsonl`, `marks.jsonl` | `said, record, rows`, each row with `evidence` and `claims` apart and the owner's `mark`; a held brief has only `held` |
| Official record | `watch` | | `data/watch.json`, `data/studies/arms.json` | `travel, flights, fleet, arms` |

`POST escalate` and `POST stub`, each with `{region, from}`: 202 `{handed}` when GitHub took it, otherwise 400, 404, 409 or 503 with the reason. An unknown value is a 400, a missing sign-in a 401.

`POST mark` with `{thought, mark, why}`, the mark one of `useful`, `not useful`, `wrong`, and `why` only with `wrong`, one of five fixed reasons or left out: the same answers. `room.yml` adds it to `data/mind/marks.jsonl`, which is public like the briefs; the last mark counts. It writes no diary line and changes no weight.

- **Claims stand below a line**, whatever the order. Counts of news titles are claims too.
- **z-score**: shown when the signal brought its own or the digest listed it as far from normal. Otherwise LEARNING (no normal yet), NOT COMPARED (no rule for this kind) or Z NOT STORED.
- **Grades** are numbers, because the robot's word for the fourth is banned on pieces. 3 is `probable`. The rail shows 3 and 4 and counts the others.
- **Health**: a source is FAILING when its last try gave nothing or it was not read for 26 hours. Uptime is counted from the digest, which begins on 2 January 2027. Only `osint.yml` writes a `heartbeat.json`; it is asked for 96 runs a day, not 24, so "under 20" means it nearly stands still. Faults are the diary's lines with "broke" or "failed", and "did not work" or "could not", which is how `intel/run.py` words the same thing.
- **Escalate to ntfy** (grade 3 and 4) and **Brief this event** start `.github/workflows/room.yml`. "Brief this event" is an order for a piece. It looks the event up again in `data/osint/digest/` (`intel/room.py`), sends the alert or makes `queue/event-.../`, and writes a diary line, also when it failed. The page says only that it was handed over; the diary line says what was done.
- **An ordered piece** is made at the robot's next normal time (`post_at`), after approved pieces and before its own ideas, and takes that time's place. It is an assessment: at least three sources, or two of different kinds, and the judgement must rest on a reading of the event. Readings with a known doubt, markets and the grade are not used. After three tries, or 48 hours after the event ended, it is given up, with a diary line and a message to the phone. The card says ORDERED until then.
- **The diary line can be lost.** It waits for `intel.yml`, because both write the same file. GitHub keeps one waiting job per group: a newer one cancels it, and it can in turn cancel a waiting run of `intel.yml`, whose next start follows within about an hour. The alert or the folder is made all the same.

## On GitHub Pages, without Cloudflare
`.github/workflows/pages.yml` publishes the same page after every run of `osint`, `intel` and `room`, with a copy of the files it reads (`desk/pages/build.mjs`) and with what GitHub's API said at that moment (`github.json`).
- **To switch it on:** Settings, Pages, Source "GitHub Actions", then run `pages` once. Until then the workflow publishes nothing.
- **Anybody can open it.** Everything in it is public in this repository already. Search engines are asked to stay away, which is a request and no lock.
- **The buttons start nothing:** a public page can hold no key. They say what to enter under Actions, `room`, "Run workflow".
- The head says how old the copy is, and STALE COPY after 90 minutes. The run list under "System health" is as old as the copy.
- `build.mjs` stops with an error when `situation.html` or `situation.js` changed in a place it relies on. The desk itself (uploads, memes, the language model) stays on Cloudflare.

## What is not shown, and why
- Names, call signs and numbers of aircraft and ships: refused in attributes, cut out of titles and addresses. A market's price: only its z-score.
- The payload of a signal: the repo keeps its hash and size only, so there is no "show payload" button.
- The caption beyond its first line, a picture of a reel (the repo keeps none), memes from the desk (private).
- A piece about the same region as the brief of an event: that would be a guess. Only a piece under the event's own name counts.
- No score over several signals, no dismissing, no posting.

## To deploy
1. Merge, so that `room.yml` is on `main`. Before that the buttons answer that GitHub did not take it.
2. `cd desk && npx wrangler deploy`, then open `/situation` on the phone. No new secret: `WAKE_TOKEN` and `NTFY_TOPIC` are there.
3. Press "Escalate to ntfy" on the first event of grade 3 and see that the phone rings and the diary line comes.
4. Watch the CPU time in Cloudflare's numbers on the first day: a first look parses up to a day of readings (about 0.5 MB), the 7-day window several MB, and the free plan allows 10 ms a request. If that is not enough: one KV copy written by the existing timer.

## Absent, could be added
A `heartbeat.json` for `intel.yml`, stored z-scores and days of history, panels for lead times, precursors and missing signals.
