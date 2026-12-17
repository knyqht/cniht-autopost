# Instagram philosophy auto-poster

Six pieces a day (post, reel, post, reel, post, reel). Each piece pairs a quote from a public-domain
translation of a classic philosophy book with an original, procedurally generated pixel-art scene.
Reels animate the scene (clouds, stars, water, birds, typewriter text) over ambient music.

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
- a generated lo-fi ambient pad, used when the library is empty or by chance (`music_library_chance`)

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
