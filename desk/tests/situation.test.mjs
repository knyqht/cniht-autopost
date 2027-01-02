// node --test desk/tests/*.test.mjs   Synthetic files in a folder of their own, read by the real worker.js. Nothing here reaches the network or the repo's data.
import test, { after, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { Script } from "node:vm";
import { dirname, join } from "node:path";
import { call, files } from "../dev/room.mjs";
import { BLOCKED, chance, clean, fleet, flights, folder, forget, home, lines, refused, sources, travel, weight } from "../situation.js";

const root = mkdtempSync(join(tmpdir(), "room-")), { server, env, log } = await files(root);
after(() => { server.close(); rmSync(root, { recursive: true }); });
const NOW = Date.now(), ago = h => new Date(NOW - h * 36e5).toISOString().replace("Z", "+00:00"), month = ago(0).slice(0, 7), SHA = "a".repeat(64), SHB = "b".repeat(64);
const put = (path, body) => { const f = join(root, path); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, typeof body === "string" ? body : JSON.stringify(body)); };
// stored in the month and on the day the time falls in, as the robot does it
const runs = (...all) => { const by = {}; for (const r of all) (by[r.at.slice(0, 7)] ||= []).push(typeof r.raw === "string" ? r.raw : JSON.stringify(r)); for (const [m, l] of Object.entries(by)) put(`data/osint/${m}.jsonl`, l.join("\n") + "\n"); };
const digest = (...all) => { const by = {}; for (const d of all) (by[d.at.slice(0, 10)] ||= []).push(JSON.stringify(d)); for (const [d, l] of Object.entries(by)) put(`data/osint/digest/${d}.jsonl`, l.join("\n") + "\n"); };
const proof = (sha, url = "https://api.adsb.lol/v2/mil") => [url, ago(1), "adsb_military", "1.0", sha, 100];
const sig = o => ({ source: "adsb.lol", signal_type: "tanker_aircraft", family: "air", observed_value: 3, confidence: .85, unit: "aircraft", geo: ["Middle East", 26, 48], p: [0], ...o });
const claim = o => sig({ source: "war.gov-news", signal_type: "official_claim", family: "claim", unit: "statement", attributes: { claim_provenance: "US Department of War", title: "A statement", link: "https://www.war.gov/x" }, ...o });
const run = (h, signals, more = {}) => ({ at: ago(h), proofs: [proof(SHA), proof(SHB, "https://www.war.gov/feed")], signals, failed: [], status: {}, ...more });
const get = async (path, init) => { const r = await call(env, "/api/situation/" + path, init); return { status: r.status, head: r.headers, text: await r.text().then(t => t), get body() { return JSON.parse(this.text); } }; };
beforeEach(() => { rmSync(root, { recursive: true }); mkdirSync(root); forget(); log.length = 0; });
const ALL = ["summary", "alerts", "events", "signals", "live", "trends", "briefs", "forecasts", "mind", "watch", "health"];
const START = ago(6).slice(0, 13) + ":00+00:00", END = new Date(Date.parse(START) + 12 * 36e5).toISOString(), happened = (r, grade, f = { air: "adsb.lol", sea: "x", notice: "faa" }) => ({ r, from: START, to: END, grade, score: 9.5, f, claims: 1 });
const post = (path, body, { on = { ...env, WAKE_TOKEN: "test-wake" }, ...init } = {}) => call(on, "/api/situation/" + path, { method: "POST", body: JSON.stringify(body), ...init }), started = () => log.filter(x => x[0] === "POST").map(x => x[3]);

test("nobody without the desk's own sign-in gets an answer", async () => {
  for (const p of [...ALL, "event", "slide", "provenance", "escalate", "stub", "mark"]) for (const as of ["nobody", "stranger@example.test"]) assert.equal((await get(p, { as })).status, 401, p);
  assert.equal((await get("summary", { headers: { "x-robot-key": "test-robot" } })).status, 404, "the robot's key opens no room");
  assert.equal((await call(env, "/situation", { as: "nobody" })).status, 403);
  assert.equal((await call(env, "/situation")).status, 200);
});
test("it only reads, and the three things that can be set off take a POST from this page and no other", async () => {
  for (const method of ["POST", "PUT", "DELETE"]) for (const p of [...ALL, "provenance", "event"]) assert.equal((await get(p, { method })).status, 405);
  for (const p of ["escalate", "stub", "mark"]) { for (const method of ["GET", "PUT", "DELETE"]) assert.equal((await get(p, { method })).status, 405); assert.equal((await get(p, { method: "POST", body: "{}", headers: { "sec-fetch-site": "cross-site" } })).status, 403); assert.equal((await post(p, {}, { as: "nobody" })).status, 401); }
  assert.deepEqual(started(), []);
});
test("without any file every panel names what is missing and nothing is zero", async () => {
  for (const p of ALL) { const r = await get(p); assert.equal(r.status, 200, p); assert.ok(r.body.files.some(f => f.state === "missing"), p); }
  const { signals, escalated, alerts } = (await get("summary")).body;
  assert.deepEqual([signals, escalated, alerts], [null, null, null]);
});
test("a broken file is malformed, a broken line is counted, neither stops the page", async () => {
  put("data/forecasts.json", "{not json"); runs({ at: ago(2), raw: `{"at":"${ago(2)}","signals":[` }, run(1, [sig(), { source: "x" }]));
  assert.equal((await get("forecasts")).body.files[0].state, "malformed");
  const b = (await get("signals")).body;
  assert.equal(b.total, 1); assert.equal(b.files[0].bad, 2);
});
test("claims and evidence carry their own badge and never share a list, in any order", async () => {
  runs(run(1, [claim({ observed_value: 99, z_score: 9, baseline_value: 1, p: [1] }), sig({ z_score: 1, baseline_value: 2 }), sig({ observed_value: 200, z_score: 5, baseline_value: 2 })]));
  for (const sort of ["priority", "at", "family", "type", "region", "value", "unit", "base", "z", "conf", "host", "hash"]) for (const dir of ["asc", "desc"]) {
    const b = (await get(`signals?sort=${sort}&dir=${dir}`)).body;
    assert.deepEqual([b.evidence.map(r => r.badge), b.claims.map(r => r.badge)], [["EVIDENCE", "EVIDENCE"], ["CLAIM"]], sort);
  }
  const second = (await get("signals?limit=2&page=2")).body; // the claim with the highest z still comes after all evidence
  assert.deepEqual([second.evidence.length, second.claims.length], [0, 1]);
});
test("filters work on the server and the answer shrinks with them", async () => {
  const many = Array.from({ length: 400 }, (_, i) => sig({ observed_value: i, geo: i % 2 ? ["Middle East", 26, 48] : ["Washington DC", 38.9, -77.05], ...(i % 4 ? {} : { family: "notice", signal_type: "launch_window", source: "faa-launches" }) }));
  runs(run(30, [sig()]), run(3, many), run(.5, [sig({ observed_value: 7 })]));
  const n = async q => (await get("signals?" + q)).body.total;
  assert.deepEqual([await n("window=1h"), await n("window=6h"), await n("window=24h"), await n("window=7d")], [1, 401, 401, 402]);
  assert.deepEqual([await n("theater=Washington DC"), await n("family=notice"), await n("type=launch_window"), await n("source=faa-launches"), await n("theater=Middle East&family=air"), await n("hash=" + SHA.slice(0, 10)), await n("hash=" + SHB)], [200, 100, 100, 100, 201, 402, 0]);
  const all = await get("signals"), few = await get("signals?limit=10");
  assert.equal(all.body.evidence.length, 200); assert.equal(few.body.evidence.length, 10); assert.ok(few.text.length < all.text.length / 5);
  for (const q of ["window=2y", "family=x", "sort=constructor", "limit=0", "page=-1", "hash=zz", "grade=9"]) assert.equal((await get("signals?" + q)).status, 400, q);
});
test("no normal yet is LEARNING, never a number", async () => {
  put("data/osint/heartbeat.json", { at: ago(1), sources: { "adsb.lol": { ok: ago(1), since: ago(72), status: "ok: 1 signals", kinds: {} } } });
  runs(run(1, [sig(), sig({ signal_type: "clear_scene_age", family: "imagery" })]));
  const [a, b] = (await get("signals?sort=type")).body.evidence.toSorted((x, y) => x.type < y.type ? 1 : -1);
  assert.deepEqual([a.how, a.z, a.base, a.days], ["learning", undefined, undefined, 3]); assert.equal(b.how, "never");
});
test("a source that could not be read is a row with its reason and no value", async () => {
  const down = { "pentagon-tracker": "no reading: only 0 of 11 places report" };
  put("data/osint/heartbeat.json", { at: ago(1), sources: { "pentagon-tracker": { ok: ago(5.5), since: ago(72), status: down["pentagon-tracker"], kinds: {} } } });
  runs(...[9, 5, 4, 3, 2].map(h => run(h, [], { status: down })), run(1, [sig()], { status: down }));
  const b = (await get("signals?family=sea")).body, [s] = b.silent; // no filter hides it
  assert.equal(b.total, 0); assert.deepEqual([s.source, s.error, s.runs, s.family], ["pentagon-tracker", "only 0 of 11 places report", 5, "proximity"]); assert.ok(!("value" in s) && !("z" in s));
});
test("identities are refused, provenance stays", async () => {
  const said = console.warn, out = []; console.warn = (...a) => out.push(a.join(" "));
  runs(run(1, [sig({ attributes: { loops: [{ hex: "ae01ce" }] } }), sig({ attributes: { note: "338123456" } }), sig({ attributes: { roles: { tanker: 2 } } }), claim({ p: [1], attributes: { claim_provenance: "US Navy", title: "USS Gerald Ford leaves port", link: "https://www.war.gov/uss-gerald-ford" } })]));
  const r = await get("signals"); console.warn = said;
  assert.deepEqual(r.body.evidence.map(x => !!x.malformed).sort(), [false, true, true]); assert.ok(r.body.evidence.every(x => x.hash && x.host));
  assert.ok(!/ae01ce|338123456|Gerald|uss-/i.test(r.text)); assert.equal(out.length, 2); assert.ok(!/ae01ce|338123456/.test(out.join()));
  assert.ok(refused({ a: [{ MMSI: 1 }] }) && !refused({ operators: { Qatar: 1 }, scene: "S2A_39RXH_20261225" }));
  assert.equal(clean("RCH871 left; MMSI 338123456"), "[call sign withheld] left; [number withheld]");
});
test("a market price is withheld, its z-score is not", async () => {
  runs(run(1, [sig({ source: "venue", signal_type: "price_velocity", family: "market", observed_value: .42, baseline_value: .1, z_score: 4, unit: "points an hour", geo: ["Worldwide"], attributes: { role: "prior_shift", market: "x" } })]));
  const r = await get("signals"), [x] = r.body.evidence;
  assert.deepEqual([x.role, x.z, x.value, x.base], ["prior_shift", 4, undefined, undefined]); assert.ok(!r.text.includes("0.42"));
});
test("events: grade 3 and 4 in the rail, the rest counted below it, readings and claims apart", async () => {
  const from = ago(6).slice(0, 13) + ":00+00:00", to = new Date(Date.parse(from) + 12 * 36e5).toISOString(), at = ago(2), e = (r, grade, f) => ({ r, from, to, grade, score: 9.5, f, claims: 1 });
  digest({ at: ago(3), events: [e("Middle East", "alert", { air: "adsb.lol", sea: "x" })] },
    { at: ago(1), events: [e("Middle East", "confirmed", { air: "adsb.lol", sea: "x", cyber: "ioda", notice: "faa" }), e("South Asia", "alert", { air: "adsb.lol", sea: "x" })],
      unusual: [{ s: "adsb.lol", t: "tanker_aircraft", f: "air", r: "Middle East", z: 4.5, at: at.slice(0, 16) + "+00:00" }, { s: "firms", t: "thermal_cluster", f: "thermal", r: "Middle East", z: 6, at: at.slice(0, 16) + "+00:00", d: true }] });
  runs({ ...run(2, [sig({ observed_value: 12 }), claim({ p: [1] })]), at });
  const r = await get("events"), b = r.body;
  assert.deepEqual(b.rows.map(x => [x.region, x.grade]), [["Middle East", 4]]); assert.deepEqual(b.below.map(x => x.n), [0, 1]); assert.equal(b.rows[0].families[0].z, 4.5);
  assert.ok(!/confirmed/.test(r.text)); assert.equal((await get("summary")).body.escalated, 1);
  const d = (await get(`event?region=Middle East&from=${encodeURIComponent(b.rows[0].from)}`)).body;
  assert.deepEqual([d.evidence.length, d.doubted.length, d.claims.length], [1, 1, 1]); assert.equal(d.evidence[0].signals[0].value, 12); assert.equal(d.evidence[0].signals[0].url, "https://api.adsb.lol/v2/mil");
  assert.equal((await get("signals?grade=3")).body.evidence[0].z, 4.5);
});
test("an event from before there were grades goes by its two kinds of evidence", async () => {
  digest({ at: ago(1), events: [{ r: "Middle East", from: ago(6), to: ago(-6), score: 3, f: { air: "a", sea: "b" } }, { r: "South Asia", from: ago(6), to: ago(-6), score: 3, f: { air: "a" } }] });
  assert.deepEqual((await get("events")).body.rows.map(x => x.region), ["Middle East"]);
});
test("provenance: the right payload, source, collector and time, under the id of every row", async () => {
  const fetched = ago(1), at = ago(1);
  runs({ at, proofs: [["https://api.adsb.lol/v2/mil", fetched, "adsb_military", "1.0", SHA, 18404], ["https://meri.digitraffic.fi/x", fetched, "ais_vessels", "2.1", SHB, 77]], failed: [], status: {}, signals: [sig(), sig({ source: "digitraffic", signal_type: "vessels_moving", family: "sea", p: [1], flags: ["at_least"], attributes: { tankers: 4 } }), sig({ signal_type: "operator_convergence", p: [1, 0] })] });
  const rows = (await get("signals?sort=type")).body.evidence, of = async t => (await get("provenance?id=" + encodeURIComponent(rows.find(r => r.type === t).id))).body;
  const a = await of("vessels_moving"); assert.deepEqual(a.payloads, [{ url: "https://meri.digitraffic.fi/x", host: "meri.digitraffic.fi", fetched, collector: "ais_vessels", version: "2.1", sha256: SHB, bytes: 77 }]);
  assert.deepEqual([a.hash, a.joined, a.fixture, a.flags, a.attributes, a.signal.source, a.run], [SHB, false, false, ["at_least"], { tankers: 4 }, "digitraffic", at]);
  const both = await of("operator_convergence"); assert.equal(both.payloads.length, 2); assert.ok(both.joined); assert.ok(both.hash.startsWith(rows.find(r => r.type === "operator_convergence").hash)); assert.ok(![SHA, SHB].includes(both.hash));
  assert.equal((await get("provenance?id=" + encodeURIComponent(at + "~9"))).body.signal, null);
  for (const id of ["", "x", "2020-01-01T00:00:00+00:00~0", at + "~", "../x~1"]) assert.equal((await get("provenance?id=" + encodeURIComponent(id))).status, 400, id);
});
test("provenance holds no identity and no market price", async () => {
  const said = console.warn; console.warn = () => {};
  runs({ at: ago(1), proofs: [["https://api.example/v2/hex/ae01ce", ago(1), "c", "1", SHA, 1]], failed: [], status: {}, signals: [sig({ attributes: { loops: [{ hex: "ae01ce" }] } }), claim({ attributes: { claim_provenance: "US Navy", title: "USS Gerald Ford leaves port", link: "https://www.war.gov/uss-gerald-ford" } }),
    sig({ source: "venue", signal_type: "price_velocity", family: "market", observed_value: .42, z_score: 4, baseline_value: .1, attributes: { role: "prior_shift", price: .77, market: "x" } })] });
  const b = (await get("signals")).body, all = await Promise.all([...b.evidence, ...b.claims].map(r => get("provenance?id=" + encodeURIComponent(r.id)))); console.warn = said;
  assert.equal(all.length, 3); for (const r of all) { assert.ok(!/ae01ce|Gerald|uss-|0\.42|0\.77|0\.1\b/i.test(r.text), r.text); assert.equal(r.body.payloads[0].url, null); assert.equal(r.body.payloads[0].sha256, SHA); }
  assert.ok(all.some(r => r.body.attributes === null && r.body.signal.malformed));
});
test("an event goes to the workflow by name only, from grade 3, and the answer does not say it was sent", async () => {
  digest({ at: ago(1), events: [happened("Middle East", "probable"), happened("South Asia", "alert")] });
  const r = await post("escalate", { region: "Middle East", from: START, action: "brief; rm -rf /" }), body = await r.text();
  assert.equal(r.status, 202); assert.deepEqual(Object.keys(JSON.parse(body)), ["handed"]); assert.deepEqual(started(), [{ ref: "main", inputs: { action: "alert", region: "Middle East", from: START } }]); assert.ok(!body.includes("test-wake"));
  log.length = 0;
  assert.deepEqual([(await post("escalate", { region: "South Asia", from: START })).status, (await post("escalate", { region: "$(id)", from: START })).status, (await post("escalate", { region: "Middle East", from: ago(3) })).status, (await post("escalate", { region: ["Middle East"], from: START })).status, (await post("escalate", "x")).status], [409, 404, 404, 400, 400]);
  assert.equal((await post("escalate", { region: "Middle East", from: START }, { on: env })).status, 503, "without the token nothing starts, and it says so");
  assert.deepEqual(started(), []);
});
test("an order that was given up says so, and an old event is not ordered", async () => {
  const name = folder("Middle East", START); digest({ at: ago(1), events: [happened("Middle East", "probable")] });
  put(`queue/${name}/event.json`, { made: ago(1), region: "Middle East", from: START, grade: 3 }); put("data/intel_state.json", { posted: {}, tries: { [name]: 3 }, log: [] });
  assert.equal((await get("events")).body.rows[0].brief.state, "left"); assert.equal((await get("briefs")).body.rows.find(r => r.name === name).tag, "left");
  const old = ago(80).slice(0, 13) + ":00+00:00"; forget();
  digest({ at: ago(70), events: [{ ...happened("South Asia", "probable"), from: old, to: new Date(Date.parse(old) + 12 * 36e5).toISOString() }] });
  const r = await post("stub", { region: "South Asia", from: old }); assert.equal(r.status, 409); assert.match((await r.json()).error, /48 hours/); assert.deepEqual(started(), []);
});
test("a folder for an event only where there is none, and the event says what there is", async () => {
  const name = folder("Middle East", START), other = folder("South Asia", START), zip = "https://github.com/knyqht/cniht-autopost/releases/download/posts/e.zip";
  assert.equal(folder("Taiwan and East Asia", "2027-01-02T06:00+00:00"), "event-taiwan-and-east-asia-2027-01-02-0600");
  digest({ at: ago(1), events: [happened("Middle East", "probable"), happened("South Asia", "probable"), happened("Northern Europe", "probable")] });
  put("queue/01-x/caption.txt", "x"); put(`queue/${name}/event.json`, { region: "Middle East", from: START, grade: 3, made: ago(.5) }); put(`queue/${name}/caption-to-write.txt`, "x");
  put("data/intel_state.json", { posted: { [other]: { at: ago(.5), zip, first: "x" } }, log: [{ at: ago(.6), text: `Situation room: ${name} sent to the phone, grade 3 of 4` }] });
  const rows = Object.fromEntries((await get("events")).body.rows.map(r => [r.region, r.brief]));
  assert.deepEqual([rows["Middle East"].state, rows["Middle East"].said.text, rows["South Asia"].state, rows["South Asia"].zip, rows["Northern Europe"].state], ["stub", "sent to the phone, grade 3 of 4", "piece", zip, "none"]);
  assert.deepEqual([(await post("stub", { region: "Middle East", from: START })).status, (await post("stub", { region: "South Asia", from: START })).status, (await post("stub", { region: "Northern Europe", from: START })).status], [409, 409, 202]);
  assert.equal(started()[0].inputs.action, "brief");
  const card = (await get("briefs")).body.rows.find(r => r.name === name); assert.deepEqual([card.tag, card.headline], ["stub", `Event without a piece: Middle East, from ${START}, grade 3 of 4`]);
});
test("health: runs, heartbeat, sources, moved normals and faults", async () => {
  const r = (h, conclusion) => ({ run_started_at: ago(h), status: "completed", conclusion, html_url: "https://github.com/x/actions/runs/1" });
  put("runs/osint.json", Array.from({ length: 30 }, (_, i) => r(i * .75, i === 3 ? "failure" : "success"))); put("runs/intel.json", Array.from({ length: 19 }, (_, i) => r(i, "success")));
  put("data/osint/heartbeat.json", { at: ago(.1), sources: { "adsb.lol": { ok: ago(.1), since: ago(90), status: "ok: 3 signals" }, "pentagon-tracker": { ok: null, since: ago(90), status: "no reading: only 0 of 11 places report" }, ioda: { ok: ago(40), since: ago(90), status: "ok: 1 signals" } } });
  digest({ at: ago(30), ok: ["adsb.lol"], bad: { "pentagon-tracker": "no reading: a" } }, { at: ago(3), bad: { "adsb.lol": "no reading: HTTP 429", "pentagon-tracker": "no reading: b" } }, { at: ago(2), ok: ["adsb.lol", "ioda"], bad: { "*": "no reading: KeyError" } }, { at: ago(1), ok: ["adsb.lol"] });
  put("data/osint/baseline_alerts.jsonl", [ago(50), ago(900)].map(at => JSON.stringify({ at, source: "ioda", signal_type: "internet_outage", region: "Iran", last_14_days: 12, last_60_days: 1, spreads_apart: 9 })).join("\n") + "\nbroken\n");
  put("data/intel_state.json", { posted: {}, log: [{ at: ago(30), text: "x broke: old" }, ...Array.from({ length: 23 }, (_, i) => ({ at: ago(20 - i / 2), text: `assess broke: ${i}` })), { at: ago(1), text: "Read the official lists: nothing changed" }] });
  put(`data/signals/${ago(.5).slice(0, 7)}.jsonl`, JSON.stringify({ at: ago(.5), signals: { aircraft: { status: "ok", source: "s", data: {} }, ships: { status: "error", error: "x" } } }) + "\n");
  const b = (await get("health")).body, w = Object.fromEntries(b.workflows.map(x => [x.name, x])), s = Object.fromEntries(b.sources.map(x => [x.source, x]));
  assert.deepEqual([w.osint.runs, w.osint.few, w.intel.runs, w.intel.few, w.desk.runs, w.desk.ok, w.desk.bad], [30, false, 19, true, null, null, null]);
  assert.equal(w.osint.bad.at, ago(2.25)); assert.equal(w.intel.bad, "never"); assert.equal(w.osint.newest.state, "success");
  assert.deepEqual([w.osint.beat.ok, w.osint.beat.failed, w.intel.beat.instead, w.intel.beat.ok, w.intel.beat.failed, w.desk.beat.none], [2, 1, true, 1, 1, "private"]);
  assert.deepEqual([s["adsb.lol"].state, s["adsb.lol"].up, s["adsb.lol"].tries, s["adsb.lol"].bad], ["healthy", .75, 4, { at: ago(3), why: "HTTP 429" }]);
  assert.deepEqual([s["pentagon-tracker"].state, s["pentagon-tracker"].up, s["pentagon-tracker"].ok, s["pentagon-tracker"].reliability], ["failing", 0, null, .5]); assert.ok(s.ioda.old && s.ioda.state === "failing"); assert.deepEqual([s.firms.state, s.firms.up, s.polymarket.state], ["not tried yet", null, "disabled"]); assert.equal(b.whole, 1);
  assert.deepEqual([s.gdelt.state, s.ucdp.state], ["disabled", "disabled"], "a source that switches itself on is off until the heartbeat knows it");
  const order = b.sources.map(x => ({ failing: 0, "not tried yet": 1, healthy: 2, disabled: 3 })[x.state]); assert.deepEqual(order, order.toSorted());
  assert.deepEqual(b.shifts.map(x => [x.type, x.late, x.long]), [["internet_outage", 12, 1]]); assert.equal(b.files[3].bad, 1);
  assert.deepEqual([b.broke.rows.length, b.broke.more, b.broke.rows[0].text], [20, 3, "assess broke: 22"]);
  log.length = 0; await get("health"); assert.deepEqual(log, [], "a second look within the time asks GitHub nothing");
});
test("health without files: nothing is zero, a missing list is not an empty one", async () => {
  const b = (await get("health")).body;
  assert.deepEqual([b.shifts, b.broke, b.counted.since, b.workflows.map(w => w.runs)], [null, null, null, [null, null, null]]); assert.ok(b.sources.every(s => s.up === null && ["unknown", "disabled"].includes(s.state)));
  put("data/osint/baseline_alerts.jsonl", ""); forget(); assert.deepEqual((await get("health")).body.shifts, []);
  assert.equal(sources(null, [], NOW).rows[0].state, "unknown");
});
test("alerts of the last day, with the piece or the reason there is none", async () => {
  const d = ago(0).slice(0, 10), zip = "https://github.com/knyqht/cniht-autopost/releases/download/posts/a.zip";
  put("data/intel_state.json", { posted: { [`alert-strike-iran-${d}`]: { at: ago(2), zip, first: "News sites report it." }, "alert-strike-cuba-2026-01-01": { at: ago(40), zip } }, log: [{ at: ago(30), text: "x" }, { at: ago(1), text: `Looked into alert-assess-north-korea-${d} and left it: does not hold up` }] });
  const { rows } = (await get("alerts")).body;
  assert.deepEqual(rows.map(r => [r.place, r.region, r.left, r.zip]), [["North Korea", "Taiwan and East Asia", "does not hold up", undefined], ["Iran", "Middle East", undefined, zip]]);
});
test("briefs: on Instagram only with an id, and no caption beyond its first line", async () => {
  put("intel.toml", "autopost = false\n"); put("queue/05-x/caption.txt", "First line.\n\nSECRET BODY"); put("queue/05-x/slide-1.jpg", "jpg");
  put("data/intel_state.json", { posted: { "a-1": { at: ago(1), zip: "javascript:alert(1)", first: "One.", kind: "reel" }, "b-1": { at: ago(2), id: "18", first: "Two.", kind: "reel" }, old: { at: ago(50), first: "x" } }, log: [] });
  const r = await get("briefs"); assert.deepEqual(r.body.rows.map(x => [x.name, x.tag, x.headline]), [["05-x", "in queue", "First line."], ["a-1", "awaiting owner", "One."], ["b-1", "on instagram", "Two."]]);
  assert.ok(!/SECRET|javascript:/.test(r.text)); assert.equal((await get("slide?piece=05-x")).text, "jpg");
  for (const p of ["../data", "..", "a/b"]) assert.equal((await get("slide?piece=" + encodeURIComponent(p))).status, 400);
});
test("forecasts are scored as the robot scores them; an empty book is no fault", async () => {
  const f = (p, outcome, h, more) => ({ country: "iran", text: "A US strike on Iran", p, by: ago(h), asked: ago(90), outcome, ...more });
  put("data/forecasts.json", { a: f(.33, null, -50), b: f(.33, true, 5), c: f(.8, true, 6), d: f(.2, null, 7, { void: "too few readings" }), e: f(.2, null, 1) });
  const b = (await get("forecasts")).body;
  assert.deepEqual([b.score, b.active.map(x => !!x.over), b.active[0].chance], [{ settled: 2, right: 1, voided: 1 }, [true, false], "very unlikely"]);
  put("data/forecasts.json", "{}"); forget(); const e = (await get("forecasts")).body; assert.equal(e.files[0].state, "ok"); assert.deepEqual(e.active, []);
  assert.deepEqual([.05, .2, .45, .54, .8, .95, .99, 1].map(chance), ["almost no chance", "very unlikely", "unlikely", "roughly even", "likely", "very likely", "almost certain", "almost certain"]);
});
test("the official record says which field changed, and a sea not listed is not zero", () => {
  const t = travel({ travel: { a: [{ day: "2026-01-01", level: 3, name: "A", staff: "" }, { day: "2026-02-01", level: 4, name: "A", staff: "Left.", seen: ago(2) }], b: [{ day: "2026-03-01", level: 4, name: "B", staff: "", seen: ago(40) }] } }, NOW);
  assert.deepEqual(t.map(x => [x.name, x.fresh]), [["B", undefined], ["A", "level 3 \u2192 4, staff order added"]]);
  const f = flights({ flights: { c: { name: "C", notices: { N1: { kind: "ban", area: "part", until: ago(5), gone: ago(3), seen: "" }, N2: { kind: "ban", area: "all", until: ago(-20), seen: ago(3) }, N3: { kind: "warning", area: "all", seen: "" } } } } }, NOW);
  assert.deepEqual([f.rows.map(x => x.no), f.rows[0].fresh, f.ended.length], [["N2", "N3"], "notice N1 \u2192 N2, area expanded, end date changed", 1]);
  const s = fleet({ fleet: { "2026-12-21": { X: [2, 0], Y: [1, 1] }, "2026-12-28": { X: [1, 0], Z: [1, 0] } } });
  assert.deepEqual([s.rows.map(x => [x.sea, x.carriersBy]), s.gone.map(x => x.sea)], [[["X", -1], ["Z", null]], ["Y"]]);
});
test("places weigh as in priority_geo.toml", () => {
  assert.deepEqual([weight(["Pentagon", 38.871, -77.056]), weight(["Washington DC", 38.9, -77.05]), weight(["South Asia", 21, 78.5]), home(["Persian Gulf and Hormuz", 27, 53.5]), home(["Town", 35.7, 51.4]), home(["US markets"])], [4, 2.5, 1, "Middle East", "Middle East", "US markets"]);
});
test("a poll that finds nothing new costs a 304 on both sides", async t => {
  runs(run(1, [sig()])); const a = await get("signals"); log.length = 0;
  t.mock.timers.enable({ apis: ["Date"], now: Date.now() + 40e3 });
  const b = await get("signals", { headers: { "if-none-match": `W/${a.head.get("etag")}` } });
  assert.equal(b.status, 304); assert.equal(b.text, ""); assert.ok(log.every(([s]) => s !== 200 && s !== 206), JSON.stringify(log));
});
test("when GitHub does not answer, the last reading comes with the time it was seen; without one, nothing is claimed", async t => {
  runs(run(1, [sig()])); await get("signals");
  const gone = { ...env, RAW: "http://127.0.0.1:1/", GITHUB: "http://127.0.0.1:1/api/" };
  for (const p of ALL) assert.ok((await (await call(gone, "/api/situation/" + p)).json()).files.some(f => f.state === "unreachable"), p);
  server.closeAllConnections(); await new Promise(f => server.close(f));
  t.mock.timers.enable({ apis: ["Date"], now: Date.now() + 40e3 });
  const f = (await get("signals")).body.files[0]; assert.equal(f.state, "ok"); assert.ok(f.seen);
  t.mock.timers.reset(); await new Promise(f => server.listen(Number(new URL(env.RAW).port), "127.0.0.1", f));
});
test("the token goes to GitHub's API only, and no answer or log holds it", async t => {
  const was = globalThis.fetch, sent = [], said = []; for (const k of ["log", "warn", "error", "info"]) t.mock.method(console, k, (...a) => said.push(a.join(" ")));
  globalThis.fetch = (u, o) => { sent.push([String(u), o?.headers?.authorization]); return was(u, o); };
  try { for (const p of ALL) assert.ok(!(await (await call({ ...env, WAKE_TOKEN: "github_pat_secret" }, "/api/situation/" + p)).text()).includes("github_pat")); } finally { globalThis.fetch = was; }
  assert.ok(sent.some(([, a]) => a)); assert.ok(sent.every(([u, a]) => !a || u.startsWith(env.GITHUB))); assert.ok(!said.join().includes("github_pat"));
});
const look = (h, worldwide, force, more = {}) => ({ at: ago(h), signals: { aircraft: worldwide === null ? { status: "error", error: "x" } : { status: "ok", data: { worldwide, regions: { "Middle East": { all: worldwide }, "South Asia": { all: 9 } } } }, force: force ? { status: "ok", data: { countries: force } } : { status: "error" }, ...more } });
const looks = (...all) => { const by = {}; for (const r of all) (by[r.at.slice(0, 7)] ||= []).push(JSON.stringify(r)); for (const [m, l] of Object.entries(by)) put(`data/signals/${m}.jsonl`, l.join("\n") + "\n"); };
test("three days as lines: a failed reading is a gap and never zero, and a middle value needs six readings", async () => {
  looks(look(80, 999, null), look(8, 1, { Iran: { n: 3 } }), look(7, 2, null), look(6, 3, {}), look(5, null, { Iran: { n: 5 } }), look(4, 4, {}), look(3, 5, {}), look(2, 6, {}), look(1, 50, { Iran: { n: 40 }, Israel: { n: 9 } }));
  const b = (await get("trends")).body;
  assert.deepEqual(b.aircraft.points.map(p => p[1]), [1, 2, 3, null, 4, 5, 6, 50]); assert.equal(b.aircraft.middle, 3.5, "without the newest reading, which it is compared with");
  const iran = b.news.find(x => x.name === "Iran"); assert.deepEqual(iran.points.map(p => p[1]), [3, null, 0, 5, 0, 0, 0, 40]); assert.deepEqual(b.news.map(x => x.name), ["Iran", "Israel"]);
  assert.ok(b.ships.points.every(p => p[1] === null)); assert.equal(b.ships.middle, null);
  assert.deepEqual(lines([look(2, 1, {}), look(1, null, {})]).aircraft, { points: [[ago(2), 1], [ago(1), null]], middle: null });
});
test("no picture of India, Pakistan or the region around them, as intel/blocked.py has it", async () => {
  looks(look(1, 5, { India: { n: 90 }, Pakistan: { n: 80 }, Iran: { n: 3 } }));
  const text = (await get("trends")).text, rule = readFileSync(new URL("../../intel/blocked.py", import.meta.url), "utf8"), page = readFileSync(new URL("../situation.html", import.meta.url), "utf8");
  assert.ok(!/India|Pakistan|South Asia/.test(text) && text.includes("Iran"));
  assert.deepEqual(BLOCKED.regions, [...rule.match(/^REGIONS = \{(.*?)\}/m)[1].matchAll(/"([^"]+)"/g)].map(x => x[1]));
  for (const c of BLOCKED.countries) { assert.ok(rule.match(/^STATES = \{(.*?)\}/m)[1].includes(`"${c.toLowerCase()}"`)); assert.ok(page.match(/BARRED = new Set\((.*?)\)/)[1].includes(`"${c.toLowerCase()}"`)); }
});
test("the page's script can be read by a browser, and an alert that rests on news is not shown with its headline in the simple view", () => {
  const page = readFileSync(new URL("../situation.html", import.meta.url), "utf8");
  new Script(page.slice(page.indexOf(">", page.indexOf("<script")) + 1, page.indexOf("</script"))); // throws on a name given twice
  const list = n => page.match(new RegExp(`const ${n} = \\{(.*?)\\};`))[1], claims = [...list("BASIS").matchAll(/(\w+): \["CLAIM"/g)].map(x => x[1]);
  assert.deepEqual(claims, ["strike", "assess", "official"]); for (const k of claims) assert.ok(list("SAID").includes(`${k}: "`), k);
});
test("the page's own words: no question, no banned word, no emoji, nothing that moves", () => {
  const page = readFileSync(new URL("../situation.html", import.meta.url), "utf8"), code = page.slice(page.indexOf(">", page.indexOf("<script")) + 1, page.indexOf("</script")), code2 = readFileSync(new URL("../situation.js", import.meta.url), "utf8");
  const strings = s => { // every piece of text in quotes, also inside a template's ${ }, and no code between them
    const out = []; let i = 0, before = "";
    const code = end => { for (; i < s.length && s[i] !== end; i++) { const c = s[i];
      if (c === '"') { let t = ""; for (i++; s[i] !== '"'; i++) t += s[i] === "\\" ? s[i++] + s[i] : s[i]; out.push(t); }
      else if (c === "`") { let t = ""; for (i++; s[i] !== "`"; i++) if (s[i] === "$" && s[i + 1] === "{") { i += 2; out.push(t); t = ""; before = "{"; code("}"); } else t += s[i]; out.push(t); }
      else if (c === "{") { before = c; i++; code("}"); }
      else if (c === "/" && s[i + 1] === "/") while (s[i + 1] && s[i + 1] !== "\n") i++;
      else if (c === "/" && "(,=:[!&|?{};".includes(before)) { let set = false; for (i++; s[i] !== "/" || set; i++) { if (s[i] === "\\") i++; else if (s[i] === "[") set = true; else if (s[i] === "]") set = false; } }
      if (/\S/.test(s[i])) before = s[i]; } };
    code(); return out; };
  const words = [...strings(code), ...strings(code2), page.slice(page.indexOf("<body>"), page.indexOf("<script")).replace(/<[^>]+>/g, " ")].filter(s => s !== "?" && !/\w\?[a-z_]+=/.test(s)); // addresses may hold one
  assert.ok(words.length > 200 && words.includes("No event at grade 3 or 4 in the last 24 hours."));
  for (const s of words) {
    assert.ok(!s.includes("?"), s); assert.ok(!/\p{Extended_Pictographic}/u.test(s), s);
    assert.ok(!/\b(imminent|confirmed|proof|proves that|will (attack|strike|invade|bomb)|about to|world war|guaranteed|breaking|odds|polymarket|kalshi|welcome|dashboard|concerning|critical|alarming|dramatic|significant)\b/i.test(s), s);
  }
  assert.ok(!/@keyframes|animation:(?!none)/.test(page));
});
test("the desk's Robot view and its newest reading also get a month that is still shorter than the end asked for", async () => {
  const line = (at, pad = "") => JSON.stringify({ at, pad, signals: { official: { status: "ok", data: { action: "hold" } } } }) + "\n", on = { ...env, READINGS: env.DATA + "signals/", RUNS: env.DATA + "runs.json", STORE: { get: async () => null } };
  const ask = async p => (await call(on, "/api/" + p)).json(), file = `data/signals/${month}.jsonl`;
  assert.deepEqual([(await ask("robot")).signals, (await ask("latest")).at], [null, null]);
  put(file, line(ago(2)) + line(ago(1)));
  assert.ok((await ask("robot")).signals.includes(ago(1))); assert.ok(log.some(x => x[0] === 416));
  assert.deepEqual(await ask("latest"), { at: ago(1), official: "hold", force: null });
  put(file, line(ago(2), "x".repeat(4e5)) + line(ago(1)));
  log.length = 0;
  const long = (await ask("robot")).signals;
  assert.equal(long.trimEnd().split("\n").pop(), line(ago(1)).trim()); assert.ok(long.length <= 300002); assert.ok(log.some(x => x[0] === 206));
  assert.equal((await ask("latest")).at, ago(1));
});

// ---- the mind
const thought = o => JSON.stringify({ id: "a", at: ago(2), event: "event-x", region: "Middle East", question: "What?", state: "not enough evidence", judgement: "There is not enough evidence.", confidence: null, evidence: [{ id: "S1", kind: "sensor", source: "adsb.lol", day: "2027-01-20", text: "30 aircraft" }],
  claims: [{ id: "C1", kind: "claim", source: "White House", day: "2027-01-20" }], rivals: ["An exercise."], unread: { nga: "down" }, expects: [], ...o });
test("a thought keeps its claims apart from its evidence, also when the file mixes them", async () => {
  put("data/mind/state.json", { at: ago(1), said: "no event", record: null });
  put("data/mind/briefs.jsonl", [thought({}), thought({ id: "b", evidence: [{ id: "C2", kind: "claim", source: "Kremlin", day: "x" }, { id: "S2", kind: "sensor", source: "x", day: "y", mmsi: 211000000 }] }), JSON.stringify({ id: "c", at: ago(1), event: "e", held: ["banned wording"] }), "broken"].join("\n") + "\n");
  const { body } = await get("mind"), [held, b, a] = body.rows;
  assert.deepEqual([held.held, held.judgement], [["banned wording"], undefined]);
  assert.deepEqual([a.evidence.map(x => x.id), a.claims.map(x => x.id), a.unread], [["S1"], ["C1"], 1]);
  assert.deepEqual([b.evidence, b.claims.map(x => x.id)], [[], ["C1", "C2"]]);
  assert.equal(body.files[1].bad, 1);
});
test("the owner's mark goes to the workflow as one of three words about a brief that exists, and the last one is shown", async () => {
  put("data/mind/state.json", { at: ago(1), said: "x", record: null });
  put("data/mind/briefs.jsonl", [thought({}), thought({ id: "b" }), JSON.stringify({ id: "c", at: ago(1), event: "e", held: ["banned wording"] })].join("\n") + "\n");
  put("data/mind/marks.jsonl", [{ thought: "a", mark: "useful" }, { thought: "a", mark: "wrong" }, { thought: "b", mark: "<b>" }].map(x => JSON.stringify(x)).join("\n") + "\n");
  const rows = (await get("mind")).body.rows; assert.deepEqual(rows.map(r => r.mark), [undefined, undefined, "wrong"]);
  assert.equal((await post("mark", { thought: "b", mark: "not useful", region: "x" })).status, 202);
  assert.deepEqual(started(), [{ ref: "main", inputs: { action: "mark", thought: "b", mark: "not useful" } }]); log.length = 0;
  const why = "it mixes up who did what"; assert.equal((await post("mark", { thought: "b", mark: "wrong", why })).status, 202);
  assert.deepEqual(started(), [{ ref: "main", inputs: { action: "mark", thought: "b", mark: "wrong", why } }]); log.length = 0;
  for (const bad of [{ mark: "wrong", why: "words of my own" }, { mark: "useful", why }]) assert.equal((await post("mark", { thought: "b", ...bad })).status, 400);
  assert.deepEqual([(await post("mark", { thought: "b", mark: "great" })).status, (await post("mark", { thought: "zz", mark: "wrong" })).status, (await post("mark", { thought: "c", mark: "wrong" })).status, (await post("mark", { mark: "wrong" })).status], [400, 404, 404, 404]);
  assert.equal((await post("mark", { thought: "b", mark: "wrong" }, { on: env })).status, 503);
  assert.deepEqual(started(), []);
});
test("no thought yet is not the same as no answer", async () => {
  put("data/mind/state.json", { at: ago(1), said: "no event with two kinds of evidence", record: null });
  const { body } = await get("mind");
  assert.deepEqual([body.rows, body.files[1].state], [[], "missing"]);
});
test("the robot is given one step at a time, in the shape of steps.json and under the same daily cap", async () => {
  const STEPS = JSON.parse(readFileSync(new URL("../steps.json", import.meta.url))), asked = [], kv = new Map();
  const on = { ...env, STORE: { get: async k => kv.get(k) ?? null, put: async (k, v) => { kv.set(k, v); } }, AI: { run: async (model, o) => { asked.push(o.response_format.json_schema); return { choices: [{ message: { content: "{}" } }] }; } } };
  const ask = (body, headers = { "x-robot-key": "test-robot" }) => call(on, "/api/assess", { method: "POST", headers, body: JSON.stringify({ messages: [], ...body }) });
  for (const step of Object.keys(STEPS)) {
    assert.deepEqual(await (await ask({ step })).json(), { step, text: "{}" });
    assert.deepEqual([asked.at(-1).name, asked.at(-1).schema], [step, STEPS[step]]);
  }
  for (const step of ["constructor", "post", ""]) assert.equal((await ask({ step })).status, 400);
  assert.deepEqual([(await (await ask({})).json()).step, asked.at(-1).name, asked.at(-1).schema.required.includes("judgement")], [undefined, "assessment", true], "an assessment is asked for as before");
  await ask({ check: true }); assert.deepEqual([asked.at(-1).name, asked.at(-1).schema.required], ["check", ["bad"]]);
  assert.equal((await ask({ step: "frame" }, {})).status, 404, "the page cannot ask");
  for (let i = 6; i < 16; i++) assert.equal((await ask({ step: "look" })).status, 200);
  assert.equal((await ask({ step: "look" })).status, 429);
});
test("a card carries the credit its source asks for, and at most three links to articles, none that names an aircraft or ship", async () => {
  const links = ["https://a.example/strike-on-depot", "http://b.example/not-safe", "https://c.example/?mmsi=366999999", "https://d.example/2", "https://e.example/3", "https://f.example/4"];
  runs(run(1, [sig({ source: "gdelt", signal_type: "conflict_reports", family: "report", unit: "separate stories in 3 h", attributes: { sites: 9, kinds: { air_strike: 4 }, links } })]));
  const [r] = (await get("signals")).body.evidence;
  assert.match(r.credit, /GDELT Project, https:\/\/www\.gdeltproject\.org/);
  assert.deepEqual(r.links, ["https://a.example/strike-on-depot", "https://d.example/2", "https://e.example/3"]);
  const html = readFileSync(new URL("../situation.html", import.meta.url), "utf8");
  assert.ok(html.split("credit(r)").length > 2 && html.includes("credit(s)"), "shown beside an event, in the feed and in the provenance box");
});
