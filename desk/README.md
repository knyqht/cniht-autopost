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
- `situation.html`, `situation.js` the situation room, at `/situation`: see `SITUATION-ROOM.md`. It only reads; its two buttons start `.github/workflows/room.yml` (`../intel/room.py`). `rules.json` holds the robot's own settings for it (weights of places, doubts, sources, words of chance), written by
  `python desk/dev/rules.py` from `intel/`. After a change to those settings run it again and deploy; `tests/test_situation.py` fails until then.
- `../intel/desk.py` the robot's part, run by `.github/workflows/desk.yml`. It never prints anything about an item, because that log is public.
- Pressing `Make` starts the robot at once: `wake` in `worker.js` starts `desk.yml` on GitHub and tells it nothing about the item. The timer in `desk.yml` stays as the backup.
- `dev/` tests it on this PC: `python desk/dev/serve.py`, open `/_bridge` and `/`, then `python desk/dev/check_worker.py` (load `/_bridge` again before running it a second time). Also `python -m unittest tests.test_desk`. `serve.py 2` imitates a slow line, to watch the sending.

## The situation room
- **Test on this PC**: `node desk/dev/room.mjs` (Node 22.15 or newer), open `http://localhost:8788/situation`. It reads the public repo; `node desk/dev/room.mjs FOLDER` reads a folder laid out like the repo (`runs/intel.json` and so on stand in for GitHub's list of runs). Without `WAKE_TOKEN` the two buttons start nothing.
  Tests: `node --test desk/tests/*.test.mjs` and `python -m unittest tests.test_situation tests.test_room`.
- **Deploy**: `cd desk && npx wrangler deploy` (`--dry-run` first shows the bindings). No new secret and no new binding.
- **Sign-in**: the same as the desk. Cloudflare Access lets the owner in (passkey, or a code by email), and `who` in `worker.js` checks the address against `OWNERS`. `DESK_ACCESS_ID` and `DESK_ACCESS_SECRET` are the robot's
  service token, not the owner's sign-in; the robot has no access to the room. Without a sign-in `/api/*` answers 401.
- **Data**: files come from `raw.githubusercontent.com`, which needs no key because the repo is public. Three short lists (what is in `queue/`, when two files last changed) come from GitHub's API with the existing `WAKE_TOKEN`, only for its higher limit, and so do the runs of the three workflows, every 5 minutes.
  Each file is asked for at most every 30 seconds, with its ETag. GitHub keeps files for up to 5 minutes, so a new run can show that much later.
- **The two buttons**: `act` in `situation.js` checks the event and its grade, `wake` in `worker.js` starts `room.yml` with the event's region and start. The workflow trusts neither and looks the event up again. The folder it makes holds `caption-to-write.txt`,
  never `caption.txt`: `intel/run.py` would take it for an approved piece and stop at it at every run. Without it the folder is an order: `order` in `intel/run.py` makes the piece (`unit.ordered`) at the next normal time. `folder` in `situation.js` and `name` in `intel/room.py` must give the same name; a test compares them.
- **A new panel**: a function in `situation.js` that returns `{ files: [...], ... }`, its name in `ROUTES`, a `<section id="p-NAME">` and a drawing function in `PANELS` in `situation.html`, and a test with and without its file.

## Online (since 2026-12-30)
- Cloudflare worker `cniht-desk` with the KV store `cniht-desk`. Access app `cniht desk` covers the whole worker: `Owner only` (passkey, or a code by email as the backup) and `Robot` (service token).
- Worker secrets: `OWNERS` (allowed addresses), `DESK_KEY` (made on Cloudflare, never seen by anyone; replacing it makes everything stored unreadable),
  `ROBOT_KEY` (set by the owner, same value as GitHub's `DESK_ROBOT_KEY`).
  `WAKE_TOKEN` (set by the owner): a GitHub fine-grained token for this repository only, with only `Actions: Read and write`. It can start, stop and switch off the robots,
  but cannot change code or read secrets. When it ends, the page says the robot could not be woken: make a new one.
- GitHub secrets: `DESK_URL`, `DESK_ROBOT_KEY`, `DESK_ACCESS_ID`, `DESK_ACCESS_SECRET`.
- Bindings: `STORE` (KV) and `AI` (Workers AI).
- When changing the worker, keep its secrets (`keep_bindings: ["secret_text"]` in the API) and check from outside that a stranger still gets only the login page.
