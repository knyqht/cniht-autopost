// Draws what the phone hands over. Every rule is in Rules.java; nothing is judged here. Texts from outside only ever become text, never HTML.
import { COUNTRIES } from "./world.js";
import { draw } from "./map.js";

const phone = window.phone, $ = id => document.getElementById(id), names = new Map(COUNTRIES.map(c => [c[0], c[1]]));
const LEVEL = { 3: "High", 2: "Medium", 1: "Low" }, KIND = { news: "News claim", list: "Official list", measured: "Measured", estimate: "Estimate" };
const MINUTE = 6e4, HOUR = 36e5, DAY = 864e5;
const memory = { view: null }; // where the map stood
const at = { tab: "now", code: "", shown: 0, busy: false, scroll: {}, find: "", reels: {}, map: null };
let all = null, feed = null;

// ---- making elements

function put(el, kids) { for (const k of kids.flat(9)) if (k !== null && k !== undefined && k !== false && k !== "") el.append(k); return el; }
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split("."), el = document.createElement(name);
  if (cls.length) el.className = cls.join(" ");
  for (const [k, v] of Object.entries(props ?? {})) if (k.startsWith("on")) el[k] = v; else if (v === true) el.setAttribute(k, ""); else if (v !== false && v !== undefined && v !== null) el.setAttribute(k, v);
  return put(el, kids);
}
function s(tag, props, ...kids) { const el = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(props)) el.setAttribute(k, v); return put(el, kids); }
const icon = (d, full) => s("svg", { viewBox: "0 0 24 24", width: 24, height: 24, fill: full ? "currentColor" : "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "square", "stroke-linejoin": "miter", "aria-hidden": "true" }, s("path", { d }));
const ICON = { now: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z", watch: "M12 3.5l2.6 5.5 6 .8-4.4 4.1 1.1 6L12 17l-5.3 2.9 1.1-6L3.4 9.8l6-.8z", forecasts: "M4 20V13M10 20V8M16 20V11M21 20V4", reels: "M6 3h12v18H6zM10.500 9v6l4-3z", settings: "M4 7h8M18 7h2M4 17h2M12 17h8M12 4v6h6V4zM6 14v6h6v-6z", back: "M15 5l-7 7 7 7", turn: "M19 12a7 7 0 1 1-2-5M17.500 3v4.500H13", go: "M9 6l6 6-6 6" };

// ---- words

const plain = (n, one, many) => `${n} ${n === 1 ? one : many}`;
function ago(t) {
  const d = Date.now() - t;
  if (!t) return "";
  if (d < 2 * MINUTE) return "just now";
  if (d < HOUR) return `${Math.round(d / MINUTE)} min ago`;
  if (d < DAY) return plain(Math.round(d / HOUR), "hour ago", "hours ago");
  return date(t);
}
const date = t => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long" }).format(t);
const clock = t => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }).format(t);
const hour = n => `${n % 12 || 12} ${n < 12 ? "am" : "pm"}`;
const the = n => /^(United|Central African|Dominican|Solomon|Marshall) |^(Netherlands|Philippines|Bahamas|Maldives|Gambia|Comoros|Seychelles)$/.test(n) ? `the ${n}` : n;

// ---- pieces

const level = n => h("span.level", { "data-level": n }, h("span.bars", { "aria-hidden": "true" }, [1, 2, 3].map(i => h(i <= n ? "i.on" : "i"))), LEVEL[n]);
const section = (title, ...kids) => h("section", null, title && h("h2", null, title), kids);
const more = (title, ...kids) => h("details", null, h("summary", null, title), kids);
const pick = (label, options, value, set) => h("div.pick", { role: "group", "aria-label": label }, options.map(([v, text]) => h("button", { "aria-pressed": String(v === value), onclick: () => set(v) }, text)));
const flip = (text, small, on, set) => h("button.switch", { role: "switch", "aria-checked": String(on), onclick: () => set(!on) }, h("span", null, text, small && h("span.small.mute", null, h("br"), small)), h("span.knob"));
const links = rows => h("ul.links", null, rows.map(r => h("li", null, h("a", { href: r.url, rel: "noreferrer" }, h("span", null, r.title ?? r.site), r.title && h("span.site", null, `${r.site}, ${ago(r.at)}`)))));

function card(c, here) {
  const why = c.why.match(/^(\w+): (.*)$/), open = c.code && !here;
  return h("article.card", null,
    h("div.head", null, level(c.level), h("span", null, KIND[c.kind]), h("time", null, ago(c.at))),
    h("h3", null, open ? h("button", { onclick: () => country(c.code) }, c.title) : c.title),
    h("p", null, c.text),
    h("p.why", null, h("b", null, `Why ${why[1].toLowerCase()}: `), why[2]),
    c.links?.length > 0 && more(plain(c.links.length, "source", "sources") + (c.links.length < c.n ? ` of ${c.n}` : ""), links(c.links)));
}

/** Three or more cards of the same kind and level become one. */
function joined(cards) {
  const out = [], groups = new Map();
  for (const c of cards) if (c.group) groups.set(c.group, [...groups.get(c.group) ?? [], c]);
  for (const c of cards) {
    const g = groups.get(c.group);
    if (!g || g.length < 3) out.push(card(c));
    else if (g[0] === c) out.push(h("article.card", null, h("div.head", null, level(c.level), h("span", null, KIND[c.kind]), h("time", null, ago(c.at))), h("h3", null, `The US raises its travel warning for ${g.length} countries`),
      h("p", null, `Now at level ${c.group.slice(-1)} of 4${c.group.endsWith("4") ? ": do not travel" : ""}. Such warnings can also follow crime, unrest or illness.`), h("div.chips", null, g.map(x => h("button", { onclick: () => country(x.code), disabled: !x.code }, x.name))), h("p.why", null, h("b", null, `Why ${LEVEL[c.level].toLowerCase()}: `), c.why.replace(/^\w+: /, ""))));
  }
  return out;
}

const score = f => h("article.card", null,
  h("h3", null, f.text),
  f.happened === undefined && !f.how
    ? [h("div.odds", null, h("b", null, f.chance[0].toUpperCase() + f.chance.slice(1)), h("span.num", null, `${Math.round(f.p * 100)}%`), h("span.bar", { "aria-hidden": "true" }, width(h("i"), f.p))), h("p.why", null, `Rests on ${f.basis.replace(/^Cniht's/, "Cniht's own")}. Will be checked by ${date(f.by)}.`)]
    : [h("p", null, h("b", null, f.happened === undefined ? "Void. " : f.happened ? "It happened. " : "It did not happen. "), f.happened === undefined ? "" : `Cniht had said ${f.chance} (${Math.round(f.p * 100)}%), which leaned the ${f.right ? "right" : "wrong"} way.`), h("p.why", null, [f.how, date(f.settled)].filter(Boolean).join(", "))]);
const width = (el, part) => { el.style.width = `${part * 100}%`; return el; };

/** News sites an hour over three days, with the usual number as a line to compare. */
function chart(times, line, usual) {
  const W = 360, H = 130, L = 30, x0 = Date.now() - 3 * DAY, x1 = times[times.length - 1], top = Math.max(10, ...line), step = [5, 10, 20, 25, 50, 100, 200].find(n => top / n <= 3) ?? 500, max = Math.ceil(top / step) * step;
  const X = t => L + (t - x0) / (x1 - x0) * (W - L - 6), Y = n => 8 + (1 - n / max) * (H - 30), box = h("div.chart"), tip = h("p.tip", { hidden: true });
  const points = line.map((n, i) => [X(times[i]), Y(n)]), cross = s("line", { y1: 8, y2: Y(0), stroke: "#f4f2ec", "stroke-width": 1, visibility: "hidden" }), dot = s("circle", { r: 5, fill: "#f4f2ec", stroke: "#0c0d10", "stroke-width": 2, visibility: "hidden" });
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `News sites that report armed force, each hour for three days. Newest: ${line[line.length - 1]}. Highest: ${Math.max(...line)}.` });
  for (let n = 0; n <= max; n += step) put(svg, [s("line", { x1: L, x2: W - 6, y1: Y(n), y2: Y(n), stroke: "#2c2f36", "stroke-width": 1 }), s("text", { x: L - 8, y: Y(n) + 4, "text-anchor": "end" }, String(n))]);
  for (let t = new Date(x0).setHours(24, 0, 0, 0); t < x1; t += DAY) put(svg, [s("text", { x: Math.min(Math.max(X(t), L + 16), W - 24), y: H - 4, "text-anchor": "middle" }, date(t).replace(/(\w{3})\w*$/, "$1"))]);
  put(svg, [s("polyline", { points: points.map(p => p.map(v => v.toFixed(1)).join()).join(" "), fill: "none", stroke: "#f4f2ec", "stroke-width": 2, "stroke-linejoin": "round" }), usual > 0 && s("line", { x1: L, x2: W - 6, y1: Y(usual), y2: Y(usual), stroke: "#a3a5ab", "stroke-width": 1.500, "stroke-dasharray": "5 4" }), cross, dot]);
  const show = e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W, i = points.reduce((b, p, j) => Math.abs(p[0] - px) < Math.abs(points[b][0] - px) ? j : b, 0);
    for (const [k, v] of [["x1", points[i][0]], ["x2", points[i][0]], ["visibility", "visible"]]) cross.setAttribute(k, v);
    for (const [k, v] of [["cx", points[i][0]], ["cy", points[i][1]], ["visibility", "visible"]]) dot.setAttribute(k, v);
    tip.textContent = `${plain(line[i], "site", "sites")}, ${clock(times[i])}`;
    tip.hidden = false;
    tip.style.left = `${Math.min(Math.max(points[i][0] / W * r.width, tip.offsetWidth / 2), r.width - tip.offsetWidth / 2)}px`;
  };
  svg.onpointerdown = svg.onpointermove = show;
  put(box, [svg, tip]);
  return [box, usual > 0 && h("p.small.mute", null, `The dashed line is the usual number, ${usual}. Touch the chart to read a value.`),
    more("All numbers", h("table", null, h("tr", null, h("th", null, "Reading"), h("th", null, "News sites")), line.map((n, i) => h("tr", null, h("td", null, clock(times[i])), h("td.num", null, n))).reverse()))];
}

// ---- screens

function levels() { const m = new Map(); for (const c of feed.cards) if (c.code) m.set(c.code, Math.max(m.get(c.code) ?? 0, c.level)); return m; }

function notes() {
  const out = [], age = Date.now() - feed.at;
  if (age > 3 * HOUR) out.push(h("div.note", null, h("p", null, `Cniht has not reported for ${plain(Math.round(age / HOUR), "hour", "hours")}. What you see here may be out of date.`)));
  else if (all.error === "offline") out.push(h("div.note", null, h("p", null, "No connection. You see what was saved on this phone.")));
  if (all.error === "unreadable") out.push(h("div.note", null, h("p", null, "A file from Cniht could not be read, so this may be incomplete.")));
  if (!all.bell) out.push(h("div.note", null, h("p", null, "Cniht can tell you when something big happens."), h("button.push.full", { onclick: () => phone.bell() }, "Turn on notifications")));
  return out;
}

function now() {
  const n = { 3: 0, 2: 0, 1: 0 }, canvas = h("canvas", { role: "img", "aria-label": "World map with the countries of the cards below" });
  for (const c of feed.cards) n[c.level]++;
  const cards = feed.cards.filter(c => at.shown ? c.level === at.shown : c.level > 1), air = feed.air;
  requestAnimationFrame(() => { if (canvas.isConnected) at.map = draw(canvas, levels(), country, memory); });
  return [notes(),
    h("div.map", null, canvas, h("div", null, h("button", { "aria-label": "Zoom out", onclick: () => at.map.zoom(.6) }, "\u2212"), h("button", { "aria-label": "Zoom in", onclick: () => at.map.zoom(1.7) }, "+"), h("button", { onclick: () => at.map.world() }, "World"))),
    h("div.counts", { role: "group", "aria-label": "Show one level only" }, [3, 2, 1].map(l => h("button", { "aria-pressed": String(at.shown === l), onclick: () => { at.shown = at.shown === l ? 0 : l; paint(); } }, h("b.num", null, n[l]), level(l)))),
    h("section", null, h("div.cards", null, cards.length ? joined(cards) : h("article.card", null, h("h3", null, at.shown ? `Nothing at level ${LEVEL[at.shown].toLowerCase()} now` : "Nothing big now"), h("p.mute", null, "Quiet hours are normal. Cniht keeps looking."))),
      !at.shown && n[1] > 0 && h("button.push", { onclick: () => { at.shown = 1; paint(); } }, `Show ${n[1]} at level low`)),
    air.regions && section("Military aircraft", h("p.mute.small", null, `${air.world} worldwide, seen ${ago(air.at)}. Only aircraft that send a public signal are counted, and never which one it is.`),
      h("table", null, h("tr", null, h("th", null, "Region"), h("th", null, "Now (usual)")), air.regions.map(r => h("tr", null, h("td", null, r.name), h("td.num", null, `${r.now}${r.usual === undefined ? "" : ` (${r.usual})`}`))))),
    feed.fleet.seas?.length > 0 && section("US aircraft carriers", h("p.mute.small", null, `From a weekly public report, ${date(Date.parse(feed.fleet.day))}.`), h("table", null, h("tr", null, h("th", null, "Sea or port"), h("th", null, "Carriers")), feed.fleet.seas.map(r => h("tr", null, h("td", null, r.sea), h("td.num", null, r.n)))))];
}

function countryPage() {
  const code = at.code, name = names.get(code), land = feed.countries[code] ?? {}, set = all.settings, on = code in set.watch, cards = feed.cards.filter(c => c.code === code), guesses = feed.forecasts.open.filter(f => f.code === code);
  if (feed.hidden.includes(code)) return h("div.title", null, h("h1", null, name), h("p", null, "Cniht does not cover this country. Its owner decided that it says nothing about India, Pakistan or Kashmir."));
  return [h("div.title", null, h("h1", null, name),
      flip("On my watchlist", on ? "" : "Get told when something changes here", on, v => { if (v) set.watch[code] = 2; else delete set.watch[code]; save(); }),
      on && h("div", null, h("p.label", null, "Notify me from level"), pick("Notify me from level", [[1, "Low"], [2, "Medium"], [3, "High"], [0, "Never"]], set.watch[code], v => { set.watch[code] = v; save(); }))),
    section("Now", h("div.cards", null, cards.length ? cards.map(c => card(c, true)) : h("article.card", null, h("p", null, `Nothing stands out in ${the(name)}.`)))),
    land.line && section("News sites that report armed force here", chart(feed.times, land.line, land.usual)),
    (land.travel || land.flights) && section("Official US lists", h("ul.list", null,
      land.travel?.map(t => h("li.choice", null, h("p", null, `Travel warning${land.travel.length > 1 ? ` for ${t.name}` : ""}: level ${t.level} of 4${t.level === 4 ? ", do not travel" : ""}`), h("p.mute.small", null, `Since ${date(Date.parse(t.day))}.${t.staff ? ` ${t.staff}` : ""}`))),
      land.flights?.map(f => h("li.choice", null, h("p", null, `Flight ${f.ban ? "ban" : "warning"} for US airlines: ${f.whole ? "the whole airspace" : "part of the airspace"}`), h("p.mute.small", null, [`Notice ${f.no}`, f.why, f.until && `until ${date(Date.parse(f.until))}`].filter(Boolean).join(", ")))))),
    guesses.length > 0 && section("Forecasts", h("div.cards", null, guesses.map(score))),
    land.heads && section("In the news", h("p.mute.small", null, "These are claims of news sites. Cniht has not checked them."), links(land.heads))];
}

function watch() {
  const codes = Object.keys(all.settings.watch).sort((a, b) => names.get(a) < names.get(b) ? -1 : 1), lv = levels(), found = h("ul.list");
  const row = code => h("li", null, h("button", { onclick: () => country(code) }, h("span.name", null, names.get(code), h("small", null, feed.hidden.includes(code) ? "Not covered" : feed.cards.find(c => c.code === code)?.title ?? "Nothing stands out")), lv.has(code) && !feed.hidden.includes(code) && level(lv.get(code)), icon(ICON.go)));
  const find = () => { const q = at.find.trim().toLowerCase(); found.replaceChildren(...(q ? COUNTRIES.filter(c => c[1].toLowerCase().includes(q)).sort((a, b) => b[1].toLowerCase().startsWith(q) - a[1].toLowerCase().startsWith(q)).slice(0, 8).map(c => row(c[0])) : [])); if (q && !found.children.length) found.append(h("li.choice", null, "No country has that name.")); };
  find();
  const busy = [...lv].filter(([c, l]) => l > 1 && !(c in all.settings.watch)).sort((a, b) => b[1] - a[1]).slice(0, 6);
  return [h("div.title", null, h("h1", null, "Watchlist")),
    section("", h("input.field", { type: "search", placeholder: "Find a country", "aria-label": "Find a country", autocomplete: "off", value: at.find, oninput: e => { at.find = e.target.value; find(); } }), found),
    codes.length ? section("You watch", h("ul.list", null, codes.map(row))) : section("You watch no country yet", h("p.mute", null, "Open a country and switch on \u201cOn my watchlist\u201d. You will be told when something changes there.")),
    busy.length > 0 && section("Busy now", h("ul.list", null, busy.map(([c]) => row(c))))];
}

function forecasts() {
  const f = feed.forecasts;
  return [h("div.title", null, h("h1", null, "Forecasts"), h("p", null, "Cniht says how likely something is, and later checks itself. These are estimates, not facts."),
      h("p.mute", null, f.scored ? `So far ${f.right} of ${f.scored} leaned the right way.${f.scored < 20 ? " That is too few to judge it by." : ""}` : "None has been checked yet.")),
    section("Open", h("div.cards", null, f.open.length ? f.open.map(score) : h("article.card", null, h("p.mute", null, "No open forecast now.")))),
    f.done.length > 0 && section("Checked", h("div.cards", null, f.done.slice(0, 20).map(score)))];
}

function reels() {
  return [h("div.title", null, h("h1", null, "Reels"), h("p.mute", null, "Made by Cniht. Watch each one in full before you post it.")),
    section("", h("div.cards", null, feed.reels.map(r => {
      const x = at.reels[r.name] ?? {}, head = h("div.head", null, h("span", null, r.wrong ? "Withdrawn" : r.posted ? "On Instagram" : r.kind === "carousel" ? "Pictures" : "Video"), h("time", null, ago(r.at)));
      if (r.wrong) return h("article.card.gone", null, head, h("h3", null, r.title), h("p", null, "This is wrong: Cniht had misread the news. Do not post it."));
      return h("article.card", null, head, h("h3", null, r.title), x.uri
        ? [h("p.mute", null, "Saved in your gallery, folder Cniht."), h("div.row", null, h("button.push.full", { onclick: () => phone.use(x.uri, x.type, false) }, "Open"), h("button.push", { onclick: () => phone.use(x.uri, x.type, true) }, "Share"), x.caption && h("button.push", { onclick: () => { phone.copy(x.caption); say("Caption copied."); } }, "Copy caption"))]
        : h("div.row", null, h("button.push", { disabled: x.busy, onclick: () => { at.reels[r.name] = { busy: true }; paint(); phone.reel(r.name); } }, x.busy ? "Saving\u2026" : "Save to gallery")));
    }), !feed.reels.length && h("article.card", null, h("p.mute", null, "No reel yet."))))];
}

function settings() {
  const set = all.settings, change = (k, v) => { set[k] = v; save(); };
  return [h("div.title", null, h("h1", null, "Settings")),
    section("Notifications",
      h("div.choice", null, all.bell ? h("p", null, "Notifications are on.") : h("p", null, "Notifications are off on this phone."), h("button.push", { onclick: () => phone.bell() }, all.bell ? "Sounds and channels" : "Turn on notifications")),
      h("div.choice", null, h("p", null, "From any country"), pick("From any country", [[3, "High only"], [2, "Medium too"], [0, "Never"]], set.all, v => change("all", v)), h("p.mute.small", null, "Countries on your watchlist have their own choice, on their page.")),
      h("div.choice", null, h("p", null, "Morning briefing"), pick("Morning briefing", [...[6, 7, 8, 9].map(n => [n, hour(n)]), [-1, "Off"]], set.brief, v => change("brief", v)), h("p.mute.small", null, "What changed in the last 24 hours, in one line.")),
      h("div.choice", null, flip("New reels", "When Cniht has finished one", set.reels, v => change("reels", v)))),
    section("If notifications come late", h("p.mute", null, "Android looks for news about every 15 minutes, and less often when the phone sleeps. Samsung phones also put apps to sleep that you rarely open. To stop that, open the app's page, then Battery, and choose Unrestricted."), h("div.choice", null, h("button.push", { onclick: () => phone.battery() }, "Open the app's page"))),
    section("How the levels work", h("dl.text", null,
      h("dt", null, level(3)), h("dd", null, "10 or more news sites say one state struck another, in two readings. A US travel warning rises to the highest level, or embassy staff leave. A new US flight ban covers a whole country. Three kinds of evidence point to one place. An explosion is listed near a nuclear test site."),
      h("dt", null, level(2)), h("dd", null, "3 or more news sites say a strike happened. Armed force is reported by 10 or more sites, or three times the usual number, twice in a row. A travel warning rises to level 3. A new flight ban or warning for part of a country."),
      h("dt", null, level(1)), h("dd", null, "4 or more news sites report armed force. An official notice is renewed or eased. A forecast is new or has been checked."))),
    section("What each word means", h("dl.text", null,
      h("dt", null, KIND.news), h("dd", null, "Someone wrote it. Cniht only counted how many sites do. It can be wrong, and sites copy from each other."),
      h("dt", null, KIND.list), h("dd", null, "It stands on a list of the US government."),
      h("dt", null, KIND.measured), h("dd", null, `Counted by instruments, such as aircraft signals or earthquake sensors.${feed?.learning ? " Until mid-January 2027 Cniht is still learning what is normal here, so few of these appear." : ""}`),
      h("dt", null, KIND.estimate), h("dd", null, "Cniht's own forecast. Not a fact."))),
    section("About", h("div.text", null,
      h("p.mute", null, "The app uses no AI. It sends nothing about you: your watchlist and choices stay on this phone. It only downloads Cniht's public files from GitHub, which sees your internet address as every website does."),
      h("p.mute", null, "Cniht says nothing about India, Pakistan or Kashmir. It can be wrong or late. Do not use it to decide whether you are safe."),
      h("p.mute", null, "News counts: GDELT. Aircraft: adsb.lol (Open Database License). Carriers: USNI News. Earthquakes: US Geological Survey. Map: Natural Earth. Lettering: Chakra Petch, SIL Open Font License."),
      h("p.mute", null, `Version ${all.version}`)))];
}

// ---- the frame

const TABS = { now: ["Now", now], watch: ["Watchlist", watch], forecasts: ["Forecasts", forecasts], reels: ["Reels", reels], settings: ["Settings", settings] };
const robot = () => s("svg", { viewBox: "0 0 24 23", width: 26, height: 25, "aria-hidden": "true" }, ...[["#ffcf6a", "M10 0h4v3h-4z"], ["#6b5f5c", "M11 3h2v4h-2z"], ["#d97757", "M1 7h22v16H1z"], ["#eea283", "M1 7h22v1H2v14H1z"], ["#a9533a", "M22 8h1v15H1v-1h21z"], ["#241b1a", "M3 11h18v8H3z"], ["#fff3dc", "M6 13h3v3H6zM15 13h3v3h-3z"]].map(([fill, d]) => s("path", { fill, d })));

function paint(top) {
  const y = top ? 0 : scrollY, turn = h(at.busy ? "button.icon.turn" : "button.icon", { "aria-label": "Look for news", onclick: look }, icon(ICON.turn));
  $("top").replaceChildren(...[at.code ? h("button.icon.back", { "aria-label": "Back", onclick: () => back() }, icon(ICON.back)) : robot(), h("b", null, "Cniht"), h("span.age", null, at.busy ? "Looking\u2026" : feed ? `Report: ${ago(feed.at)}` : ""), turn]);
  $("tabs").replaceChildren(...Object.entries(TABS).map(([k, [text]]) => h("button", { "aria-current": k === at.tab ? "page" : null, onclick: () => tab(k) }, icon(ICON[k]), text)));
  const body = at.tab === "settings" && !at.code ? settings() : !feed ? start() : at.code ? countryPage() : TABS[at.tab][1]();
  $("page").replaceChildren();
  put($("page"), [body]);
  scrollTo(0, y);
}

const start = () => h("div.title", null, h("h1", null, all.error ? "No news yet" : "Getting the newest readings\u2026"), h("p.mute", null, all.error ? "The app needs the internet once to start. Check your connection." : "The first time takes a few seconds."), all.error && !at.busy && h("button.push.full", { onclick: look }, "Try again"));

function read() { all = JSON.parse(phone.read()); feed = all.feed.cards ? all.feed : null; }
function save() { phone.save(JSON.stringify(all.settings)); read(); paint(); }
function look() { at.busy = true; paint(); phone.refresh(); }
function tab(k) { if (k === at.tab && !at.code) return scrollTo({ top: 0 }); at.tab = k; at.code = ""; paint(true); }
function country(code) { if (!at.code) at.scroll[at.tab] = scrollY; at.code = code; paint(true); $("page").focus({ preventScroll: true }); }
let quiet;
function say(text) { $("toast").textContent = text; $("toast").hidden = false; clearTimeout(quiet); quiet = setTimeout(() => { $("toast").hidden = true; }, 3500); }

// ---- what the phone calls

/** The back key. False when there is nothing to go back to. */
function back() {
  if (at.code) { at.code = ""; paint(true); scrollTo(0, at.scroll[at.tab] ?? 0); return true; }
  if (at.tab !== "now") { tab("now"); return true; }
  return false;
}
window.back = back;
window.fresh = () => { at.busy = false; const typing = document.activeElement?.matches("input"); read(); if (!typing) paint(); };
window.go = where => { if (!feed) return; if (where === "reels") tab("reels"); else if (where) country(where); else { at.code = ""; at.tab = "now"; paint(true); } };
window.say = say;
window.saved = text => { const x = JSON.parse(text); at.reels[x.name] = x.error ? {} : x; if (x.error) say("That did not work. Check the connection and try again."); paint(); };

read();
at.busy = !feed && !all.error;
paint(true);
setInterval(() => { if (!document.hidden && !document.activeElement?.matches("input")) { const a = document.querySelector("#top .age"); if (a && feed && !at.busy) a.textContent = `Report: ${ago(feed.at)}`; } }, MINUTE);
