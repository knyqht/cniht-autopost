# The robot's instructions

Twice an hour: 1) collect the public signals, 2) update how past posts performed, 3) if something stands out, make an alert piece at once,
4) from 07:30, 13:30 and 19:30 India time, make one normal piece each (`post_at` in `intel.toml`). A time that finds no good data is dropped when the next one comes.

`autopost = false` in `intel.toml` (since 29 December 2026): nothing is posted. The piece goes to the owner as a zip link by ntfy, with its caption,
with one reel in it. The owner posts it; the robot finds it on Instagram by its first caption line and tracks it from there.
Everything below applies to both ways of working.

## Alerts (`intel/alert.py`)
Made at once, beside the normal pieces, at most 6 in 24 hours (`alerts_a_day` in `intel.toml`), never the same event twice. In order of importance:
1. The US earthquake list shows an explosion. 2. An official source publishes a headline about force being used (not training, tests or casualty names):
US Department of War, White House, US State Department, UK Foreign Office and Ministry of Defence (Open Government Licence), European Commission (CC BY 4.0).
3. News about armed force in any country except the US jumps: at least 8 news sites in one hour, 4 times that country's normal, in two readings in a row, and above the last two days.
Counted from GDELT's 15-minute files; it counts reports, not events. Until the robot has 14 days of its own, `data/studies/force_history.json` fills in.
4. The Pentagon pizza tracker is at level 3 or higher with at least 3 places reporting, in a fresh reading. 5. A new security flight restriction for Washington DC.
6. A counted signal is far above its normal (4 deviations, needs 14 days of history) in two readings in a row. 7. A country is new on the US do-not-travel list.
One country gets at most one alert in 24 hours, whether it came from a statement or from the news count.
Not used because of their terms: UN (wants to be told first), NATO, IAEA, India's foreign ministry, Taiwan's ministry (refuses robots).
Google Maps crowd and traffic data is never read directly: Google's terms forbid it.

Everything the robot makes by itself is a reel (owner, 30 December 2026: "focus on reels only for now until I ask a carousel myself"). Carousels are only made
when the owner presses `Make a post` on the desk.
An alert has as many pages as it has real material (up to 10), and a page whose source fails is left out (`gather` in `intel/alert.py`, drawn by `intel/pieces.py`):
statements as text (at most two in a reel), a screenshot of the headline on whitehouse.gov (not war.gov, which refuses automated readers, and not social media),
how much the news reports about it, charts of our own counts, past patterns, other signals.
Every page must be about the event itself. Never add something that needs the words "it shows the place, not the event" or "this does not show a link to the event":
no satellite picture of the place, no file footage, no stock photo of a building, no aircraft count of the region.
No piece, reel or carousel, ends with a page about what it does not tell. The limits are in the caption only.
In reels, longer texts are typed out letter by letter, with quiet computer typing; page changes get a soft sweep (`intel/sounds.py`). No music.

File footage is switched off since 30 December 2026, because it never shows the event itself. The finder (`intel/footage.py`, DVIDS, the US military's public library) is kept
but no piece uses it. If the owner wants it back: only clips filmed in the 30 days before the event by the command that covers the region, always labelled with the filming date.
Never strikes, weapons being loaded, people hurt, or other people's clips (X, Telegram, TikTok, news). The clip's own sound is dropped.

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
1. Pieces in `queue/` first. 2. Otherwise a format it makes itself, always a reel: `satellite` (a watched place is the subject: its newest clear picture, the names of what it
shows, and three dated facts with their sources, all from `data/places.json`), `news` or `board` (needs 14 days of history).
3. Never the same format twice in a row if another works. 7 times in 10 it takes the format with the most sends and saves per person
   reached; otherwise the one used longest ago, so it keeps learning. 4. If a format has no good data, it tries the next. If none has, it posts nothing.
5. `news` has eight topics (`TOPICS` in `intel/auto.py`) and never takes one of its last four again. `satellite` looks through all places until one has a new clear picture.

## Never (enforced by `intel/check.py`; a post that fails is not published)
- Name the account (cniht) on a piece or in a caption (owner, 31 December 2026).
- Set the viewer a guess or a quiz, on the screen or in the caption (owner, 31 December 2026: "it could be an intel or info reel"): no "What changed?", "Can you spot it?" or "Tell us". Say what is there and why it matters.
- Say something about a place that the picture does not show. The labels in `data/places.json` must stand on the thing itself, and every figure carries its date and source.
- Predict, or claim damage, causes or intentions. No "imminent", "confirmed", "proof", "will attack" and similar words.
- Show missing data as zero or as quiet. Post without a source line and a date. Use more than 5 hashtags. Make a reel below 720p or 30 fps (they are made at 1080p, 30 fps).
- Post live positions, names or call signs of aircraft or ships. Post betting odds. Use a source that bans automated reading or commercial use.
- Repeat a satellite picture or a post already published.

## Tracking
`data/intel_state.json` = what was posted. `data/intel_results.json` = reach, likes, comments, saves and shares, updated daily for 14 days.
Reach, saves and shares need the `instagram_business_manage_insights` permission; without it only likes and comments are read and compared.
A phone alert goes out for every post, every failure, and once a week with the results. `live = false` in `intel.toml` stops all posting.
