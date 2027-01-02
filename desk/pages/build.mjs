// Makes the situation room for GitHub Pages: node desk/pages/build.mjs FOLDER   (.github/workflows/pages.yml runs it)
// It copies only what is public in this repository already, and asks GitHub's API what the page cannot ask by itself. GITHUB_TOKEN is used here and never written down.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { question } from "./question.js";

const ROOT = resolve(import.meta.dirname, "../.."), API = "https://api.github.com/repos/knyqht/cniht-autopost/", CREW = ["intel", "osint", "desk"]; // CREW as in situation.js
const FILES = ["intel.toml", "data/watch.json", "data/forecasts.json", "data/intel_state.json", "data/studies/arms.json"], FOLDERS = ["data/osint", "data/signals", "data/mind"];

const swap = (text, pairs) => pairs.reduce((t, [a, b, n = 1]) => { if (t.split(a).length !== n + 1) throw new Error(`the page changed, build.mjs must follow: ${a}`); return t.replaceAll(a, () => b); }, text);

export function page(html) {
  const part = tag => { const m = html.match(new RegExp(`<${tag} nonce="__NONCE__">([\\s\\S]*?)</${tag}>`)); if (!m) throw new Error(`no ${tag} in the page`); return m; }, style = part("style"), script = part("script");
  return {
    "style.css": swap(style[1], [["url(/font)", "url(font.ttf)"]]),
    "page.js": swap(script[1], [["/api/situation/slide?piece=${r.name}", "queue/${r.name}/slide-1.jpg", 2], ['const link = o => "/situation" + (', "const link = o => location.pathname + ("],
      [`e.target.closest("a[href^='/situation']")`, "e.target.closest(`a[href^='${location.pathname}']`)"], ['"OWNER"', '"PUBLIC COPY"']]),
    "index.html": swap(html, [[style[0], '<link rel="stylesheet" href="style.css">'], [script[0], '<script type="module" src="start.js"></script>'], ['<span id="fresh">', '<span id="copy"></span><span id="fresh">'],
      ['<meta charset="utf-8">', `<meta charset="utf-8">\n<meta name="robots" content="noindex">\n<meta name="referrer" content="no-referrer">\n<meta http-equiv="content-security-policy" content="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'">`]]),
  };
}

// Of files by month or day only the newest: the page looks back seven days
const recent = (name, now) => { const m = name.match(/^(\d{4}-\d\d)(-\d\d)?\.jsonl$/); return !m || Date.parse(m[1] + (m[2] || "-28")) > now - (m[2] ? 12 : 40) * 864e5; };

export const questions = now => [...["data/forecasts.json", "data/studies/arms.json"].map(p => `commits?path=${p}&per_page=1`),
  ...CREW.flatMap(n => [`created=${encodeURIComponent(">=" + new Date(now - 864e5).toISOString().slice(0, 19) + "Z")}`, "status=success", "status=failure"].map(q => `actions/workflows/${n}.yml/runs?per_page=1&${q}`))];
// only the fields the page reads: the rest would name people and addresses for nothing
const slim = x => Array.isArray(x) ? x.slice(0, 1).map(c => ({ commit: { committer: { date: c.commit?.committer?.date } } })) : { total_count: x.total_count, workflow_runs: (x.workflow_runs || []).slice(0, 1).map(r => ({ run_started_at: r.run_started_at, status: r.status, conclusion: r.conclusion, html_url: r.html_url })) };

export async function build(to, { root = ROOT, now = Date.now(), get = fetch, key = process.env.GITHUB_TOKEN } = {}) {
  const put = (name, text) => { const f = join(to, name); mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, text); };
  for (const [name, text] of Object.entries(page(readFileSync(join(ROOT, "desk/situation.html"), "utf8")))) put(name, text);
  put("situation.js", swap(readFileSync(join(ROOT, "desk/situation.js"), "utf8"), [['import RULES from "./rules.json" with { type: "json" };', `const RULES = ${JSON.stringify(JSON.parse(readFileSync(join(ROOT, "desk/rules.json"), "utf8")))};`]])); // not every browser takes JSON as a module
  for (const f of ["start.js", "question.js"]) put(f, readFileSync(join(ROOT, "desk/pages", f), "utf8"));
  cpSync(join(ROOT, "intel/fonts/ChakraPetch-Bold.ttf"), join(to, "font.ttf"));
  for (const f of FILES) if (existsSync(join(root, f))) { mkdirSync(dirname(join(to, f)), { recursive: true }); cpSync(join(root, f), join(to, f)); }
  for (const f of FOLDERS) if (existsSync(join(root, f))) cpSync(join(root, f), join(to, f), { recursive: true, filter: s => statSync(s).isDirectory() ? !s.endsWith("audit") : recent(s.split(/[\\/]/).at(-1), now) });
  const queue = existsSync(join(root, "queue")) ? readdirSync(join(root, "queue"), { recursive: true }).map(p => p.replaceAll("\\", "/")).filter(p => statSync(join(root, "queue", p)).isFile()) : [];
  for (const p of queue) if (/^[\w-]+\/(slide-1\.jpg|caption\.txt|event\.json)$/.test(p)) { mkdirSync(dirname(join(to, "queue", p)), { recursive: true }); cpSync(join(root, "queue", p), join(to, "queue", p)); }
  const ask = async q => { try { const r = await get(API + q, { headers: { accept: "application/vnd.github+json", "user-agent": "pages", ...(key ? { authorization: `Bearer ${key}` } : {}) }, signal: AbortSignal.timeout(15000) }); return r.ok ? slim(await r.json()) : null; } catch { return null; } };
  const answers = Object.fromEntries(await Promise.all(questions(now).map(async q => [question(q), await ask(q)])));
  answers[question("git/trees/main:queue?recursive=1")] = { tree: queue.map(path => ({ path })) };
  put("github.json", JSON.stringify({ at: new Date(now).toISOString(), answers }));
  put(".nojekyll", "");
  return Object.values(answers).filter(x => x === null).length;
}

if (process.argv[1] === import.meta.filename) {
  const lost = await build(resolve(process.argv[2] || "_site"));
  console.log(`built, ${lost} questions without an answer`);
}
