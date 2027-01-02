// The situation room's reader: what the robot wrote down in public, filtered here and handed to the page row by row. It writes nothing: the two things the owner can set off are done by a GitHub workflow.
// Missing is said to be missing, never zero. Claims and evidence leave here in separate lists and are never sorted together.
import RULES from "./rules.json" with { type: "json" }; // made by dev/rules.py from the robot's own settings

const RAW = "https://raw.githubusercontent.com/knyqht/cniht-autopost/main/", GITHUB = "https://api.github.com/repos/knyqht/cniht-autopost/";
const MINUTE = 6e4, HOUR = 36e5, DAY = 24 * HOUR, FRESH = 30e3, MOST = 500;
const WINDOWS = { "1h": HOUR, "6h": 6 * HOUR, "24h": DAY, "7d": 7 * DAY };
const GRADE = ["", "one kind of evidence", "two kinds of evidence", "three kinds of evidence and an official statement", "four kinds of evidence from four sites"];
const IDENTITIES = new Set(RULES.identities), DOUBTFUL = new Set(RULES.doubtful), STATEMENTS = new Set(RULES.statements);
const stop = (status, error) => { throw Object.assign(new Error(error), { status }); };
const has = (o, k) => Object.hasOwn(o || {}, k), iso = t => new Date(t).toISOString(), minute = t => iso(t).slice(0, 16);
const day = t => iso(t).slice(0, 10), plain = v => v && typeof v === "object" && !Array.isArray(v) ? v : {};
const json = s => { try { return JSON.parse(s); } catch { return undefined; } };
const time = t => { const n = Date.parse(t); return Number.isFinite(n) ? n : null; };

// ---- no identities. signal.py refuses them already; this is the second lock
const SHIP = /\b(?:USS|USNS|USCGC|HMS|HMCS|HMAS|RFA|INS|ROKS|MV|M\/V)\s+(?:[A-Z][\w.'\u2019-]*\s?){1,4}/g, CALL = /\b(?:RCH|REACH|CNV|SPAR|FORTE|LAGR|JAKE|HOMER)\s?\d{2,4}\b/g;
const NUMBERS = /\b(?:MMSI|IMO|ICAO|hex)\b\W{0,3}\w*\d\w*|\b0x[0-9a-f]{40}\b/gi;
export const clean = s => typeof s === "string" ? s.replace(SHIP, "[ship withheld] ").replace(CALL, "[call sign withheld]").replace(NUMBERS, "[number withheld]").trim() : "";
const spoken = s => clean(s) === String(s ?? "").trim();
export function refused(x) { // an identity anywhere in the attributes
  if (Array.isArray(x)) return x.some(refused);
  if (x && typeof x === "object") return Object.entries(x).some(([k, v]) => IDENTITIES.has(k.toLowerCase()) || refused(v));
  return typeof x === "string" && !/^https?:/.test(x) && (/^[2-7]\d{8}$/.test(x) || /^(?=.*\d)(?=.*[a-f])[0-9a-f]{6}$/i.test(x) || /^0x[0-9a-f]{40}$/i.test(x));
}

// ---- reading. One copy per file stays in this worker's memory with its ETag, so a poll that finds nothing new costs GitHub a 304 and no allowance
const kept = new Map();
export const forget = () => kept.clear();
async function ask(env, url, headers) {
  const go = key => fetch(url, { headers: { ...headers, "user-agent": "desk", ...(key ? { authorization: `Bearer ${env.WAKE_TOKEN}` } : {}) }, signal: AbortSignal.timeout(8000) });
  const api = url.startsWith(env.GITHUB || GITHUB), r = await go(api && env.WAKE_TOKEN); // the token goes to GitHub's API only
  return api && env.WAKE_TOKEN && [401, 403].includes(r.status) ? go(false) : r; // an ended token must not close what anybody may read
}
// {state: "ok", "missing" or "unreachable", text, cached}. `need` says whether the end that was fetched reaches back far enough
// `as`: the name it is kept under, for an address that holds the time and so is never the same twice. `fresh`: how long it is not asked for again
async function read(env, url, { tail = 0, need = null, as = url, fresh = FRESH } = {}) {
  let old = kept.get(as);
  if (old?.busy) { await old.busy; old = kept.get(as); }
  const enough = e => !e?.part || (need ? need(e.text) : e.tail >= tail);
  const late = fresh > FRESH && old?.tried; // what is asked for seldom is not asked for at every poll when it does not come either
  if (old && !old.busy && Date.now() - (late || old.checked) < (late ? 2 * MINUTE : fresh) && enough(old)) return old;
  const work = (async () => {
    const good = old?.state === "ok" ? old : null;
    for (let size = Math.max(tail, good?.tail || 0); ; size *= 3) {
      const same = good && enough(good) && good.etag;
      let r = await ask(env, url, { ...(size ? { range: `bytes=-${size}`, "accept-encoding": "identity" } : {}), ...(same ? { "if-none-match": good.etag } : {}) });
      if (r.status === 416) r = await ask(env, url, {}); // GitHub refuses an end longer than the file, as in the first days of a month: then all of it
      if (r.status === 304 && same) return { ...good, checked: Date.now(), cached: false, tried: undefined };
      if (r.status === 404) return { state: "missing", checked: Date.now() };
      if (!r.ok) throw new Error("no answer");
      const from = Number((r.headers.get("content-range") || "").match(/bytes (\d+)-/)?.[1] || 0);
      let text = await r.text();
      if (from) text = text.slice(text.indexOf("\n") + 1); // the first line is cut
      const got = { state: "ok", text, etag: r.headers.get("etag"), checked: Date.now(), part: from > 0, tail: size };
      if (enough(got)) return got;
    }
  })().catch(() => old?.state === "ok" ? { ...old, cached: true, tried: Date.now() } : { state: "unreachable", checked: 0, tried: Date.now() });
  kept.set(as, { ...old, busy: work });
  const now = await work;
  kept.set(as, now);
  return now;
}
const raw = (env, path, how) => read(env, (env.RAW || RAW) + path, how);
// what the page is told about a file: enough to say NO DATA, STALE or LAST SEEN beside everything that rests on it
const told = (path, f, at, more = {}) => ({ path, state: f.state, at: at ?? null, ...(f.cached ? { seen: iso(f.checked) } : {}), ...more });

async function doc(env, path, at = () => null, more) {
  const f = await raw(env, path), d = f.state === "ok" ? json(f.text) : null, bad = f.state === "ok" && (!d || typeof d !== "object");
  return { d: bad ? null : d, file: told(path, bad ? { ...f, state: "malformed" } : f, d && !bad ? at(d) : null, more) };
}
// GitHub's date of the last change, for files that do not carry one themselves
async function changed(env, path) {
  const f = await read(env, `${env.GITHUB || GITHUB}commits?path=${path}&per_page=1`);
  return json(f.text || "")?.[0]?.commit?.committer?.date ?? null;
}

// The runs since a time from a monthly file: {runs, file}. A line that cannot be read is counted and passed over.
async function monthly(env, folder, since, guess, until = Infinity) {
  const now = new Date(Date.now()), names = [iso(now).slice(0, 7)], first = new Date(since).toISOString();
  if (first.slice(0, 7) !== names[0]) names.unshift(first.slice(0, 7));
  const need = text => { const at = text.slice(0, 60).match(/^\{"at": ?"([^"]+)"/)?.[1]; return !!at && at.slice(0, 19) <= first.slice(0, 19); };
  const got = await Promise.all(names.map(n => raw(env, `${folder}${n}.jsonl`, { tail: guess, need }))), runs = [];
  let bad = 0;
  for (const f of got) if (f.state === "ok") {
    f.lines ||= f.text.split("\n").filter(x => x.trim()).map(text => ({ text, at: text.slice(0, 60).match(/^\{"at": ?"([^"]+)"/)?.[1] }));
    for (const x of f.lines) {
      if (x.at && (x.at.slice(0, 19) < first.slice(0, 19) || time(x.at) > until)) continue;
      if (x.run === undefined) { const d = json(x.text); x.run = d && typeof d === "object" && d.signals && time(d.at) !== null ? d : null; }
      if (!x.run) bad++; else if (time(x.run.at) >= since) runs.push(x.run);
    }
  }
  const at = got.findLastIndex(f => f.state === "ok"), main = at < 0 ? got.length - 1 : at;
  const last = got.flatMap(f => f.lines || []).findLast(x => x.at)?.at;
  return { runs, file: told(`${folder}${names[main]}.jsonl`, got[main], last, { bad, ...(got.some(f => f.cached) ? { seen: iso(Math.min(...got.filter(f => f.cached).map(f => f.checked))) } : {}) }) };
}

// ---- places, as in intel/osint/config.py
const PLACES = new Map(RULES.places.map(p => [p.name, p]));
function km(a, b, c, d) {
  [a, b, c, d] = [a, b, c, d].map(x => x * Math.PI / 180);
  return 12742 * Math.asin(Math.sqrt(Math.sin((c - a) / 2) ** 2 + Math.cos(a) * Math.cos(c) * Math.sin((d - b) / 2) ** 2));
}
export function home([region, lat, lon]) {
  let name = PLACES.get(region)?.region ?? region;
  if (!has(RULES.regions, name) && lat !== undefined) {
    const size = b => (b[2] - b[0]) * (b[3] - b[1]);
    const hold = Object.entries(RULES.regions).filter(([, b]) => b[0] <= lat && lat <= b[2] && b[1] <= lon && lon <= b[3]).sort((x, y) => size(x[1]) - size(y[1]));
    name = hold[0]?.[0] ?? name;
  }
  return RULES.inside[name] ?? name;
}
export function weight([region, lat, lon]) {
  const near = RULES.places.filter(p => region === p.name || !has(RULES.regions, region) && lat !== undefined && km(lat, lon, p.lat, p.lon) <= p.km).map(p => p.weight);
  return Math.max(RULES.region_weight[region] ?? RULES.default_weight, ...near);
}

// ---- signals
const places = new Map(); // the same few places come in every run
const where = geo => { const k = geo.join("|"); if (!places.has(k)) { if (places.size > 2000) places.clear(); places.set(k, { home: home(geo), weight: weight(geo) }); } return places.get(k); };
function unpack(run) { // the stored line, as in intel/osint/store.py
  const out = [];
  let bad = 0;
  (Array.isArray(run.signals) ? run.signals : []).forEach((s, i) => {
    const proofs = (Array.isArray(s?.p) ? s.p : []).map(n => run.proofs?.[n]);
    const sound = s && s.source && s.signal_type && RULES.families.includes(s.family) && Number.isFinite(s.observed_value) && Number.isFinite(s.confidence) && Array.isArray(s.geo) && s.geo[0] && proofs.length && proofs.every(Array.isArray) && time(s.timestamp || run.at) !== null;
    if (!sound) { bad++; return; }
    out.push({ id: `${run.at}~${i}`, run: run.at, at: s.timestamp || run.at, s, proofs, ...where(s.geo) });
  });
  return { out, bad };
}
const unpacked = new WeakMap();
export function gather(runs) { // newest first. One thing read again at every run, such as one statement, counts once
  const all = [], once = new Set();
  let bad = 0;
  for (const run of runs.toReversed()) {
    if (!unpacked.has(run)) unpacked.set(run, unpack(run));
    const u = unpacked.get(run);
    bad += u.bad;
    for (const x of u.out) {
      if (x.s.timestamp) { const k = [x.s.source, x.s.signal_type, x.s.geo[0], x.at, x.s.attributes?.link || x.s.observed_value].join("|"); if (once.has(k)) continue; once.add(k); }
      all.push(x);
    }
  }
  return { all, bad };
}
async function combined(proofs) { // provenance_hash, as in intel/osint/signal.py
  const h = [...new Set(proofs.map(p => String(p[4])))].sort();
  if (h.length === 1) return h[0];
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(h.join(""))))].map(b => b.toString(16).padStart(2, "0")).join("");
}
const hash = x => x.hash ||= combined(x.proofs);
const host = url => { try { return new URL(url).hostname; } catch { return ""; } };
const moment = (source, type, region, at) => `${source}|${type}|${region}|${minute(at)}`;

// z-scores are worked out at every run and not stored with the signal; the digest keeps those far from normal. The digest names the wide region only.
function odd(digests) {
  const by = new Map();
  for (const line of digests) for (const u of line.unusual || []) if (time(u.at) !== null) by.set(moment(u.s, u.t, u.r, u.at), [...(by.get(moment(u.s, u.t, u.r, u.at)) || []), u]);
  return by;
}
function judge(all, digests, heart, last) {
  const by = odd(digests), twins = new Map();
  if (by.size) for (const x of all) { const k = moment(x.s.source, x.s.signal_type, x.home, x.at); if (by.has(k)) twins.set(k, (twins.get(k) || 0) + 1); }
  for (const x of all) {
    const { s } = x, k = by.size ? moment(s.source, s.signal_type, x.home, x.at) : "", found = by.get(k), normal = last?.normals?.[`${s.source}|${s.signal_type}|${s.geo[0]}`];
    delete x.shared; delete x.known; delete x.days;
    x.z = Number.isFinite(s.z_score) ? s.z_score : null; x.base = Number.isFinite(s.baseline_value) ? s.baseline_value : null;
    if (x.z !== null) { x.how = "stored"; continue; }
    if (found) { x.z = found.reduce((a, u) => Math.abs(u.z) > Math.abs(a) ? u.z : a, 0); x.how = twins.get(k) > 1 ? "shared" : "digest"; x.base ??= Number.isFinite(normal) ? normal : null; continue; }
    if (x.base !== null || Number.isFinite(normal)) { x.base ??= normal; x.how = "unstored"; continue; }
    if (!has(RULES.compared, s.signal_type)) { x.how = "never"; continue; }
    x.how = "learning";
    const since = time(heart?.sources?.[s.source]?.since); // earlier days on which there can be a reading: never more than this
    if (since !== null) x.days = Math.max(0, Math.min(RULES.days, Math.round((Date.parse(day(time(x.at))) - Date.parse(day(since))) / DAY)));
  }
}
const round = (n, d = 4) => n === null || n === undefined ? undefined : Number(n.toFixed(d));
async function row(x) {
  const { s } = x, a = plain(s.attributes), malformed = refused(a), flags = Array.isArray(s.flags) ? s.flags : [], claim = s.family === "claim", price = a.role === "prior_shift";
  if (malformed) console.warn("malformed signal: identities in attributes of", s.source, s.signal_type); // names the kind, never the value
  const { credit } = RULES.sources[s.source] || {}, links = !malformed && Array.isArray(a.links) ? a.links.filter(x => typeof x === "string" && /^https:\/\//.test(x) && !NAMED.test(x)).slice(0, 3) : [];
  const link = !malformed && spoken(a.title) && /^https:\/\//.test(a.link || "") ? a.link : undefined;
  return {
    id: x.id, at: iso(x.at).slice(0, 19) + "Z", badge: claim ? "CLAIM" : "EVIDENCE", family: s.family, type: s.signal_type, region: s.geo[0], ...(price ? { role: "prior_shift" } : { value: round(s.observed_value) }), unit: price ? undefined : s.unit,
    base: price ? undefined : round(x.base), z: x.z ?? undefined, how: x.how, days: x.days, conf: s.confidence, source: s.source, host: host(x.proofs[0][0]), hash: (await hash(x)).slice(0, 10), // the whole one is 64 long; ten find it again
    credit: credit || undefined, links: links.length ? links : undefined, flags: flags.length ? flags : undefined, doubtful: flags.some(f => DOUBTFUL.has(f)) || undefined, malformed: malformed || undefined,
    ...(claim && !malformed ? { by: clean(a.claim_provenance), title: clean(a.title) || undefined, link } : {}),
  };
}

async function digests(env, since) {
  const names = [];
  for (let t = Date.parse(day(since)); t <= Date.now(); t += DAY) names.push(`data/osint/digest/${day(t)}.jsonl`);
  const got = await Promise.all(names.map((n, i) => raw(env, n, i < names.length - 2 ? { fresh: 10 * MINUTE } : {}))), lines = []; // days that are over hardly change
  let bad = 0;
  for (const f of got) if (f.state === "ok") {
    f.lines ||= f.text.split("\n").filter(x => x.trim()).map(json);
    for (const d of f.lines) if (!d || time(d.at) === null) bad++; else if (time(d.at) >= since) lines.push(d);
  }
  const at = got.findLastIndex(f => f.state === "ok"), main = at < 0 ? got.length - 1 : at;
  return { lines, file: told(names[main], got[main], lines.at(-1)?.at, { bad, ...(got.some(f => f.state === "unreachable") ? { state: at < 0 ? "unreachable" : got[main].state, gap: true } : {}) }) };
}

// ---- events, from the digest: one entry for each region and window, as the newest run saw it
export function rank(e) { return has(e, "grade") ? RULES.grades.indexOf(e.grade) + 1 : Object.keys(e.f || {}).length > 1 ? 2 : 1; }
export function linked(lines) {
  const by = new Map();
  for (const d of lines) for (const e of d.events || []) {
    const k = `${e.r}|${e.from}`, old = by.get(k);
    by.set(k, { ...e, first: old?.first ?? d.at, last: d.at });
  }
  const strange = odd(lines);
  return [...by.values()].map(e => {
    const mine = [...strange.values()].map(v => v.at(-1)).filter(u => u.r === e.r && !u.d && time(u.at) >= time(e.from) && time(u.at) < time(e.to));
    return { region: e.r, from: e.from, to: e.to, score: e.score, grade: rank(e), word: GRADE[rank(e)] || "unknown grade", claims: e.claims || 0, escalated: has(e, "grade") ? rank(e) >= 3 : rank(e) > 1, first: e.first, last: e.last, weight: where([e.r]).weight,
      families: Object.entries(e.f || {}).map(([family, source]) => ({ family, source, z: mine.filter(u => u.f === family).reduce((a, u) => a === null || Math.abs(u.z) > Math.abs(a) ? u.z : a, null) })) };
  }).sort((a, b) => b.grade - a.grade || b.score - a.score);
}

// An event's own folder in queue/, named in the same way by intel/room.py. A piece counts as its brief only under this name: a piece about the same region may be about something else
export const folder = (region, from) => `event-${region.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}-${minute(from).replace("T", "-").replace(":", "")}`;
const left = (s, name) => plain(s.d?.tries)[name] >= 3; // given up after three tries, TRIES in intel/run.py
function brief(e, q, s) {
  const name = folder(e.region, e.from), files = q.by[name] || [], p = plain(s.d?.posted)[name], said = (s.d?.log || []).findLast(x => String(x?.text).startsWith(`Situation room: ${name} `));
  const state = p ? "piece" : files.includes("caption.txt") ? "queued" : files.length ? left(s, name) ? "left" : "stub" : q.file.state === "ok" && s.file.state === "ok" ? "none" : "unknown";
  return { name, state, zip: zipOf(p), said: said ? { at: said.at, text: clean(said.text).slice(`Situation room: ${name} `.length) } : undefined };
}
async function events(env, q) {
  const win = choice(q, "window", Object.keys(WINDOWS), "24h"), least = Number(choice(q, "grade", ["1", "2", "3", "4"], "3")), [{ lines, file }, kept, s] = await Promise.all([digests(env, Date.now() - WINDOWS[win]), queue(env), stateFile(env)]);
  const all = linked(lines);
  return { files: [file, kept.file, s.file], window: win, grade: least, rows: all.filter(e => least === 3 ? e.escalated : e.grade >= least).map(e => ({ ...e, brief: brief(e, kept, s) })), below: [1, 2, 3, 4].filter(g => g < least).map(g => ({ grade: g, word: GRADE[g], n: all.filter(e => e.grade === g && !(least === 3 && e.escalated)).length })) };
}
// every reading an event rests on, the doubted ones and the statements beside it, each list by itself
async function event(env, q) {
  const from = time(q.get("from")), region = q.get("region");
  if (from === null || !region || from < Date.now() - 9 * DAY || from > Date.now()) stop(400, "Which event is missing.");
  const [d, m, heart, last] = await Promise.all([digests(env, from), monthly(env, "data/osint/", from, 9e5), doc(env, "data/osint/heartbeat.json"), doc(env, "data/osint/digest/last.json")]), found = linked(d.lines).find(e => e.region === region && time(e.from) === from);
  if (!found) return { files: [d.file, m.file], event: null, evidence: [], doubted: [], claims: [] };
  const inside = t => time(t) >= from && time(t) < time(found.to), { all } = gather(m.runs), near = all.filter(x => x.home === region && inside(x.at));
  judge(near, d.lines, heart.d, last.d);
  const parts = await Promise.all([...odd(d.lines).values()].map(v => v.at(-1)).filter(u => u.r === region && inside(u.at)).sort((a, b) => a.at < b.at ? 1 : -1).map(async u => ({
    family: u.f, type: u.t, source: u.s, at: u.at, z: u.z, doubted: !!u.d, signals: await Promise.all(near.filter(x => x.s.family !== "claim" && moment(x.s.source, x.s.signal_type, x.home, x.at) === moment(u.s, u.t, u.r, u.at)).map(async x => ({ ...await row(x), fetched: x.proofs[0][1], url: x.proofs[0][0] }))),
  })));
  const claims = await Promise.all(near.filter(x => STATEMENTS.has(x.s.signal_type)).map(async x => ({ ...await row(x), fetched: x.proofs[0][1], url: x.proofs[0][0] })));
  return { files: [d.file, m.file], event: found, evidence: parts.filter(p => !p.doubted), doubted: parts.filter(p => p.doubted), claims };
}

// ---- where one signal comes from: id is RUN~NUMBER, as in every row
const NAMED = /\b(?:mmsi|imo|icao(?:24)?|hex|callsign|registration|wallet|proxywallet|user|address)[=/]|\b0x[0-9a-f]{40}\b/i; // an address that asks for one aircraft, ship or trader
function shown(a, price) { // attributes without identities. null: refused as a whole
  if (refused(a)) return null;
  if (price) return Object.fromEntries(Object.entries(a).filter(([k]) => ["role", "event_class", "event_classes", "markets"].includes(k)));
  const words = x => Array.isArray(x) ? x.every(words) : x && typeof x === "object" ? Object.values(x).every(words) : typeof x !== "string" || /^https?:/.test(x) || spoken(x), open = words(a);
  const tidy = x => Array.isArray(x) ? x.map(tidy) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).map(([k, v]) => [clean(k), tidy(v)])) : typeof x !== "string" ? x : /^https?:/.test(x) ? open && !NAMED.test(x) ? x : "withheld" : clean(x);
  return tidy(a);
}
async function provenance(env, q) {
  const [, run, no] = (q.get("id") || "").match(/^(\d{4}-\d\d-\d\dT[\d:.]+(?:Z|\+00:00))~(\d{1,5})$/) || [], at = time(run);
  if (at === null || at > Date.now() || at < Date.now() - 9 * DAY) stop(400, "Unknown value for id.");
  const { runs, file } = await monthly(env, "data/osint/", at, 9e5, at), line = runs.find(r => r.at === run), x = line && unpack(line).out.find(x => x.id === `${run}~${no}`);
  if (!x) return { files: [file], signal: null };
  const { z, how, days, base, ...signal } = await row(x), a = plain(x.s.attributes);
  return { files: [file], signal, run, hash: await hash(x), joined: new Set(x.proofs.map(p => p[4])).size > 1,
    payloads: x.proofs.map(([url, fetched, collector, version, sha256, bytes]) => ({ url: NAMED.test(url) ? null : url, host: host(url), fetched, collector, version, sha256, bytes })),
    fixture: false, flags: x.s.flags || [], attributes: shown(a, a.role === "prior_shift") }; // fixture: save() in intel/osint/store.py refuses test data, so what is stored never is
}

// ---- the feed
const SORTS = { priority: x => x.weight * Math.abs(x.z ?? 0), at: x => time(x.at), family: x => x.s.family, type: x => x.s.signal_type, region: x => x.s.geo[0], value: x => x.s.attributes?.role === "prior_shift" ? null : x.s.observed_value, unit: x => x.s.unit || null,
  base: x => x.base, z: x => x.z, conf: x => x.s.confidence, host: x => host(x.proofs[0][0]), hash: x => x.sorted };
function choice(q, name, allowed, otherwise) {
  const v = q.get(name);
  if (!v) return otherwise;
  return allowed.includes(v) ? v : stop(400, `Unknown value for ${name}.`);
}
const number = (q, name, otherwise, most) => { const v = q.get(name); return !v ? otherwise : /^\d{1,6}$/.test(v) && +v >= 1 ? Math.min(+v, most) : stop(400, `Unknown value for ${name}.`); };
function order(list, sort, down) {
  const get = SORTS[sort], sign = down ? -1 : 1;
  return list.map(x => [get(x), x]).sort(([a, x], [b, y]) => a === null || b === null ? (a === null) - (b === null) : a === b ? (x.run === y.run ? y.weight - x.weight : x.run < y.run ? 1 : -1) : (a < b ? -1 : 1) * sign).map(([, x]) => x);
}
async function signals(env, q) {
  const win = choice(q, "window", Object.keys(WINDOWS), q.get("hash") ? "7d" : "24h"), sort = choice(q, "sort", Object.keys(SORTS), "priority"), down = choice(q, "dir", ["asc", "desc"], "desc") === "desc";
  const family = choice(q, "family", RULES.families, ""), grade = Number(choice(q, "grade", ["1", "2", "3", "4"], "0")), limit = number(q, "limit", 200, MOST), page = number(q, "page", 1, 1e5);
  const theater = q.get("theater") || "", type = q.get("type") || "", source = q.get("source") || "", want = (q.get("hash") || "").toLowerCase(), since = Date.now() - WINDOWS[win];
  if (want && !/^[0-9a-f]{10,64}$/.test(want)) stop(400, "Unknown value for hash.");
  const [m, d, heart, last] = await Promise.all([monthly(env, "data/osint/", since, 9e5), digests(env, since), doc(env, "data/osint/heartbeat.json", x => x.at), doc(env, "data/osint/digest/last.json")]);
  const { all, bad } = gather(m.runs), facets = { types: [...new Set(all.map(x => x.s.signal_type))].sort(), sources: [...new Set(all.map(x => x.s.source))].sort(), theaters: [...new Set([...Object.keys(RULES.regions), ...all.map(x => x.home)])].sort() };
  judge(all, d.lines, heart.d, last.d);
  let list = all.filter(x => (!theater || x.home === theater || x.s.geo[0] === theater) && (!family || x.s.family === family) && (!type || x.s.signal_type === type) && (!source || x.s.source === source));
  if (grade) {
    const at = linked(d.lines).filter(e => e.grade >= grade);
    list = list.filter(x => x.z !== null && ["digest", "shared"].includes(x.how) && at.some(e => e.region === x.home && time(x.at) >= time(e.from) && time(x.at) < time(e.to)));
  }
  if (want || sort === "hash") { await Promise.all(list.map(async x => { x.sorted = await hash(x); })); if (want) list = list.filter(x => x.sorted.startsWith(want)); }
  const split = { evidence: list.filter(x => x.s.family !== "claim"), claims: list.filter(x => x.s.family === "claim") };
  // one run through both lists, evidence first: the line between them stays where it is whatever the order
  const both = [...order(split.evidence, sort, down), ...order(split.claims, sort, down)], cut = (page - 1) * limit, here = both.slice(cut, cut + limit), rows = await Promise.all(here.map(row));
  return { files: [{ ...m.file, bad: m.file.bad + bad }, d.file, heart.file], window: win, sort, dir: down ? "desc" : "asc", page, limit, runs: m.runs.length, total: both.length, totals: { evidence: split.evidence.length, claims: split.claims.length },
    evidence: rows.filter(r => r.badge === "EVIDENCE"), claims: rows.filter(r => r.badge === "CLAIM"), silent: silent(heart.d, m.runs), facets };
}
// the sources that could not be read at their last try. Shown whatever the filters are
export function silent(heart, runs) {
  return Object.entries(plain(heart?.sources)).filter(([, x]) => !String(x?.status).startsWith("ok")).map(([source, x]) => {
    const failed = runs.filter(r => has(r.status, source)), since = failed.filter(r => !x.ok || time(r.at) > time(x.ok)), known = RULES.sources[source];
    return { source, family: known?.family ?? null, host: known?.host ?? "", error: clean(String(x?.status ?? "no status").replace(/^no reading: /, "")), ok: x?.ok ?? null, runs: since.length, more: since.length === failed.length && runs.length > 0 && since[0] === runs[0] };
  }).sort((a, b) => b.runs - a.runs);
}

// ---- the live robot's own readings (intel/collect.py). They carry a source and a time, but no confidence and no hash, so they stay apart from the signals
const n = (v, word) => Number.isFinite(v) ? [`${v} ${word}`] : [];
const LIVE = { // what the newest reading says. Statements and headlines are claims: they tell what somebody said, not what happened
  aircraft: ["EVIDENCE", "military aircraft in view", d => [...n(d.worldwide, "worldwide"), ...Object.entries(plain(d.regions)).filter(([, r]) => r.all).sort((a, b) => where([b[0]]).weight - where([a[0]]).weight).map(([k, r]) => `${k} ${r.all}, tankers ${r.tanker}`)]],
  ships: ["EVIDENCE", "ships in the northern Baltic", d => [...n(d.seen, "seen"), ...n(d.moving, "moving"), ...n(d.tankers_moving, "tankers moving"), ...n(d.tankers_stopped, "tankers stopped")]],
  quakes: ["EVIDENCE", "earthquake list", d => [...n(d.count, "listed"), ...n(d.explosions?.length, "marked as explosions")]],
  airspace: ["EVIDENCE", "US flight limits", d => [...n(d.listed, "listed"), ...n(d.washington?.length, "over Washington")]],
  pizza: ["EVIDENCE", "crowds near the Pentagon", d => [`${d.reporting} of ${d.of} places reporting`, ...(d.reporting >= 3 ? n(d.level, "% full") : ["NO READING below 3 places"])]],
  official: ["CLAIM", "official statements", d => [...n(d.read, "read"), ...n(d.action?.length, "about force"), ...(d.failed?.length ? [`NO READING from ${d.failed.map(x => x.split(":")[0]).join(", ")}`] : [])]],
  force: ["CLAIM", "news titles about armed force, sites in this reading", d => Object.entries(plain(d.countries)).sort((a, b) => b[1].n - a[1].n).slice(0, 8).map(([k, v]) => `${k} ${v.n}`)],
  leads: ["CLAIM", "news titles about the services", d => [...n(d.read, "titles read"), ...n(d.stories?.length, "stories kept")]],
};
async function live(env) {
  const { runs, file } = await monthly(env, "data/signals/", Date.now() - DAY, 3e5), last = runs.at(-1);
  const rows = Object.entries(plain(last?.signals)).filter(([k]) => has(LIVE, k)).map(([k, s]) => {
    const [badge, what, say] = LIVE[k], back = runs.toReversed(), ok = back.findIndex(r => r.signals[k]?.status === "ok"), runsDown = ok < 0 ? back.length : ok;
    let values;
    if (s.status === "ok") try { values = say(s.data).map(clean); } catch { values = undefined; }
    return { kind: k, badge, what, source: clean(s.source), at: last.at, ...(values?.length ? { values } : { error: clean(String(s.error || "the layout changed").split(" for url")[0]), runs: runsDown }) };
  });
  return { files: [file], runs: runs.length, rows: [...rows.filter(r => r.badge === "EVIDENCE"), ...rows.filter(r => r.badge === "CLAIM")] };
}

// ---- three days of the same readings as lines, for the simple view. A reading that failed is null and leaves a gap: it is never drawn as zero
export const BLOCKED = { regions: ["South Asia"], countries: ["India", "Pakistan"] }; // as in intel/blocked.py: no counts of the region and nothing about these states
const SPAN = 3 * DAY, LEARNED = "2027-01-15"; // the first readings are from 1 January 2027, and a normal needs 14 days of them (intel/osint)
const middle = list => { const l = list.filter(Number.isFinite).sort((a, b) => a - b), h = l.length >> 1; return l.length < 6 ? null : l.length % 2 ? l[h] : (l[h - 1] + l[h]) / 2; }; // of fewer than six it says nothing
export function lines(runs) {
  const good = (r, k) => r.signals[k]?.status === "ok" ? plain(r.signals[k].data) : null, last = k => runs.findLast(r => good(r, k));
  const line = (k, pick) => { const points = runs.map(r => { const d = good(r, k), v = d && pick(d); return [r.at, Number.isFinite(v) ? v : null]; }), old = points.slice(0, -1).map(p => p[1]); return { points, middle: middle(old) }; };
  const places = Object.keys(plain(last("aircraft")?.signals.aircraft.data.regions)).filter(k => !BLOCKED.regions.includes(k));
  const top = Object.entries(plain(last("force")?.signals.force.data.countries)).filter(([k, v]) => !BLOCKED.countries.includes(k) && Number.isFinite(v?.n)).sort((a, b) => b[1].n - a[1].n || (a[0] < b[0] ? -1 : 1)).slice(0, 3).map(([k]) => k);
  return { aircraft: line("aircraft", d => d.worldwide), ships: line("ships", d => d.moving),
    regions: places.map(name => { const l = line("aircraft", d => d.regions?.[name]?.all); return { name, now: l.points.at(-1)[1], middle: l.middle }; }).sort((a, b) => (b.now ?? -1) - (a.now ?? -1) || (a.name < b.name ? -1 : 1)),
    news: top.map(name => ({ name: clean(name), ...line("force", d => plain(d.countries)[name]?.n ?? 0) })) }; // 0: fewer than two sites, which intel/collect.py does not list
}
async function trends(env) {
  const since = Date.now() - SPAN, { runs, file } = await monthly(env, "data/signals/", since, 4.5e5);
  return { files: [file], since: iso(Math.floor(since / HOUR) * HOUR), learning: Date.now() < time(LEARNED) ? LEARNED : undefined, ...lines(runs) };
}

// ---- alerts
const WHY = { // what each finder in intel/alert.py looks for, in its own words
  strike: "Many news sites say the US struck a state, or a state hit US forces", explosion: "The US earthquake list shows an explosion near a nuclear test site", travel: "A US travel warning or an order for embassy staff changed",
  flights: "A first or wider US flight ban is listed", tankers: "Refuelling planes in one region are far above normal in two readings", assess: "Many sites carry one lead, or news about armed force jumped above its normal", official: "An official statement about force",
};
const title = s => s.split("-").map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
export function alertsOf(state, now) {
  const rows = [], look = name => {
    const [, kind, about, on] = name.match(/^alert-([a-z]+)-(.+)-(\d{4}-\d\d-\d\d)$/) || [];
    return { name, kind: kind || "", place: about ? title(about) : name, region: RULES.states[about] ?? null, why: WHY[kind] || "Kind not listed", day: on };
  };
  for (const [name, p] of Object.entries(plain(state?.posted))) if (name.startsWith("alert-") && now - time(p?.at) < DAY) rows.push({ at: p.at, ...look(name), headline: clean(p.first) || undefined, zip: zipOf(p) });
  const made = new Set(rows.map(r => r.name));
  for (const x of state?.log || []) {
    const m = String(x?.text).match(/^(?:Looked into|Held back) (alert-\S+?)(?: and left it)?: (.*)$/);
    if (m && now - time(x.at) < DAY && !made.has(m[1])) rows.push({ at: x.at, ...look(m[1]), left: clean(m[2]) });
  }
  return rows.sort((a, b) => time(b.at) - time(a.at));
}
const zipOf = p => /^https:\/\/github\.com\/[\w./-]+\.zip$/.test(p?.zip || "") ? p.zip : undefined;
const stateFile = env => doc(env, "data/intel_state.json", d => d.ahead?.at ?? d.log?.at(-1)?.at ?? null);
async function alerts(env) {
  const { d, file } = await stateFile(env), since = d?.log?.[0]?.at ?? null;
  return { files: [file], rows: d ? alertsOf(d, Date.now()) : [], diary: since && Date.now() - time(since) < DAY ? since : undefined };
}

async function summary(env) {
  const [m, d, a] = await Promise.all([monthly(env, "data/osint/", Date.now() - DAY, 9e5), digests(env, Date.now() - DAY), alerts(env)]), ok = f => f.state === "ok";
  return { files: [m.file, d.file, a.files[0]], signals: ok(m.file) ? gather(m.runs).all.length : null, escalated: ok(d.file) ? linked(d.lines).filter(e => e.escalated).length : null,
    alerts: ok(a.files[0]) ? a.rows.filter(r => !r.left).length : null, left: ok(a.files[0]) ? a.rows.filter(r => r.left).length : null };
}

// ---- health. What a workflow did comes from GitHub's own list of runs, asked for every five minutes
const CREW = ["intel", "osint", "desk"], FEW = 20, UNREAD = 26 * HOUR; // UNREAD as in intel/osint/store.py
async function ran(env, name) {
  const from = Math.floor((Date.now() - DAY) / (10 * MINUTE)) * 10 * MINUTE, ask = (q, as) => read(env, `${env.GITHUB || GITHUB}actions/workflows/${name}.yml/runs?per_page=1&${q}`, { as: `runs ${name} ${as}`, fresh: 5 * MINUTE });
  const got = await Promise.all([ask(`created=${encodeURIComponent(">=" + iso(from).slice(0, 19) + "Z")}`, "day"), ask("status=success", "ok"), ask("status=failure", "bad")]), [d, ok, bad] = got.map(f => {
    const l = f.state === "ok" ? json(f.text) : null, r = l?.workflow_runs?.[0];
    return Array.isArray(l?.workflow_runs) && Number.isFinite(l.total_count) ? { n: l.total_count, run: r ? { at: r.run_started_at, state: r.conclusion || r.status, link: /^https:\/\/github\.com\/[\w./-]+$/.test(r.html_url || "") ? r.html_url : undefined } : null } : null; // null: no answer, which is not "never"
  });
  return { name, since: iso(from), runs: d?.n ?? null, few: d ? d.n < FEW : undefined, newest: d?.run ?? null, ok: ok && (ok.run || "never"), bad: bad && (bad.run || "never"), seen: got.some(f => f.cached) ? iso(Math.min(...got.filter(f => f.cached).map(f => f.checked))) : undefined };
}
export function sources(heart, lines, now) {
  const tried = {}, whole = lines.filter(l => has(l.bad, "*")).length;
  for (const l of lines) {
    for (const s of l.ok || []) (tried[s] ||= { ok: 0, bad: 0 }).ok++;
    for (const [s, why] of Object.entries(plain(l.bad))) { const t = tried[s] ||= { ok: 0, bad: 0 }; t.bad++; t.last = { at: l.at, why }; }
  }
  const said = s => clean(String(s).replace(/^no reading: /, "")), rank = { failing: 0, "not tried yet": 1, unknown: 1, healthy: 2, disabled: 3 };
  return { whole, rows: [...new Set([...Object.keys(RULES.sources), ...Object.keys(plain(heart?.sources))])].map(id => {
    const r = RULES.sources[id], h = heart?.sources?.[id], t = tried[id], fine = String(h?.status).startsWith("ok"), old = h && now - (time(h.ok) ?? time(h.since) ?? 0) > UNREAD;
    const state = r && (!r.enabled || r.gated && heart && !h) ? "disabled" : !heart ? "unknown" : !h ? "not tried yet" : fine && !old ? "healthy" : "failing", bad = t?.last && { at: t.last.at, why: said(t.last.why) };
    return { source: id, collector: r?.collector ?? null, host: r?.host ?? "", state, ok: h?.ok ?? null, bad: h && !fine && !bad ? { at: null, why: said(h.status) } : bad, old: state === "failing" && fine || undefined,
      up: t ? t.ok / (t.ok + t.bad) : null, read: t?.ok ?? 0, tries: t ? t.ok + t.bad : 0, reliability: r?.reliability ?? null, every: r?.every ?? null };
  }).sort((a, b) => rank[a.state] - rank[b.state] || (a.source < b.source ? -1 : 1)) };
}
const CRASH = /\bbroke\b|\bfailed\b|\bdid not work\b|(?:^|; |: )could not\b/i; // the last two are how intel/run.py words the same thing
export function crashes(log, now) { return (log || []).filter(x => time(x?.at) !== null && now - time(x.at) < DAY && CRASH.test(x.text)).sort((a, b) => time(b.at) - time(a.at)); }
async function health(env) {
  const now = Date.now(), moved = "data/osint/baseline_alerts.jsonl", [heart, sig, dig, alerts, s, crew] = await Promise.all([doc(env, "data/osint/heartbeat.json", x => x.at), monthly(env, "data/signals/", now - DAY, 3e5), digests(env, now - 7 * DAY), raw(env, moved), stateFile(env), Promise.all(CREW.map(n => ran(env, n)))]);
  const last = sig.runs.at(-1), status = Object.values(plain(heart.d?.sources)).map(x => String(x?.status).startsWith("ok")), kinds = Object.values(plain(last?.signals)).map(x => x?.status === "ok"), count = l => ({ ok: l.filter(Boolean).length, failed: l.filter(x => !x).length });
  const beats = { osint: heart.d ? { path: heart.file.path, at: heart.d.at, ...count(status) } : { path: heart.file.path, none: heart.file.state },
    intel: last ? { path: sig.file.path, instead: true, at: last.at, ...count(kinds) } : { path: sig.file.path, instead: true, none: sig.file.state }, desk: { none: "private" } }; // only osint.yml writes a heartbeat.json
  const rows = (alerts.text || "").split("\n").filter(x => x.trim()).map(json), good = rows.filter(r => r && time(r.at) !== null && r.signal_type && Number.isFinite(r.last_14_days) && Number.isFinite(r.last_60_days));
  const shifts = good.filter(r => now - time(r.at) < 30 * DAY).sort((a, b) => time(b.at) - time(a.at)).map(r => ({ at: r.at, source: r.source, type: r.signal_type, region: r.region, late: r.last_14_days, long: r.last_60_days, apart: r.spreads_apart }));
  const broke = s.d ? crashes(s.d.log, now) : null, since = s.d?.log?.[0]?.at ?? null, { rows: list, whole } = sources(heart.d, dig.lines, now);
  return { files: [heart.file, sig.file, dig.file, told(moved, alerts, good.at(-1)?.at, { bad: rows.length - good.length, note: "written only when a normal moves" }), s.file],
    workflows: crew.map(w => ({ ...w, beat: beats[w.name] })), sources: list, whole, counted: { runs: dig.lines.length, since: dig.lines[0]?.at ?? null }, shifts: alerts.state === "ok" ? shifts : null,
    broke: broke && { rows: broke.slice(0, 20).map(x => ({ at: x.at, text: clean(x.text) })), more: Math.max(0, broke.length - 20), since: since && now - time(since) < DAY ? since : undefined } };
}

// ---- pieces
async function queue(env) {
  const f = await read(env, `${env.GITHUB || GITHUB}git/trees/main:queue?recursive=1`), tree = json(f.text || "")?.tree, by = {};
  for (const x of Array.isArray(tree) ? tree : []) { const [name, file] = x.path.split("/"); if (file && /^[\w-]+$/.test(name)) (by[name] ||= []).push(file); }
  return { by, file: told("queue/", f.state === "ok" && !Array.isArray(tree) ? { ...f, state: "malformed" } : f, null) };
}
const shape = files => files.includes("reel.mp4") ? "reel" : files.some(f => /^slide-\d+\.jpg$/.test(f)) ? "carousel" : null;
async function briefs(env) {
  const [q, s, toml] = await Promise.all([queue(env), stateFile(env), raw(env, "intel.toml")]), posted = plain(s.d?.posted), auto = toml.text?.match(/^autopost\s*=\s*(true|false)/m)?.[1] ?? null;
  const names = new Set([...Object.keys(q.by), ...Object.keys(posted).filter(k => Date.now() - time(posted[k]?.at) < DAY)]);
  const rows = await Promise.all([...names].map(async name => {
    const p = posted[name], files = q.by[name] || [], stub = files.includes("event.json") && !files.includes("caption.txt");
    const made = stub ? json((await raw(env, `queue/${name}/event.json`)).text || "") : null;
    const head = made ? `Event without a piece: ${made.region}, from ${made.from}, grade ${made.grade} of 4` : p?.first ?? (files.includes("caption.txt") ? (await raw(env, `queue/${name}/caption.txt`)).text?.split("\n")[0] : undefined);
    const tag = p?.id ? "on instagram" : p ? auto === "false" ? "awaiting owner" : "handed over" : s.d ? stub ? left(s, name) ? "left" : "stub" : "in queue" : "unknown";
    return { name, headline: clean(head) || undefined, format: p?.kind || shape(files), at: p?.at ?? null, made: time(made?.made) !== null ? made?.made : undefined, zip: zipOf(p), id: p?.id ? String(p.id) : undefined, tag, slides: files.filter(f => /^slide-\d+\.jpg$/.test(f)).length, queued: files.length > 0 };
  }));
  return { files: [s.file, q.file], autopost: auto, rows: rows.sort((a, b) => (time(b.at) ?? Infinity) - (time(a.at) ?? Infinity) || (a.name < b.name ? -1 : 1)) };
}
// one slide of a piece in queue/, which is public already. The page may load pictures from here only
async function slide(env, q, headers) {
  const name = q.get("piece") || "", no = number(q, "n", 1, 20);
  if (!/^[\w-]{1,80}$/.test(name)) stop(400, "Unknown value for piece.");
  const r = await fetch(`${env.RAW || RAW}queue/${name}/slide-${no}.jpg`, { signal: AbortSignal.timeout(8000) });
  if (!r.ok) stop(r.status === 404 ? 404 : 503, "NO DATA");
  return new Response(r.body, { headers: { ...headers, "content-type": "image/jpeg", "cache-control": "private, max-age=3600" } });
}

// ---- forecasts, scored as in intel/forecast.py
export const chance = p => { for (const [hi, word] of RULES.chances) if (p * 100 <= hi || hi === 99) return word; };
async function forecasts(env, q) {
  const path = "data/forecasts.json", [{ d, file }, at] = await Promise.all([doc(env, path), changed(env, path)]), now = Date.now(), want = q.get("country");
  file.at = at; file.note = "saved only when a forecast opens or is settled";
  const all = Object.entries(plain(d)).filter(([, f]) => f && Number.isFinite(f.p) && time(f.by) !== null).map(([id, f]) => ({
    id, country: title(f.country || ""), slug: f.country, region: RULES.states[f.country] ?? null, question: clean(f.text), p: f.p, chance: chance(f.p), by: f.by, asked: f.asked,
    basis: Number.isFinite(f.of) ? `${f.yes} of ${f.of} past cases` : "the language model's reading of the evidence", state: f.void ? "voided" : f.outcome === true ? "settled-yes" : f.outcome === false ? "settled-no" : "open", over: f.outcome === null && !f.void && time(f.by) < now || undefined, settled: f.settled ?? null, how: clean(f.void || f.how) || undefined,
  }));
  const done = all.filter(f => f.state.startsWith("settled")), right = f => (f.p >= .5) === (f.state === "settled-yes");
  return { files: [file], active: all.filter(f => f.state === "open" && (!want || f.slug === want)).sort((a, b) => a.country < b.country ? -1 : a.country > b.country ? 1 : time(a.by) - time(b.by)),
    score: { settled: done.length, right: done.filter(right).length, voided: all.filter(f => f.state === "voided").length }, last: all.filter(f => f.state !== "open").sort((a, b) => (time(b.settled) ?? time(b.by)) - (time(a.settled) ?? time(a.by))).slice(0, 5).map(f => ({ ...f, right: f.state === "voided" ? undefined : right(f) })) };
}

// ---- the mind: what intel/mind.py thought about linked events. Evidence and claims leave in lists of their own; a brief that was held has no words
async function mind(env) {
  const path = "data/mind/briefs.jsonl", [s, f, m] = await Promise.all([doc(env, "data/mind/state.json", d => d.at), raw(env, path, { tail: 120000 }), raw(env, "data/mind/marks.jsonl", { tail: 30000 })]);
  const marks = Object.fromEntries((m.text || "").split("\n").filter(x => x.trim()).map(json).filter(x => x && MARKS.includes(x.mark)).map(x => [x.thought, x.mark])); // the last one counts
  const all = (f.text || "").split("\n").filter(x => x.trim()).map(json), good = all.filter(b => b && typeof b === "object" && time(b.at) !== null && (Array.isArray(b.held) || Array.isArray(b.evidence) && Array.isArray(b.claims)));
  const item = x => ({ id: x.id, kind: clean(x.kind), source: clean(x.source), day: clean(x.day), side: x.side, text: clean(x.text) || undefined });
  const rows = good.slice(-10).reverse().map(b => b.held ? { id: b.id, at: b.at, event: b.event, held: b.held.map(clean) } : {
    id: b.id, at: b.at, event: b.event, region: b.region, question: clean(b.question), state: b.state, judgement: clean(b.judgement), confidence: b.confidence ?? undefined, missing: b.missing, rivals: (b.rivals || []).map(clean),
    evidence: b.evidence.filter(x => x.kind !== "claim" && !refused(x)).map(item), claims: [...b.claims, ...b.evidence.filter(x => x.kind === "claim")].filter(x => !refused(x)).map(item),
    mark: has(marks, b.id) ? marks[b.id] : undefined, unread: b.unread ? Object.keys(b.unread).length : null, expects: (b.expects || []).map(e => ({ see: clean(e.see), way: e.way, by: e.by, p: e.p, chance: Number.isFinite(e.p) ? chance(e.p) : undefined })) });
  return { files: [s.file, told(path, f, good.at(-1)?.at, { bad: all.length - good.length })], said: clean(s.d?.said) || null, record: s.d?.record ?? null, rows: f.state === "unreachable" ? null : rows };
}

// ---- the official record
export function travel(w, now) {
  return Object.entries(plain(w?.travel)).filter(([, r]) => Array.isArray(r) && r.length).map(([slug, rows]) => {
    const x = rows.at(-1), old = rows.at(-2), fresh = x.seen && now - time(x.seen) < DAY, what = [];
    if (fresh) { if (!old) what.push("first listed"); else { if (old.level !== x.level) what.push(`level ${old.level} \u2192 ${x.level}`); if (!!old.staff !== !!x.staff) what.push(x.staff ? "staff order added" : "staff order removed"); } }
    return { slug, name: x.name, level: x.level, staff: clean(x.staff) || undefined, day: x.day, seen: x.seen || null, fresh: what.length ? what.join(", ") : undefined };
  }).sort((a, b) => b.level - a.level || (a.day < b.day ? 1 : a.day > b.day ? -1 : a.name < b.name ? -1 : 1));
}
export function flights(w, now) {
  const rows = [], ended = [];
  for (const x of Object.values(plain(w?.flights))) for (const [no, r] of Object.entries(plain(x.notices))) {
    const one = { name: x.name, no, kind: r.kind, area: r.area, from: r.from || null, until: r.until || null, why: clean(r.why) || undefined, title: clean(r.title), rule: r.rule || undefined, over: r.until && time(r.until) < now || undefined };
    if (r.gone) { if (now - time(r.gone) < DAY) ended.push({ ...one, gone: r.gone }); continue; }
    if (r.seen && now - time(r.seen) < DAY) {
      const old = Object.entries(x.notices).filter(([i, y]) => i !== no && y.kind === r.kind && !y.rule && (!y.gone || time(r.seen) - time(y.gone) < 2 * DAY)).sort((a, b) => (b[1].until || "") < (a[1].until || "") ? -1 : 1)[0];
      one.fresh = !old ? `new notice ${no}` : [`notice ${old[0]} \u2192 ${no}`, ...(old[1].area !== r.area ? [r.area === "all" ? "area expanded" : "area reduced"] : []), ...(old[1].until !== r.until && r.until ? ["end date changed"] : [])].join(", ");
    }
    rows.push(one);
  }
  const key = r => r.until && !r.over ? time(r.until) : r.over ? 1e15 : 2e15;
  return { rows: rows.sort((a, b) => key(a) - key(b) || (a.name < b.name ? -1 : 1)), ended };
}
export function fleet(w) {
  const days = Object.keys(plain(w?.fleet)).sort(), now = days.at(-1), before = days.at(-2);
  if (!now) return { day: null, before: null, rows: [], gone: [] };
  const a = w.fleet[now], b = before ? w.fleet[before] : {}, diff = (x, y) => y === undefined ? null : x - y;
  return { day: now, before: before ?? null, rows: Object.entries(a).sort((x, y) => y[1][0] - x[1][0] || y[1][1] - x[1][1] || (x[0] < y[0] ? -1 : 1)).map(([sea, [c, l]]) => ({ sea, carriers: c, landing: l, carriersBy: diff(c, b[sea]?.[0]), landingBy: diff(l, b[sea]?.[1]) })), gone: Object.keys(b).filter(s => !has(a, s)).map(sea => ({ sea, carriers: b[sea][0], landing: b[sea][1] })) };
}
const ARMS = Object.entries(RULES.arms).map(([k, v]) => [k, new RegExp(v, "i")]);
export const armsClass = what => ARMS.find(([, r]) => r.test(what))?.[0] ?? "support and other";
async function watch(env) {
  const path = "data/studies/arms.json", [w, a, at] = await Promise.all([doc(env, "data/watch.json", d => d.read, { note: "read every 3 hours" }), doc(env, path), changed(env, path)]), now = Date.now();
  a.file.at = at; a.file.note = "read once a day, saved with every look";
  const sales = (a.d?.rows || []).filter(r => r?.day && Number.isFinite(r.usd)).sort((x, y) => x.day < y.day ? 1 : -1).map(r => ({ day: r.day, buyer: r.buyer, usd: r.usd, what: clean(r.what), class: armsClass(r.what || ""), no: r.no, doc: /^[\d-]+$/.test(r.doc || "") ? r.doc : undefined }));
  return { files: [w.file, a.file], travel: travel(w.d, now), flights: flights(w.d, now), fleet: fleet(w.d), arms: { rows: sales.filter(r => now - time(r.day) < 30 * DAY), newest: sales[0] ?? null } };
}

// ---- the door. The worker has checked before this that the owner is asking
const ROUTES = { summary, alerts, events, event, signals, provenance, live, trends, briefs, forecasts, mind, watch, health };
const ACTS = { escalate: "alert", stub: "brief", mark: "mark" }, MARKS = ["useful", "not useful", "wrong"], WRONG = ["it mixes up who did what", "it is about something older", "its sources do not say it", "it takes a claim for a finding", "another explanation was right"]; // as in intel/room.py
// Hands an event to .github/workflows/room.yml, which reads the event again itself. Nothing is written or sent from here, and the answer says no more than that
async function act(request, env, path, headers, start) {
  const want = plain(json((await request.text()).slice(0, 1000))), from = time(want.from), done = () => new Response(JSON.stringify({ handed: iso(Date.now()) }), { status: 202, headers: { ...headers, "content-type": "application/json" } });
  if (path === "mark") { // the owner's word on a thought. It changes no weight and no answer; the next thoughts about that region are told
    if (!MARKS.includes(want.mark)) stop(400, "Which mark is missing.");
    if (want.why && (want.mark !== "wrong" || !WRONG.includes(want.why))) stop(400, "There is no such reason.");
    const { rows } = await mind(env);
    if (!rows?.some(r => !r.held && r.id === want.thought)) stop(rows ? 404 : 503, rows ? "There is no brief of this thought. Nothing was handed over." : "NO DATA: GitHub did not answer. Nothing was handed over.");
    if (!await start({ action: "mark", thought: want.thought, mark: want.mark, ...(want.why ? { why: want.why } : {}) })) stop(503, "GitHub did not take it. Nothing was handed over.");
    return done();
  }
  if (typeof want.region !== "string" || from === null || from < Date.now() - 9 * DAY || from > Date.now()) stop(400, "Which event is missing.");
  const d = await digests(env, from), e = linked(d.lines).find(e => e.region === want.region && time(e.from) === from);
  if (!e) stop(d.file.state === "unreachable" ? 503 : 404, d.file.state === "unreachable" ? "NO DATA: GitHub did not answer. Nothing was handed over." : "This event is not in the digest. Nothing was handed over.");
  if (path === "escalate" ? e.grade < 3 : !e.escalated) stop(409, `Grade ${e.grade} of 4 is too low. Nothing was handed over.`);
  if (path === "stub") {
    if (Date.now() - time(e.to) > 2 * DAY) stop(409, "The event ended more than 48 hours ago, which is too long for a piece. Nothing was handed over."); // FRESH in intel/room.py
    const [q, s] = await Promise.all([queue(env), stateFile(env)]), { state } = brief(e, q, s);
    if (state !== "none") stop(state === "unknown" ? 503 : 409, state === "unknown" ? "NO DATA: what is in queue/ is not known. Nothing was handed over." : "This event has a folder in queue/ or a piece. Nothing was handed over.");
  }
  if (!await start({ action: ACTS[path], region: e.region, from: e.from })) stop(503, "GitHub did not take it. Nothing was handed over.");
  return done();
}
export async function situation(request, env, path, headers, start) {
  if (has(ACTS, path) && request.method === "POST") return act(request, env, path, headers, start);
  if (request.method !== "GET" || has(ACTS, path)) stop(405, "Not possible.");
  const q = new URL(request.url).searchParams;
  if (path === "slide") return slide(env, q, headers);
  if (!has(ROUTES, path)) stop(404, "No such page.");
  const body = JSON.stringify(await ROUTES[path](env, q));
  const tag = `"${[...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body)))].slice(0, 12).map(b => b.toString(16).padStart(2, "0")).join("")}"`;
  const head = { ...headers, etag: tag };
  if ((request.headers.get("if-none-match") || "").replace(/^W\//, "") === tag) return new Response(null, { status: 304, headers: head });
  return new Response(body, { headers: { ...head, "content-type": "application/json" } });
}
