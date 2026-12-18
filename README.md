# Instagram philosophy auto-poster

Fifteen reels a day, 10 by day and 5 at night (times in `config.toml`). Each piece pairs a quote from a public-domain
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

Every reel also gets generated sound effects that match the scene: wind, birds, crickets, rain and thunder,
water and ducks, a cat's meow and purr, footsteps, computer hum and typing, a mug, plus a low boom at the start
and a swell as the quote finishes.

## Local preview

```
pip install -r requirements.txt
python -m autopost preview --n 6
```

Files land in `previews/` with their captions.

## Quotes

`data/quotes.json`. Only use public-domain translations (pre-1929 in the US).
Fields: `id`, `text`, `author`, `work`, `translator`, `moods`
(golden, sunset, dusk, night, dawn, overcast, autumn), and optional `subjects`
(house, cabin, fox, fox_fence, lighthouse, boat, tree_figure, figure, none).
