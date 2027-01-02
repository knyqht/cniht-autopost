// node --test desk/tests/*.test.mjs   The situation room for GitHub Pages: built from a folder of test data and asked as the browser asks it. No network.
import test, { after } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import { files } from "../dev/room.mjs";
import { build, questions } from "../pages/build.mjs";

const root = mkdtempSync(join(tmpdir(), "pages-")), site = join(root, "site"), from = join(root, "repo"), NOW = Date.now(), ago = h => new Date(NOW - h * 36e5).toISOString().replace("Z", "+00:00");
const put = (p, x) => { const f = join(from, p); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, typeof x === "string" ? x : JSON.stringify(x)); };
const START = ago(6).slice(0, 13) + ":00+00:00", event = { r: "Middle East", from: START, to: new Date(Date.parse(START) + 12 * 36e5).toISOString(), grade: "probable", score: 9, f: { air: "adsb.lol", sea: "x", notice: "faa" }, claims: 1 };
put(`data/osint/digest/${ago(1).slice(0, 10)}.jsonl`, JSON.stringify({ at: ago(1), events: [event] }) + "\n"); put("data/osint/digest/2020-01-01.jsonl", "{}\n"); put("data/mind/audit/2027-01-02.jsonl", "{}\n");
put("data/mind/state.json", { at: ago(1), said: "x", record: null }); put("data/forecasts.json", {}); put("data/intel_state.json", { posted: {}, log: [], ahead: { at: ago(1) } }); put("private.txt", "x"); put("data/other.json", "{}");
put("queue/01-a/caption.txt", "Words"); put("queue/01-a/slide-1.jpg", "jpg"); put("queue/01-a/reel.mp4", "mp4");
const asked = [], run = { run_started_at: ago(1), status: "completed", conclusion: "success", html_url: "https://github.com/x/y", actor: { login: "octo-person" } };
const get = async (url, how) => { asked.push([url, how.headers.authorization]); if (url.includes("desk.yml")) return new Response("", { status: 500 }); return Response.json(url.includes("/commits") ? [{ commit: { committer: { date: ago(3), email: "a@b.c" } } }] : { total_count: 30, workflow_runs: [run] }); };
const lost = await build(site, { root: from, now: NOW, get, key: "secret-key" });
writeFileSync(join(site, "package.json"), '{"type":"module"}');
const { install } = await import(pathToFileURL(join(site, "start.js"))), { server, env, log } = await files(site);
after(() => { server.close(); rmSync(root, { recursive: true }); });
let age; const reached = [], w = globalThis, network = w.fetch.bind(w);
w.fetch = (url, how) => { reached.push(String(url)); return network(url, how); };
install(w, env.RAW, at => { age = at; });
const room = (path, how) => w.fetch("/api/situation/" + path, how);

test("only public files that the page reads go out, without key or names", () => {
  const all = readdirSync(site, { recursive: true }).map(String), text = all.filter(f => /\.(js|json|html)$/.test(f)).map(f => readFileSync(join(site, f), "utf8")).join("");
  for (const no of ["private.txt", "data/other.json", "data/osint/digest/2020-01-01.jsonl", "data/mind/audit/2027-01-02.jsonl", "queue/01-a/reel.mp4"]) assert.ok(!existsSync(join(site, no)), no);
  assert.ok(existsSync(join(site, "queue/01-a/slide-1.jpg")));
  for (const no of ["secret-key", "octo-person", "a@b.c", "__NONCE__"]) assert.ok(!text.includes(no), no);
  assert.ok(asked.every(([u, k]) => u.startsWith("https://api.github.com/repos/knyqht/cniht-autopost/") && k === "Bearer secret-key"));
});
test("the page runs no script but its own files, and asks no search engine in", () => {
  const html = readFileSync(join(site, "index.html"), "utf8");
  assert.match(html, /default-src 'none'; script-src 'self'; style-src 'self'/); assert.match(html, /name="robots" content="noindex"/);
  assert.equal((html.match(/<script/g) || []).length, 1); assert.ok(!/<style|style=/.test(html)); assert.ok(!/["'(`]\/(font|situation|api\/situation\/slide)/.test(readFileSync(join(site, "page.js"), "utf8") + readFileSync(join(site, "style.css"), "utf8")));
});
test("every panel answers from the copy alone, and every question to GitHub was asked when it was made", async () => {
  for (const p of ["summary", "alerts", "events", "signals", "live", "trends", "briefs", "forecasts", "mind", "watch", "health"]) assert.equal((await room(p)).status, 200, p);
  assert.ok(reached.every(u => u.startsWith(env.RAW)), "nothing else is reached"); assert.ok(!log.some(x => String(x[1]).startsWith("/api/")), "GitHub's API is never reached");
  assert.equal((await (await room("events")).json()).rows[0].region, "Middle East");
  assert.equal(age, new Date(NOW).toISOString());
});
test("what GitHub did not answer is missing, not zero", async () => {
  const w = Object.fromEntries((await (await room("health")).json()).workflows.map(x => [x.name, x]));
  assert.deepEqual([w.osint.runs, w.desk.runs, w.desk.ok, lost], [30, null, null, 3]);
});
test("a button starts nothing and says how to do it on GitHub, and a wrong wish is refused as on the desk", async () => {
  const press = async (what, body) => { const r = await room(what, { method: "POST", body: JSON.stringify(body) }); return [r.status, (await r.json()).error]; };
  const [status, said] = await press("escalate", { region: "Middle East", from: START });
  assert.equal(status, 503); assert.ok(said.includes("workflows/room.yml") && said.includes(`action: alert; region: Middle East; from: ${START}`), said);
  assert.equal((await press("escalate", { region: "Nowhere", from: START }))[0], 404); assert.equal((await press("mark", { thought: "a", mark: "great" }))[0], 400);
});
test("the workflow builds only what is on main and gives each job no more than it needs", () => {
  const y = readFileSync(new URL("../../.github/workflows/pages.yml", import.meta.url), "utf8");
  assert.match(y, /^permissions: \{\}$/m); assert.ok(!/contents: write|pull_request/.test(y)); assert.match(y, /ref: main/); assert.ok(!/secrets\./.test(y)); assert.equal(questions(NOW).length, 11);
});
