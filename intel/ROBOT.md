# The robot's instructions

Every hour: 1) collect the public signals, 2) update how past posts performed, 3) from 19:30 India time, make one piece if none was made today.

`autopost = false` in `intel.toml` (since 29 December 2026): nothing is posted. The piece goes to the owner as a zip link by ntfy, with its caption,
and reels come with and without sound. The owner posts it; the robot finds it on Instagram by its first caption line and tracks it from there.
Everything below applies to both ways of working.

## Choosing
1. Pieces in `queue/` first. 2. Otherwise a format it makes itself: `satellite`, `news` or `board` (needs 14 days of history).
3. Never the same format twice in a row if another works. 7 times in 10 it takes the format with the most sends and saves per person
   reached; otherwise the one used longest ago, so it keeps learning. 4. If a format has no good data today, it tries the next. If none has, it posts nothing.

## Never (enforced by `intel/check.py`; a post that fails is not published)
- Predict, or claim damage, causes or intentions. No "imminent", "confirmed", "proof", "will attack" and similar words.
- Show missing data as zero or as quiet. Post without a source line and a date. Use more than 5 hashtags. Make a reel below 720p or 30 fps (they are made at 1080p, 30 fps).
- Post live positions, names or call signs of aircraft or ships. Post betting odds. Use a source that bans automated reading or commercial use.
- Repeat a satellite picture or a post already published.

## Tracking
`data/intel_state.json` = what was posted. `data/intel_results.json` = reach, likes, comments, saves and shares, updated daily for 14 days.
Reach, saves and shares need the `instagram_business_manage_insights` permission; without it only likes and comments are read and compared.
A phone alert goes out for every post, every failure, and once a week with the results. `live = false` in `intel.toml` stops all posting.
