// Makes web/world.js, the dotted map and the list of countries: node app/tools/world.mjs FOLDER_OF_PACKAGES
// FOLDER holds the unpacked npm packages world-atlas@2 (Natural Earth, public domain), topojson-client@3 and iso-3166-1@2. Run it again only to change the grid or a name.
// The map has dots and no border lines. Dots in Kashmir belong to nobody, whoever holds which part (as KASHMIR in intel/blocked.py).
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";

const from = resolve(process.argv[2]), need = createRequire(import.meta.url);
const { feature } = need(join(from, "topojson-client/dist/topojson-client.js")), iso = need(join(from, "iso-3166-1/dist/index.js")).default ?? need(join(from, "iso-3166-1/dist/index.js"));
const atlas = JSON.parse(readFileSync(join(from, "world-atlas/countries-50m.json"), "utf8")), shapes = feature(atlas, atlas.objects.countries).features;

const STEP = 1.5, NORTH = 78, SOUTH = -57;
const NAMES = { USA: "United States", COD: "DR Congo", COG: "Congo", CAF: "Central African Republic", DOM: "Dominican Republic", BIH: "Bosnia and Herzegovina", SSD: "South Sudan", GNQ: "Equatorial Guinea", SWZ: "Eswatini", CZE: "Czechia", MMR: "Myanmar", CIV: "Ivory Coast",
  TUR: "Turkey", MKD: "North Macedonia", SLB: "Solomon Islands", PSE: "Gaza and West Bank", MAC: "Macau", ESH: "Western Sahara", ATG: "Antigua and Barbuda", KNA: "Saint Kitts and Nevis", VCT: "Saint Vincent and the Grenadines", STP: "Sao Tome and Principe", MHL: "Marshall Islands", CPV: "Cape Verde" };
const LESS = new Set(["ATA", "ATF", "HMD", "IOT", "SGS", "ALA", "SPM", "WLF", "BLM", "MAF", "SXM", "PCN", "NFK", "NIU", "COK", "MSR", "AIA", "VGB", "TCA", "SHN", "FLK", "GGY", "JEY", "IMN", "FRO", "ASM", "GUM", "MNP", "VIR", "PRI", "PYF", "NCL", "GRL", "BMU", "CYM", "ABW", "CUW", "HKG"]); // drawn, but not in the list
const PLACE = { USA: [-98, 39], FRA: [2.5, 46.6], NOR: [9, 61], PSE: [34.4, 31.5], NLD: [5.3, 52.2], RUS: [60, 58], CAN: [-100, 56], CHL: [-71, -33], MYS: [102, 4], NZL: [173, -41], PRT: [-8, 39.6], ESP: [-3.7, 40.3], ECU: [-78.5, -1.5] };

const within = (ring, x, y) => { let on = false; for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [a, b] = ring[i], [c, d] = ring[j]; if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) on = !on; } return on; };
const size = ring => Math.abs(ring.reduce((s, [x, y], i) => { const [u, v] = ring[(i + 1) % ring.length]; return s + x * v - u * y; }, 0)) / 2;
const middle = ring => { let a = 0, x = 0, y = 0; ring.forEach(([p, q], i) => { const [u, v] = ring[(i + 1) % ring.length], c = p * v - u * q; a += c; x += (p + u) * c; y += (q + v) * c; }); return [x / 3 / a, y / 3 / a]; };

const list = [], polygons = [];
for (const s of shapes) {
  const code = s.properties.name === "Kosovo" ? "XKX" : s.properties.name === "N. Cyprus" ? "CYP" : s.properties.name === "Somaliland" ? "SOM" : s.id ? iso.whereNumeric(String(s.id).padStart(3, "0"))?.alpha3 : null;
  if (!code || code === "ATA") continue;
  const parts = s.geometry.type === "Polygon" ? [s.geometry.coordinates] : s.geometry.coordinates;
  for (const p of parts) { const xs = p[0].map(c => c[0]), ys = p[0].map(c => c[1]); polygons.push({ code, p, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] }); }
  if (LESS.has(code) || list.some(c => c[0] === code) || ["N. Cyprus", "Somaliland"].includes(s.properties.name)) continue;
  const big = parts.map(p => p[0]).sort((a, b) => size(b) - size(a))[0];
  list.push([code, NAMES[code] ?? s.properties.name, ...(PLACE[code] ?? middle(big)).map(v => Math.round(v * 10) / 10)]);
}
list.sort((a, b) => a[1] < b[1] ? -1 : 1);

const at = new Map(list.map((c, i) => [c[0], i])), rows = [];
for (let y = NORTH; y > SOUTH; y -= STEP) {
  const row = [];
  for (let x = -180; x < 180; x += STEP) {
    const cx = x + STEP / 2, cy = y - STEP / 2, hit = polygons.find(({ p, box }) => cx >= box[0] && cx <= box[2] && cy >= box[1] && cy <= box[3] && within(p[0], cx, cy) && !p.slice(1).some(h => within(h, cx, cy)));
    const nobody = cy >= 32.2 && cy <= 37.1 && cx >= 72.5 && cx <= 80.5;
    row.push(hit ? nobody ? -1 : at.get(hit.code) ?? -1 : -2); // -2 sea, -1 land without a country
  }
  const runs = []; // run lengths: [what, how many, what, how many, ...]
  for (const v of row) runs.length && runs.at(-2) === v ? runs[runs.length - 1]++ : runs.push(v, 1);
  rows.push(runs);
}
writeFileSync(new URL("../web/world.js", import.meta.url), `// Made by app/tools/world.mjs from Natural Earth (public domain). Do not edit.\nexport const STEP = ${STEP}, NORTH = ${NORTH};\n// code, name, longitude, latitude\nexport const COUNTRIES = ${JSON.stringify(list)};\n// one list for each row of dots, from north to south: what (-2 sea, -1 land, else a country), how many\nexport const ROWS = ${JSON.stringify(rows)};\n`);
console.log(list.length, "countries,", rows.length, "rows,", rows.flat().length, "numbers,", rows.reduce((s, r) => s + r.reduce((t, v, i) => i % 2 || v === -2 ? t : t + r[i + 1], 0), 0), "dots");
console.log(list.filter(c => /[.()]/.test(c[1])).map(c => c.slice(0, 2).join(" ")).join(", "));
