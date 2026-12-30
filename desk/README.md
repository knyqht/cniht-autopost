# The desk
A private page where the owner uploads screenshots, photos or videos and writes the context, and gets a post, a reel or a meme back.
The context is never printed. The robot reads it, writes the headline (if left empty), the short texts and the caption from it, and shapes the piece to fit.

- `index.html` the page. Files stay in the open tab until a button is pressed; closing the tab or 30 idle minutes wipes them. It encrypts before sending.
- `worker.js` the site and its locked store on Cloudflare. End dates: reserve 30 days, orders 2, finished pieces 3. Wiping deletes the item's key first.
- `items/ID/think` in `worker.js` is the robot's writer: a language model on Workers AI (free up to a daily limit; Cloudflare keeps nothing and trains on nothing), only for an open job.
- `../intel/desk.py` the robot's part, run by `.github/workflows/desk.yml`. It never prints anything about an item, because that log is public.
- Pressing `Make` starts the robot at once: `wake` in `worker.js` starts `desk.yml` on GitHub and tells it nothing about the item. The timer in `desk.yml` stays as the backup.
- `dev/` tests it on this PC: `python desk/dev/serve.py`, open `/_bridge` and `/`, then `python desk/dev/check_worker.py`. Also `python -m unittest tests.test_desk`. `serve.py 2` imitates a slow line, to watch the sending.

## Online (since 2026-12-30)
- Cloudflare worker `cniht-desk` with the KV store `cniht-desk`. Access app `cniht desk` covers the whole worker: `Owner only` (passkey, or a code by email as the backup) and `Robot` (service token).
- Worker secrets: `OWNERS` (allowed addresses), `DESK_KEY` (made on Cloudflare, never seen by anyone; replacing it makes everything stored unreadable),
  `ROBOT_KEY` (set by the owner, same value as GitHub's `DESK_ROBOT_KEY`).
  `WAKE_TOKEN` (set by the owner): a GitHub fine-grained token for this repository only, with only `Actions: Read and write`. It can start, stop and switch off the robots,
  but cannot change code or read secrets. When it ends, the page says the robot could not be woken: make a new one.
- GitHub secrets: `DESK_URL`, `DESK_ROBOT_KEY`, `DESK_ACCESS_ID`, `DESK_ACCESS_SECRET`.
- Bindings: `STORE` (KV) and `AI` (Workers AI).
- When changing the worker, keep its secrets (`keep_bindings: ["secret_text"]` in the API) and check from outside that a stranger still gets only the login page.
