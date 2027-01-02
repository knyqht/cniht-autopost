// The situation room on this PC: node desk/dev/room.mjs [folder], then open http://localhost:8788/situation
// The real worker.js, signed in as a test owner. It reads the public repo, or a folder laid out like the repo (data/, queue/, intel.toml). Header x-test-as: nobody tries it without a sign-in.
import "./load.mjs";
import { createServer } from "node:http";
import { readFile, readdir, stat } from "node:fs/promises";
import { createHash } from "node:crypto";
import { join, resolve, sep } from "node:path";
const { default: worker } = await import("../worker.js");

export async function files(root, log = []) { // stands in for raw.githubusercontent.com and for the two lists of GitHub's API
  const base = resolve(root), s = createServer(async (q, a) => {
    const url = new URL(q.url, "http://x"), path = decodeURIComponent(url.pathname);
    const send = (body, type = "application/json") => { const etag = `"${createHash("sha256").update(body).digest("hex")}"`; if (q.headers["if-none-match"] === etag) { log.push([304, path]); return a.writeHead(304, { etag }).end(); }
      const size = Number(q.headers.range?.match(/bytes=-(\d+)/)?.[1]), part = size && size <= body.length;
      if (size > body.length) { log.push([416, path]); return a.writeHead(416, { "content-range": `bytes */${body.length}` }).end(); } // as GitHub does
      log.push([part ? 206 : 200, path]);
      a.writeHead(part ? 206 : 200, { etag, "content-type": type, ...(part ? { "content-range": `bytes ${body.length - size}-${body.length - 1}/${body.length}` } : {}) }).end(part ? body.subarray(body.length - size) : body); };
    try {
      const flow = path.match(/^\/api\/actions\/workflows\/(\w+)\.yml\/(runs|dispatches)$/);
      if (flow?.[2] === "dispatches") { let body = ""; for await (const c of q) body += c; log.push(["POST", path, q.headers.authorization, JSON.parse(body)]); return a.writeHead(204).end(); }
      if (flow) { // runs/NAME.json: a list as GitHub gives it, newest first
        const since = url.searchParams.get("created")?.replace(">=", ""), all = JSON.parse(await readFile(join(base, "runs", flow[1] + ".json"))).filter(r => (!since || Date.parse(r.run_started_at) >= Date.parse(since)) && (!url.searchParams.get("status") || r.conclusion === url.searchParams.get("status")));
        return send(Buffer.from(JSON.stringify({ total_count: all.length, workflow_runs: all.slice(0, 1) })));
      }
      if (path.startsWith("/api/git/trees/")) return send(Buffer.from(JSON.stringify({ tree: (await readdir(join(base, "queue"), { recursive: true }).catch(() => [])).map(p => ({ path: p.split(sep).join("/") })) })));
      if (path === "/api/commits") return send(Buffer.from(JSON.stringify([{ commit: { committer: { date: (await stat(join(base, url.searchParams.get("path")))).mtime.toISOString() } } }])));
      const f = resolve(base, "." + path);
      if (!f.startsWith(base + sep)) throw Error("outside");
      send(await readFile(f));
    } catch { log.push([404, path]); a.writeHead(404).end(); }
  });
  await new Promise(go => s.listen(0, "127.0.0.1", go));
  const at = `http://127.0.0.1:${s.address().port}/`;
  return { server: s, log, env: { RAW: at, GITHUB: at + "api/", DATA: at + "data/", EVENTS: at + "api/actions/workflows/room.yml/dispatches" } };
}
export const call = (env, path, { as = "owner@example.test", ...init } = {}) => worker.fetch(new Request("http://localhost" + path, init), { OWNERS: "owner@example.test", ROBOT_KEY: "test-robot", ...env }, { access: as === "nobody" ? undefined : { getIdentity: async () => ({ email: as }) } });

if (process.argv[1] === import.meta.filename) {
  const env = process.argv[2] ? (await files(process.argv[2])).env : {};
  createServer(async (q, a) => {
    const body = []; for await (const c of q) body.push(c);
    const r = await call(env, q.url, { method: q.method, ...(body.length ? { body: Buffer.concat(body) } : {}), headers: Object.entries(q.headers).filter(([k]) => !["host", "connection"].includes(k)), as: q.headers["x-test-as"] });
    a.writeHead(r.status, Object.fromEntries(r.headers)).end(Buffer.from(await r.arrayBuffer()));
  }).listen(Number(process.env.PORT || 8788), "127.0.0.1", () => console.log("ready"));
}
