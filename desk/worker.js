// The desk: a private page where the owner uploads media and gives context, and a small locked store for the robot (intel/desk.py).
// Files arrive already encrypted. Each item has its own key, which is kept sealed with DESK_KEY and is deleted first when an item is wiped.
// Everything in the store also carries an end date, after which Cloudflare removes it by itself.
import PAGE from "./index.html";
import FONT from "../intel/fonts/ChakraPetch-Bold.ttf";

const DAY = 86400, HOUR = 3600;
const KEEP = { reserve: 30 * DAY, job: 2 * DAY, failed: 2 * DAY, ready: 3 * DAY }; // the longest anything may stay
const PART = 17 * 1024 * 1024;
const WRITER = "@cf/google/gemma-4-26b-a4b-it"; // Workers AI: works on the free plan, keeps nothing, trains on nothing
const text = { type: "string" }, list = { type: "array", items: text };
const ANSWER = { type: "object", properties: { headline: text, points: list, lines: list, caption: text }, required: ["headline", "points", "lines", "caption"] };
const READINGS = "https://raw.githubusercontent.com/knyqht/cniht-autopost/main/data/signals/";
const ROBOT = "https://api.github.com/repos/knyqht/cniht-autopost/actions/workflows/desk.yml/dispatches";
const SAFE = {
  "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "x-frame-options": "DENY",
  "strict-transport-security": "max-age=31536000", "x-robots-tag": "noindex", "permissions-policy": "camera=(), microphone=(), geolocation=()",
};
const now = () => Math.floor(Date.now() / 1000);
const json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { ...SAFE, "content-type": "application/json" } });
const stop = (status, error) => { throw Object.assign(new Error(error), { status }); };
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));
const raw = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

async function same(a, b) {
  const h = async s => b64(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return !!a && !!b && await h(a) === await h(b);
}

// Cloudflare Access has checked the visitor before this runs. Without it nobody gets in, and an address that is not listed does not either.
async function who(request, env, ctx) {
  if (!ctx.access) return null;
  if (request.headers.has("x-robot-key")) return await same(request.headers.get("x-robot-key"), env.ROBOT_KEY) ? "robot" : null;
  const email = (await ctx.access.getIdentity())?.email?.toLowerCase();
  return email && (env.OWNERS || "").toLowerCase().split(/[\s,]+/).includes(email) ? "owner" : null;
}

const lock = env => crypto.subtle.importKey("raw", raw(env.DESK_KEY), "AES-GCM", false, ["encrypt", "decrypt"]);
async function seal(env, id, key) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  return b64(iv) + "." + b64(await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: new TextEncoder().encode(id) }, await lock(env), raw(key)));
}
async function unseal(env, id, sealed) {
  const [iv, body] = sealed.split(".").map(raw);
  return b64(await crypto.subtle.decrypt({ name: "AES-GCM", iv, additionalData: new TextEncoder().encode(id) }, await lock(env), body));
}

async function item(env, id) {
  const { value, metadata } = await env.STORE.getWithMetadata("m:" + id);
  return value && metadata.ends > now() ? { sealed: value, ...metadata } : null;
}
const save = (env, id, sealed, meta) => env.STORE.put("m:" + id, sealed, { expiration: meta.ends, metadata: meta });

async function clear(env, prefix) {
  let cursor;
  do {
    const page = await env.STORE.list({ prefix, cursor });
    await Promise.all(page.keys.map(k => env.STORE.delete(k.name)));
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
}

// The robot's newest public reading, for the check on the page.
async function latest(env) {
  const d = new Date(), names = [0, 1].map(back => new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - back, 1)).toISOString().slice(0, 7));
  for (const n of names) {
    const r = await fetch(`${env.READINGS || READINGS}${n}.jsonl`, { headers: { range: "bytes=-120000" } });
    if (!r.ok) continue;
    const line = (await r.text()).trimEnd().split("\n").pop();
    try {
      const { at, signals: s } = JSON.parse(line);
      const good = k => s[k]?.status === "ok" ? s[k].data : null;
      return { at, official: good("official")?.action ?? null, force: good("force")?.countries ?? null };
    } catch { continue; }
  }
  return { at: null, official: null, force: null };
}

// Starts the robot at once. It is told nothing about the item, because its log is public. If this fails, the timer in desk.yml still finds the job.
async function wake(env) {
  if (!env.WAKE_TOKEN) return false;
  try {
    const r = await fetch(env.ROBOT || ROBOT, { method: "POST", signal: AbortSignal.timeout(8000), body: JSON.stringify({ ref: "main" }),
      headers: { authorization: `Bearer ${env.WAKE_TOKEN}`, accept: "application/vnd.github+json", "content-type": "application/json", "user-agent": "desk", "x-github-api-version": "2022-11-28" } });
    return r.ok;
  } catch { return false; }
}

async function api(request, env, role, path) {
  const { method } = request, owner = role === "owner";
  // another website open in the same browser must not be able to act here
  if (method !== "GET" && !["same-origin", null].includes(request.headers.get("sec-fetch-site"))) stop(403, "Not from this page.");
  if (path === "latest" && method === "GET") return json(await latest(env));
  if (path === "items" && method === "GET") {
    const { keys } = await env.STORE.list({ prefix: "m:" });
    return json(keys.map(k => ({ id: k.name.slice(2), ...k.metadata })).filter(m => m.ends > now() && (owner || m.state === "job")).sort((a, b) => b.made - a.made));
  }
  const m = path.match(/^items\/([0-9a-f]{32})(?:\/(done|think|(in|out)\/(\d{1,3})\/(\d{1,3})))?$/);
  if (!m) stop(404, "No such page.");
  const [, id, rest, side, n, i] = m, it = await item(env, id);
  if (!owner && it?.state !== "job") stop(404, "Not a job.");

  if (side) {
    const name = `f:${id}:${side}:${n}:${i}`;
    if (method === "GET") {
      const body = await env.STORE.get(name, "stream");
      return body ? new Response(body, { headers: { ...SAFE, "content-type": "application/octet-stream" } }) : stop(404, "This part is gone.");
    }
    if (method !== "PUT") stop(405, "Not possible.");
    if (owner ? side !== "in" || it : side !== "out") stop(403, "Not allowed.");
    const keep = owner ? KEEP[new URL(request.url).searchParams.get("keep")] : KEEP.ready;
    if (!keep) stop(400, "How long to keep it is missing.");
    const body = await request.arrayBuffer();
    if (!body.byteLength || body.byteLength > PART) stop(413, "This part is too large.");
    await env.STORE.put(name, body, { expiration: now() + keep });
    return json({ ok: true });
  }
  if (rest === "done" && method === "POST" && !owner) {
    const { state, note } = await request.json();
    if (!["ready", "failed"].includes(state)) stop(400, "Unknown result.");
    // the original files end with their job; the finished piece stays a little longer
    const ends = state === "ready" ? now() + KEEP.ready - HOUR : it.ends;
    await save(env, id, it.sealed, { state, kind: it.kind, note: String(note || "").slice(0, 200), made: it.made, ends });
    if (state === "ready") await clear(env, `f:${id}:in:`);
    return json({ ok: true });
  }
  if (rest === "think" && method === "POST" && !owner) { // words for the piece, from the owner's context; nothing is stored or logged here
    const { messages } = await request.json();
    if (!Array.isArray(messages) || JSON.stringify(messages).length > 60000) stop(413, "Too much to read.");
    const r = await env.AI.run(WRITER, { messages, max_completion_tokens: 4000, response_format: { type: "json_schema", json_schema: { name: "piece", schema: ANSWER } } });
    return json({ text: r.choices?.[0]?.message?.content || "" });
  }
  if (rest) stop(405, "Not possible.");
  if (method === "GET") {
    if (!it) stop(404, "This item is gone.");
    const { sealed, ...meta } = it;
    return json({ ...meta, key: await unseal(env, id, sealed) });
  }
  if (!owner) stop(403, "Not allowed.");
  if (method === "POST") {
    if (it) stop(409, "This item exists already.");
    const { key, state, kind } = await request.json();
    if (!["job", "reserve"].includes(state) || !["post", "reel", ""].includes(kind)) stop(400, "Unknown kind.");
    if (typeof key !== "string" || raw(key).length !== 32) stop(400, "Bad key.");
    const made = now(), ends = made + KEEP[state] - HOUR; // an hour before its files, so it never points at files that are gone
    await save(env, id, await seal(env, id, key), { state, kind, note: "", made, ends });
    return json({ id, state, kind, made, ends, woken: state === "job" && await wake(env) });
  }
  if (method === "DELETE") {
    await env.STORE.delete("m:" + id); // the key goes first: from here on the files cannot be read, even before they are gone
    await clear(env, `f:${id}:`);
    return json({ ok: true });
  }
  stop(405, "Not possible.");
}

export default {
  async fetch(request, env, ctx) {
    try {
      const role = await who(request, env, ctx);
      if (!role) return new Response("Not signed in.", { status: 403, headers: SAFE });
      const { pathname } = new URL(request.url);
      if (pathname.startsWith("/api/")) return await api(request, env, role, pathname.slice(5));
      if (pathname === "/font" && request.method === "GET") return new Response(FONT, { headers: { ...SAFE, "content-type": "font/ttf" } });
      if (pathname !== "/" || request.method !== "GET") return new Response("Not found.", { status: 404, headers: SAFE });
      const nonce = b64(crypto.getRandomValues(new Uint8Array(16)));
      return new Response(PAGE.replaceAll("__NONCE__", nonce), { headers: { ...SAFE, "content-type": "text/html; charset=utf-8", "content-security-policy":
        `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; img-src blob:; font-src 'self'; media-src blob:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'` } });
    } catch (e) {
      return json({ error: e.status ? e.message : "The store did not answer. It may be full for today; try again later." }, e.status || 503);
    }
  },
};
