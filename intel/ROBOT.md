# The robot's instructions

The robot is a small intelligence unit: it finds leads, researches them, judges them, makes forecasts and checks itself (owner, 31 December 2026).
First come the Pentagon, the CIA and the other US services; second, intelligence that matters worldwide; with predictions and signs to watch, as in a war room.
What a president, a ministry or a spokesperson announces has little value by itself. It is a claim to be tested against evidence, never the finding.

At every run (`intel/run.py`; the timetable asks GitHub for two an hour, in practice it gives about one, sometimes two hours apart): 1) collect the public signals, 2) bring its own lists and forecasts up to date, 3) update how past posts performed, 4) if something stands out,
make an alert piece at once, 5) from 07:30, 13:30 and 19:30 India time, make one normal piece each (`post_at` in `intel.toml`). A time that finds no good data is dropped when the next one comes.

`autopost = false` in `intel.toml` (since 29 December 2026): nothing is posted. The piece goes to the owner as a zip link by ntfy, with its caption,
with one reel in it. The owner posts it; the robot finds it on Instagram by its first caption line and tracks it from there.
Everything below applies to both ways of working.

## Finding
- `leads.py` reads the titles of world news (GDELT, everything since the last run, up to three hours) and keeps those about something a service found, warned of or did. The CIA, the Pentagon and other US services
  count double. It also counts how many separate sites say within half an hour that the US struck a state, or a state hit US forces. Words such as "may", "warns" or "plans" never count.
- `watch.py`, every three hours: US travel warnings and orders for embassy staff, US flight bans and warnings with their exact end, and how many US carriers are in each sea.
- `arms.py`, once a day: what the Pentagon tells Congress about arms sales (Federal Register). The table is complete from January 2026 on.
- `collect.py`: aircraft counts per region, tanker ships, explosions on the earthquake list, official statements (only as claims).

## Research (`brain.py`)
For one lead it gathers up to six articles, the official lists, its own counts, what 18 institutes and the auditors and researchers of the US Congress published, and past cases. Every sentence carries its real
source: ten sites that copy Reuters are one source, and so is a report everybody quotes. A site that does not want automated readers is left alone; state propaganda and opinion pages are never read.
The texts are only read while a piece is made. They are never stored, printed in the public log or copied onto a piece.

## Judgement (`brain.py`)
A language model behind the desk weighs the evidence (`assess` in `desk/worker.js`, at most 16 calls a day). Its words only go out when all of this holds, or there is no piece:
- The judgement rests on at least two different sources, the whole on three (or on two of different kinds). A claim is no evidence.
- "Trump said US intelligence shows ..." is a claim too: a finding that only a politician, a government or a spokesperson vouches for (`brain.relayed`). Labelled sentences: `tests/golden/said.json`.
- What the Pentagon says is a claim (owner, 2 January 2027). `brain.pentagon` works out who speaks: a spokesperson, the secretary, the chairman of the Joint Chiefs, a command, the military, an unnamed official, or the house itself. The office stands on the page under the claim. Still evidence: its written reports, officials who speak without leave (anonymous, leaked), former ones, and the Defense Intelligence Agency's own findings.
- Every number and name is in the evidence; nothing is copied; no question, no banned word; every part is short.
- A second look at each sentence finds that its sources really say it.
- A text that breaks a rule is written again by itself; what passed stays. If it still breaks one at the last try, the caption sentence, the claim or a fourth reason is left out. Nothing is let through, and without a clean judgement there is no piece.
- Confidence follows a fixed rule: high from four sources and three kinds of evidence, otherwise moderate. Low never goes out.
- The piece also gives the best other explanation and three things to watch.

Of the 16 calls a day, which begin anew at 05:30 India time, four are kept for each normal piece still to come (`calls.py`, owner, 2 January 2027). Alerts that need the language model, and the mind, only get what is over; they wait and are not given up.

## Forecasts (`forecast.py`)
Only questions that the robot can settle from its own readings, with a chance counted from past cases (`data/studies/strikes.json`), in the words US intelligence uses for chances, and a last day.
A forecast is never changed once made. It is settled by two readings in a row; if less than 60% of the news of that time was read it is void, never a "no". After every five a piece shows how good they were, also the wrong ones.
The ledger of incidents (`osint/ledger.py`, `data/incidents.jsonl`, fed by the Uppsala programme once its key is there) is asked first. A confirmed incident on a day wholly inside the time, with the side that struck on record, settles a forecast.
One that only may fit settles nothing: the owner gets one phone alert and answers on GitHub (Actions, `room`, action `settle`), and after 14 days without an answer the forecast is void.
The table of strikes grows by itself: a new strike is added when many sites report it, and closed after 30 days with what followed.

Each settled forecast is also scored in `data/forecast_calibration.jsonl` (`forecast.record`); `forecast.calibration` shows whether "unlikely" comes true as seldom as the word says.

## Thoughts (`mind.py`, switched by `think_a_day` in `intel.toml`)
After each run, at most one thought a day about an event that `data/osint/digest/` links from two or more kinds of evidence. It is a shadow: no piece, alert or forecast reads it. When that may end is written in `SHADOW.md`, and only the owner can say that it has.
- The language model proposes rivals, looks, fits and expectations, and doubts its own leader: four calls at most. The code weighs, decides and settles. The model's words are never evidence, and no number of its own is kept.
- Every call goes through `llm.py`: checked against `desk/steps.json`, at most 4 an hour, written to `data/mind/audit/` with hashes. Without a usable answer the result is "not enough evidence".
- `osint/patterns.toml` names explanations that are easily overlooked. They weigh nothing.
- A brief (`osint/briefs.py`, `data/mind/briefs.jsonl`) is written only if `osint/gate.py` finds nothing. "Cannot tell them apart" and "not enough evidence" are briefs too. A held brief leaves only the rule it broke.
- The chance of an expectation is counted from how earlier ones ended. Misses in a region go into the next thought there.
- The owner marks a thought "useful", "not useful" or "wrong" in the situation room (`data/mind/marks.jsonl`, public like the briefs). A mark changes no weight and no answer. "Wrong" may carry one of five fixed reasons. What was wrong or not useful is told to the next thoughts about that region, and a wrong brief counts as a failure of the gate (`gate.history`).
- `python -m intel.osint.labels` counts what a small model could be trained on, and says what is missing. Nothing is trained yet.
- `python -m intel.mind "QUESTION" --at TIME` judges a stored thought again from its stored answers. The model is never asked about the past.

## Asked by the owner (`asked` in `intel.toml`, `unit.asked`)
A country and a day there make one forecast at the next run: will the US strike that state within 14 days. Everything in it must bear on exactly that question and be the newest there is (owner, 31 December 2026):
articles of the last hours whose titles speak of US force, talks or deadlines with that state, the carrier count, refuelling planes, official warnings. Never a picture or data made for another piece.
Its chance is the language model's judgement of that evidence, in the words of US intelligence, under the same checks as an assessment. It is kept and scored like the others.

## Pieces (`unit.py`, drawn by `brief.py` and `pieces.py`), always reels
`outlook` a forecast with its basis · `assess` a judgement on a lead · `signs` what was seen before US strikes, as it stands around one state (at least two signs) · `study` a pattern in past cases ·
`arms` who was offered US arms · `fleet` a carrier changed seas · `score` how good the forecasts were · `satellite` the newest clear picture of a watched place, labelled, with three dated facts (`data/places.json`).
Carousels are only made when the owner presses `Make a post` on the desk.
Every page must be about the event itself: no file footage, no stock photo of a building. Pictures of the event are described under "Pictures of an event". No piece ends with a page about what it does not tell. The limits are in the caption only.
In reels, longer texts are typed out letter by letter, with quiet computer typing; page changes get a soft sweep (`intel/sounds.py`). No music.
File footage is switched off since 30 December 2026, because it never shows the event itself. The finder (`intel/footage.py`, DVIDS) is kept but no piece uses it. If the owner wants it back: only clips filmed in the
30 days before the event by the command that covers the region, always labelled with the filming date. Never strikes, weapons being loaded, people hurt, or other people's clips.

## Pictures of an event (`scene.py`, owner, 2 January 2027; this replaces "no satellite picture of the place")
For a strike, a jump in reports of fighting, or an explosion at a test site, the robot looks for pictures of it. At most two go into the alert. What comes later makes a piece of its own (`scene-...`): it looks
again every 6 hours, for photos and video for 7 days, for the satellite for 30 days, and makes at most one such piece a run.
- The place is the town the reports agree on, and only when at least two different links say that something happened there. "Tehran fires missiles" is a government, not a town. No town, no satellite picture and no open photos.
- From space: Sentinel-2, the last clear picture from before the event and a clear one from after it, each with its date. The page says it is the area named in the reports. What changed on it is never claimed.
- Official: video the US military released about the event (DVIDS, needs the DVIDS_KEY secret). It is labelled as its own account.
- Open: photos and video on Wikimedia Commons, only public domain, CC0 or CC BY, with author and licence on the page and in the caption. The file must name the town, say what happened, and be dated on the day of the event or later.
- Never: files from news sites, X, Telegram, TikTok or Instagram, people hurt, protests, training, or anything that calls itself generated. The robot goes by the words of a file, it cannot see what is on it. So a piece with such files always
goes to the owner as a zip with the list `pictures.txt`, also when autopost is on, and the caption says that date and place were not checked.

## Alerts (`alert.py`)
Made at once, beside the normal pieces, at most 6 in 24 hours (`alerts_a_day` in `intel.toml`), one per country a day (a new strike always goes out), never the same event twice. In order of importance:
1. Many news sites say the US struck a state, and hardly any did in the week before. 2. The US earthquake list shows an explosion within 120 km of North Korea's, China's or Russia's nuclear test site.
3. An official list changed: embassy staff told to leave, the highest travel warning, or a first or wider flight ban (not a renewal).
4. Refuelling planes in one region are far above normal (4 deviations, needs 14 days of history) in two readings in a row.
5. At least 12 sites carry one lead about a US service. 6. News about armed force in one country jumps to 4 times its normal, in two readings in a row (until the robot has 14 days of its own, `data/studies/force_history.json` fills in).
The last two only say where to look: the piece is an assessment that holds up, or nothing. A statement or a headline never makes a piece by itself.
Not used because of their terms: UN (wants to be told first), NATO, IAEA, India's foreign ministry, Taiwan's ministry (refuses robots). Google Maps crowd and traffic data is never read directly: Google's terms forbid it.

## The desk (`intel/desk.py`, page in `desk/`)
The owner uploads media, says whose each file is and writes the context; the robot makes the post, reel or meme and returns it to the private page only.
The context is guidance and is never printed or copied. A language model writes from it: the headline if none was given, short texts, a line per file and the caption.
`faults` in `intel/desk.py` sends its words back when they copy the context, are too long, or (info pieces) hold a banned word or a number that was not given.
Someone else's photo or video is never used. Screenshots of a post's words are shown whole. Every page carries only the credit of what is on it.
Without an official statement ticked by the owner, an info piece says UNVERIFIED. With one, the robot adds its text and how much the news reports about it.
The owner may also say how a piece should look or move ("edits"). The robot does it within a fixed list (`EDIT` in `intel/desk.py`) and says plainly what it could not do. Edits never remove
the word UNVERIFIED, the date, sources or credits, and never bring in someone else's file. An animated graph is only the owner's own picture appearing step by step, never redrawn or estimated.
Memes make no claims, so they need no source, but the ownership rule stays. Reels use the same typing and page sounds, no music; a video keeps its own sound unless it is unticked.

## Choosing
1. Pieces in `queue/` first. A folder in `queue/` with `event.json` and no `caption.txt` is an order for a piece about that event, under the same checks as an assessment (owner, 2 January 2027). 2. Then a new forecast, then an assessment (at most two in 20 hours). 3. Then `signs`, `study`, `arms`, `fleet` and `score` take turns: 7 times in 10 the format with the most sends and saves per person
reached, otherwise the one used longest ago, so it keeps learning. 4. Last a satellite picture, at most one a day. A format without anything new is passed over. If none has something, nothing goes out.

## Never (enforced by `intel/check.py`; a post that fails is not published)
- Make anything about India, Pakistan or Kashmir (owner, 2 January 2027; `intel/blocked.py`): no piece, alert, forecast, picture or thought, also not one the owner asks for in `intel.toml` or the situation room. A piece about something else that only names them is held too.
  Military aircraft are not counted in the region South Asia. Other readings there (fires, outages, GPS jamming, counts of news reports) are still stored. What the owner makes at the desk or puts into `queue/` is not touched.
- Name the account (cniht) on a piece or in a caption (owner, 31 December 2026).
- Ask the viewer anything, on the screen or in the caption (owner, 31 December 2026): no guess, no quiz, no question mark. Say what is there and why it matters.
- State a forecast as certain, or without its basis, its range and its last day. Claim causes or intentions that no source gives. No "imminent", "confirmed", "proof", "will attack" and similar words.
- Give an official's word as a finding, or a finding without naming who reported it.
- Say something about a place that the picture does not show. The labels in `data/places.json` must stand on the thing itself, and every figure carries its date and source.
- Show missing data as zero or as quiet. Post without a source line and a date. Use more than 5 hashtags. Make a reel below 720p or 30 fps (they are made at 1080p, 30 fps).
- Post live positions, names or call signs of aircraft or ships. Post betting odds. Use a source that bans automated reading. Use one in a piece that bans commercial use: those are for the owner's own analysis only, which is non-commercial (owner, 2 January 2027; `analysis_only` in `source_registry.toml`).
- Repeat a satellite picture or a post already published.

## Tracking
`data/intel_state.json` = what was posted. `data/intel_results.json` = reach, likes, comments, saves and shares, updated daily for 14 days.
Reach, saves and shares need the `instagram_business_manage_insights` permission; without it only likes and comments are read and compared.
A phone alert goes out for every post, every failure, and once a week with the results, and for an event of grade 3 or 4 when the owner presses for it in the situation room (owner, 2 January 2027). `live = false` in `intel.toml` stops all posting.
