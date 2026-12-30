# Instagram philosophy auto-poster

Four reels a day: 07:30, 13:30, 19:30 and one around midnight, India time (set in `config.toml`). Each piece pairs a quote from a public-domain
translation of a classic philosophy book with an original low-poly 3D scene in a PS2-era style. The same
character appears in every piece: walking, sitting on a bench, drinking tea, petting a cat or fox, feeding
ducks, bird watching, or at his computer or window indoors, across seasons and weather.
Reels animate him and the scene (typewriter text, rain, snow, leaves, birds) with music and sound effects.

## Setup

1. **Instagram account**: switch it to Professional (Creator or Business).
2. **Meta app**: at developers.facebook.com create an app, add the *Instagram* product
   ("API setup with Instagram login"), add your account, and generate a token with
   `instagram_business_basic` and `instagram_business_content_publish`.
   Note the Instagram user ID shown there.
3. **GitHub repo**: push this folder to a **public** repo (images are served from it to Instagram).
4. **Repo secrets** (Settings → Secrets and variables → Actions):
   - `IG_USER_ID`: the Instagram user ID
   - `IG_ACCESS_TOKEN`: the long-lived token
   - `GH_PAT`: a fine-grained GitHub token for this repo with *Secrets: read and write*
     (used weekly to refresh the Instagram token)
   - If your token starts with `EAA` (Facebook-style login), also add `FB_APP_ID` and
     `FB_APP_SECRET` from the Meta app dashboard → App settings → Basic.
5. Edit `config.toml`: `handle`, `timezone`, `slots`, hashtags.
6. Test: Actions → autopost → Run workflow, with `force` = `post` (then `reel`).

After that, the hourly schedule posts at each slot automatically.

## Music

Reels mix two sources:
- tracks you drop into `audio/library/` (royalty-free only: e.g. Pixabay Music, or tracks you generate)
- generated music (lofi, piano, ambient, dramatic strings), picked by mood, used by chance (`music_library_chance`)

Every reel also gets sound that matches the scene. Wind, rain, thunder, water, campfire, footsteps and the
computer are generated. Animal voices (birdsong, crickets, frogs, owl, ducks, a cat's meow and purr) and the train
only ever come from real recordings in `audio/sfx/`, named `<kind>-NN.ogg` (kinds: birdsong, crickets, frogs,
owl, duck, meow, purr, ducks, train). If there is no recording for an animal, it stays silent rather than fake.
Swords, voices, breathing, falls, water and fire are real recordings too (steel, effort, pain, cry, dying, breath, sigh, splash...;
a kind ending in `b` is the rival's voice). Each sound is timed to the move on screen.

## Scenes and seasons

Scenes: house, cabin, fox, fox at a fence, lighthouse, boat, windmill, stone bridge, pier, tent with a campfire,
a little train, an empty bench under a tree, a castle, a sword in a stone, a waterfall, ruins, a great old tree,
a field of flowers, a village, paper lanterns over a lake, or a cozy room at night. The land itself (forests, peaks,
lakes with reflections, flowers, grass in the wind) is painted in `autopost/nature.py`. The rest are game-like worlds:
- Caves (`autopost/caves.py`), kept a little rare: glowing gems, a dragon asleep on gold, giant mushrooms,
  a gate whose runes light up, a river of lava. The knight walks through with a torch.
- Other-worlds (`autopost/realms.py`): a castle on floating islands, a whale of stars over a still sea, a ring of
  stone with a galaxy inside.
- The knight's own scenes, the biggest share.

The knight (`autopost/knight.py`) has a jointed body in blackish armour and a plain helmet that always hides his face.
No crosses or religious signs. His scenes:
- Fights (`knight_scenes.py`), different every time, with wounds, dripping blades and one of five endings: `mercy`, `win`,
  `rise` (cut down, he gets up and walks on), `fists` (both swords lost), `slain`.
- `stream` (he drowns), `farewell` (he dies with his cat in his lap), `vista` (a sword through his heart, a huge sky).
- Calm: `lapcat`, `fishing`, `campfire`, `rest`, `knight_room` (at his computer).
- The princess (`princess.py`): he loves her but is sworn to something higher, shown as a beacon burning on a far mountain.
  `parting` (their hands slip apart and he goes), `balcony` (she lets her ribbon fall to him), `memory` (alone at his
  fire he sees her in the sparks).
- Nights when she comes to him made of light (`visions.py`): `embrace`, `mist`, `shield` (a mother and child, the life
  he gave up), `tomb`, and one evening when she is really there, `solace`.
- Him alone (`vigils.py`): `butterfly` (it wakes him in a ruin), `flower` (held up to the moon), `farlight` (he waves a
  burning branch at her window), `valley` (the village goes to sleep, light by light), `oak` (a year passes over him).

People are drawn on a grid twice as fine as the scenery (`FINE` in `autopost/pixels.py`), so they stay sharp.

Each quote's `knight` list in `data/quotes.json` names the scenes that suit what it says; a new quote should get one.
Quotes can also suggest worlds with an optional `worlds` field (dungeon, knight, realm, castle).
The camera and the blood are in `autopost/stagecraft.py`.
Background effects (`autopost/effects.py`): embers, sparkles, dust motes, fog, light rays.
Seasons: spring (blossom), summer, monsoon (rain, frogs), autumn (red and gold leaves), winter (snow).
Half the reels follow the real Indian season for the month; the rest pick any season.

## Reach

Instagram ranks reels mainly on watch time, sends (DM shares) and likes, and favours original content.
The quote starts typing in the first second and the author's name fades in under it; reels run 17 to 25 s so
the quote and scene can breathe; the text fades at the end so the loop restarts cleanly; captions ask for a
send and a comment. Instagram allows at most 5 hashtags:
4 from `config.toml` plus the author.

## Local preview

```
pip install --require-hashes -r requirements.lock
python -m autopost preview --n 6
```

Files land in `previews/` with their captions.

## Quotes

`data/quotes.json`. Only use public-domain translations (pre-1929 in the US).
Every quote is copied word for word from its book on Project Gutenberg. `python tools/check_quotes.py` compares
each one with the book (plain texts kept outside git) and must pass before new quotes are pushed; the editions it
allows are listed at its top. Your phone gets an alert when 40, 20 and 8 unused quotes are left.
Nietzsche's English quotes use the Common, Zimmern, Ludovici and Kennedy translations (1907 to 1911);
Kierkegaard's use L. M. Hollander's *Selections* (1923), the only pre-1929 English translation.
Fields: `id`, `text`, `author`, `work`, `translator`, `moods`
(golden, sunset, dusk, night, dawn, overcast, autumn), and optional `subjects`
(house, cabin, fox, fox_fence, lighthouse, boat, tree_figure, figure, none).
