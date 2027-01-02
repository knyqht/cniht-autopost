// The situation room without a server, on GitHub Pages: the page (page.js) and its reader (situation.js) are the ones of the desk, and this stands between them where worker.js stands there.
// Everything is read from this same site: a copy of the robot's public files, made by desk/pages/build.mjs after every run. github.json holds what GitHub's API said at that moment.
import { question } from "./question.js";
import { situation } from "./situation.js";

const FORM = "https://github.com/knyqht/cniht-autopost/actions/workflows/room.yml", OLD = 90 * 6e4; // OLD as STALE in situation.html
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
export function install(w, base, told = () => {}) {
  const real = w.fetch.bind(w), env = { RAW: base, GITHUB: base + "api/" };
  let asked = null, when = 0;
  const copy = () => { // one look at the copy serves every panel that asks within half a minute
    if (Date.now() - when > 3e4) { when = Date.now(); asked = real(base + "github.json", { cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null).then(c => { told(c?.at ?? null); return c; }); }
    return asked;
  };
  w.fetch = async (url, how = {}) => {
    const at = String(url?.url ?? url);
    if (at.startsWith("/api/situation/")) {
      await copy();
      let wish = null;
      try {
        const r = await situation(new Request(new URL(at, base), { method: how.method, headers: how.headers, body: how.body }), env, at.slice(15).split("?")[0], {}, i => { wish = i; return true; });
        // no key may lie on a public page, so it starts nothing: the owner does it on GitHub, where he is signed in
        return wish ? json({ error: `This copy cannot start it. Open ${FORM}, press "Run workflow" and enter ${Object.entries(wish).map(([k, v]) => `${k}: ${v}`).join("; ")}.` }, 503) : r;
      } catch (e) { return json({ error: e.status ? e.message : "NO ANSWER" }, e.status || 503); }
    }
    if (at.startsWith(env.GITHUB)) { const c = await copy(), x = c?.answers?.[question(at.slice(env.GITHUB.length))]; return x === undefined || x === null ? json({}, 503) : json(x); } // not asked or not answered is no answer, never an empty one
    return real(at, { ...how, cache: "no-store" });
  };
}

if (typeof document !== "undefined") {
  const box = document.getElementById("copy");
  install(window, new URL("./", location.href).href, at => {
    const late = !at || Date.now() - new Date(at) > OLD;
    box.className = late ? "bad" : "mute"; box.textContent = at ? `${late ? "STALE COPY" : "Copy"} of ${at.slice(0, 16).replace("T", " ")}Z` : "AGE OF THIS COPY NOT KNOWN";
  });
  await import("./page.js");
}
