# The desk
A private page where the owner uploads screenshots, photos or videos and writes the context, and gets a post, a reel or a meme back.
The context is never printed. The robot reads it, writes the headline (if left empty), the short texts and the caption from it, and shapes the piece to fit.

- `index.html` the page. Files stay in the open tab until a button is pressed; closing the tab or 30 idle minutes wipes them. It encrypts before sending.
- `worker.js` the site and its locked store on Cloudflare. The reserve stays until the owner wipes it (the free store takes about 1 GB; the page warns from 750 MB). End dates: orders 2 days, finished pieces 3. Wiping deletes the item's key first.
- Editing: under "How it should look or move" the owner says what they want in their own words, and under a finished piece "Change something" does the same again. The model turns it into a `look`
  (`EDIT`, `style` in `intel/desk.py`; `WISHES` in `worker.js`): colours, marked words, sizes, places, page order and times, video cuts, and motion for pictures in reels. It can only do what is in that list,
  and answers the owner in one to three sentences what it did and could not do. A graph is animated from its own pixels (`moving`): its data is hidden and appears again, nothing is redrawn.
  A change is a new version beside the old one (`items/ID/edit`, `again`); if it fails, the old piece stays. For this the files sent for a piece stay locked until 2 days after sending, not only until it is made.
- `items/ID/think` in `worker.js` is the robot's writer: a language model on Workers AI (free up to a daily limit; Cloudflare keeps nothing and trains on nothing), only for an open job. With an edit it also gets small copies of the files.
- `assess` in `worker.js` has nothing to do with the owner's items: the analysis unit (`intel/brain.py`) sends public evidence it gathered and gets an assessment, or a check of one, back. A larger model (`ANALYST`)
  answers, or the writer when that one is silent. Only the robot may ask, at most 16 times a day, so that about half of the free allowance stays for the desk. Nothing of it is stored but the count.
- The reserve list folds open under `Saved items`: a small preview, a title the owner can change, and `Use in a piece`, which copies the item into the piece being written (several can be used). Title and previews
  are kept locked in the item's note (`see`); older items get their previews the first time the list is opened. They leave the tab with every wipe. `Put in reserve only` under new files saves each as an item of its own and nothing else.
- `Meme from my reserve`: the owner writes an idea, and `find` in `index.html` opens the reserve in the tab, asks the model which files fit (`api/find`), and sends copies of them as a normal meme order.
  The robot itself still cannot open the reserve. So that pictures without notes can be found, the model looks once at a small copy of each (`api/look`); what it saw is kept locked with the item (`see`).
  Files marked as someone else's, or not marked at all, are neither looked at nor picked.
- `Robot` (`#robot`, `board` in `index.html`) is the dashboard: what is coming, made, found and scanned, and the robot's diary. `api/robot` in `worker.js` only passes on what the robot wrote down in public
  (`data/` in the repo, and GitHub's list of runs); the page renews it every 5 minutes while it is open. The plan (`ahead`) and the diary (`log`) in `data/intel_state.json` are written by `intel/run.py`, which keeps secrets and raw errors out of them.
- `../intel/desk.py` the robot's part, run by `.github/workflows/desk.yml`. It never prints anything about an item, because that log is public.
- Pressing `Make` starts the robot at once: `wake` in `worker.js` starts `desk.yml` on GitHub and tells it nothing about the item. The timer in `desk.yml` stays as the backup.
- `dev/` tests it on this PC: `python desk/dev/serve.py`, open `/_bridge` and `/`, then `python desk/dev/check_worker.py` (load `/_bridge` again before running it a second time). Also `python -m unittest tests.test_desk`. `serve.py 2` imitates a slow line, to watch the sending.

## Online (since 2026-12-30)
- Cloudflare worker `cniht-desk` with the KV store `cniht-desk`. Access app `cniht desk` covers the whole worker: `Owner only` (passkey, or a code by email as the backup) and `Robot` (service token).
- Worker secrets: `OWNERS` (allowed addresses), `DESK_KEY` (made on Cloudflare, never seen by anyone; replacing it makes everything stored unreadable),
  `ROBOT_KEY` (set by the owner, same value as GitHub's `DESK_ROBOT_KEY`).
  `WAKE_TOKEN` (set by the owner): a GitHub fine-grained token for this repository only, with only `Actions: Read and write`. It can start, stop and switch off the robots,
  but cannot change code or read secrets. When it ends, the page says the robot could not be woken: make a new one.
- GitHub secrets: `DESK_URL`, `DESK_ROBOT_KEY`, `DESK_ACCESS_ID`, `DESK_ACCESS_SECRET`.
- Bindings: `STORE` (KV) and `AI` (Workers AI).
- When changing the worker, keep its secrets (`keep_bindings: ["secret_text"]` in the API) and check from outside that a stranger still gets only the login page.
