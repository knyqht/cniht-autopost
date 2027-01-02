// The dotted map. One colour for each level, rings on countries with a card, names where there is room. The list under the map says the same in words.
import { STEP, NORTH, COUNTRIES, ROWS } from "./world.js";

const COLORS = { 3: "#ff4d5a", 2: "#ffe600", 1: "#a3a5ab" }, LAND = "#343842", EAST = 360, SOUTH = ROWS.length * STEP;
const dots = []; // [x, y, country], in degrees from the upper left corner
ROWS.forEach((runs, r) => { let x = 0; for (let i = 0; i < runs.length; i += 2) { if (runs[i] !== -2) for (let k = 0; k < runs[i + 1]; k++) dots.push([(x + k) * STEP, r * STEP, runs[i]]); x += runs[i + 1]; } });
const place = new Map(COUNTRIES.map(([code, name, lon, lat], i) => [code, { code, name, i, x: lon + 180, y: NORTH - lat }]));

/** levels: Map of code to 1, 2 or 3. open(code) is called when somebody taps a country. */
export function draw(canvas, levels, open, memory) {
  const marks = [...levels].filter(([c]) => place.has(c)).map(([c, level]) => ({ ...place.get(c), level })).sort((a, b) => b.level - a.level), by = new Map(marks.map(m => [m.i, m.level])), g = canvas.getContext("2d");
  let w = 0, h = 0, v = memory.view; // v: degrees at the left and upper edge, pixels for one degree
  const least = () => w / EAST; // all the way around

  const hold = () => {
    v.s = Math.min(Math.max(v.s, least()), 14);
    v.x = Math.min(Math.max(v.x, 0), EAST - w / v.s);
    const free = SOUTH - h / v.s; // below 0: the map is lower than its frame, and stands in the middle of it
    v.y = free < 0 ? free / 2 : Math.min(Math.max(v.y, 0), free);
    memory.view = v;
  };
  const world = () => { v = { s: least(), x: 0, y: 0 }; paint(); };
  const fit = () => { // where the highest level is; a wide view when that is spread over the world
    const top = marks.filter(m => m.level === 3);
    if (!top.length) return world();
    const xs = top.map(m => m.x), ys = top.map(m => m.y), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const s = Math.min(w / Math.max(x1 - x0 + 24, 62), h / Math.max(y1 - y0 + 16, 34));
    v = { s, x: (x0 + x1) / 2 - w / s / 2, y: (y0 + y1) / 2 - h / s / 2 };
    paint();
  };
  const zoom = (f, px = w / 2, py = h / 2) => { const x = v.x + px / v.s, y = v.y + py / v.s, s = Math.min(Math.max(v.s * f, least()), 14); v = { s, x: x - px / s, y: y - py / s }; paint(); };

  function paint() {
    hold();
    const d = devicePixelRatio || 1;
    g.setTransform(d, 0, 0, d, 0, 0);
    g.clearRect(0, 0, w, h);
    const size = STEP * v.s * .68;
    for (const level of [0, 1, 2, 3]) {
      g.fillStyle = level ? COLORS[level] : LAND;
      for (const [x, y, c] of dots) {
        if ((by.get(c) ?? 0) !== level) continue;
        const px = (x - v.x) * v.s, py = (y - v.y) * v.s;
        if (px > -size && py > -size && px < w && py < h) g.fillRect(px, py, size, size);
      }
    }
    const taken = [], near = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
    g.font = "600 13px system-ui, Roboto, sans-serif";
    g.textBaseline = "middle";
    const seen = marks.filter(m => m.level > 1).map(m => ({ ...m, px: (m.x - v.x) * v.s, py: (m.y - v.y) * v.s })).filter(m => m.px > 0 && m.py > 0 && m.px < w && m.py < h);
    for (const m of [...seen].reverse()) {
      g.beginPath(); g.arc(m.px, m.py, 6, 0, 7); g.fillStyle = "#0c0d10"; g.fill();
      g.lineWidth = 2.5; g.strokeStyle = COLORS[m.level]; g.stroke();
      taken.push([m.px - 8, m.py - 8, m.px + 8, m.py + 8]);
    }
    for (const m of seen) { // a name goes right, left, above or below its ring, or is left out
      const t = g.measureText(m.name).width, spots = [[m.px + 12, m.py], [m.px - 12 - t, m.py], [m.px - t / 2, m.py - 18], [m.px - t / 2, m.py + 18]];
      const spot = spots.find(([x, y]) => { const b = [x - 3, y - 9, x + t + 3, y + 9]; return b[0] > 0 && b[2] < w && b[1] > 0 && b[3] < h - (b[2] > w - 190 ? 56 : 0) && !taken.some(o => near(b, o)); });
      if (!spot) continue;
      taken.push([spot[0] - 3, spot[1] - 9, spot[0] + t + 3, spot[1] + 9]);
      g.lineWidth = 4; g.lineJoin = "round"; g.strokeStyle = "#0c0d10"; g.strokeText(m.name, ...spot);
      g.fillStyle = "#f4f2ec"; g.fillText(m.name, ...spot);
    }
  }

  const tap = (px, py) => {
    const far = m => Math.hypot((m.x - v.x) * v.s - px, (m.y - v.y) * v.s - py), ring = marks.filter(m => far(m) < 24).sort((a, b) => far(a) - far(b))[0];
    if (ring) return open(ring.code);
    const x = v.x + px / v.s, y = v.y + py / v.s, dot = dots.find(d => d[2] >= 0 && x >= d[0] && x < d[0] + STEP && y >= d[1] && y < d[1] + STEP);
    if (dot) open(COUNTRIES[dot[2]][0]);
  };

  const down = new Map(); // fingers on the map
  let moved = false;
  canvas.onpointerdown = e => { down.set(e.pointerId, [e.offsetX, e.offsetY]); if (down.size === 1) moved = false; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e => {
    const old = down.get(e.pointerId);
    if (!old) return;
    const now = [e.offsetX, e.offsetY], other = [...down].find(([id]) => id !== e.pointerId)?.[1];
    if (!moved && !other && Math.hypot(now[0] - old[0], now[1] - old[1]) < 8) return;
    moved = true;
    if (other) zoom(Math.hypot(now[0] - other[0], now[1] - other[1]) / Math.max(Math.hypot(old[0] - other[0], old[1] - other[1]), 1), (now[0] + other[0]) / 2, (now[1] + other[1]) / 2);
    const part = other ? 2 : 1;
    v = { ...v, x: v.x - (now[0] - old[0]) / part / v.s, y: v.y - (now[1] - old[1]) / part / v.s };
    down.set(e.pointerId, now);
    paint();
  };
  canvas.onpointerup = e => { if (down.size === 1 && !moved) tap(e.offsetX, e.offsetY); down.delete(e.pointerId); };
  canvas.onpointercancel = e => down.delete(e.pointerId);

  const size = () => {
    const box = canvas.getBoundingClientRect();
    if (!box.width || box.width === w && box.height === h) return;
    [w, h] = [box.width, box.height];
    canvas.width = w * (devicePixelRatio || 1); canvas.height = h * (devicePixelRatio || 1);
    v ? paint() : fit();
  };
  new ResizeObserver(size).observe(canvas);
  size();
  return { world, zoom };
}
