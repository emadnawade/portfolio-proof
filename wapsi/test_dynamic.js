// node test/test_dynamic.js      marks A1 to A5 of PASSMARK_dynamic.md: the solver against answers known exactly
const path = require("path");
const Swe = require(path.join(__dirname, "..", "public", "app", "engine", "swe.js"));
let pass = 0, fail = 0;
const ok = (cond, name, extra) => { if (cond) pass++; else { fail++; console.log("FAIL", name, extra === undefined ? "" : extra); } };
const G = Swe.G;

// A1 still water over rough ground with dry islands, walls round it
{
  const w = 60, h = 50, z = new Float64Array(w * h);
  let seed = 5;
  const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  for (let c = 0; c < z.length; c++) z[c] = 4 * rnd() + 3 * Math.sin((c % w) / 5) + 3 * Math.cos(((c / w) | 0) / 4);
  const S = Swe.create(w, h, 30, z, 0.05, { open: false });
  for (let c = 0; c < z.length; c++) Swe.setDepth(S, c, Math.max(0, 5 - z[c]));
  const before = Swe.stored(S);
  for (let i = 0; i < 1000; i++) Swe.step(S, 10);
  let fastest = 0;
  for (let c = 0; c < z.length; c++) if (S.d[c] > Swe.DRY) fastest = Math.max(fastest, Math.hypot(S.qx[c], S.qy[c]) / S.d[c]);
  ok(fastest < 1e-8, "A1 still water stays still", fastest);
  ok(Math.abs(Swe.stored(S) - before) / before < 1e-9, "A1 and keeps its volume");
  console.log(`A1 fastest cell after 1000 steps: ${fastest.toExponential(1)} m/s`);
}

// A2 mass: pour water onto rough sloping ground with open edges
{
  const w = 80, h = 80, z = new Float64Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) z[y * w + x] = 400 - 4 * x + 0.3 * (y - 40) ** 2 + 6 * Math.sin(x / 3) * Math.cos(y / 5);
  const S = Swe.create(w, h, 30, z, 0.05);
  Swe.run(S, 900, { cells: [40 * w + 5, 41 * w + 5], q: (t) => (t < 300 ? 3000 : 0) });
  const error = Math.abs(S.added - Swe.stored(S) - S.left + S.trimmed) / S.added;
  ok(error < 1e-6, "A2 inflow = stored + left", error);
  ok(S.trimmed / S.added < 1e-6, "A2 almost nothing had to be trimmed", S.trimmed / S.added);
  ok(S.left > 0, "A2 water did reach the edge", S.left);
  console.log(`A2 mass error ${error.toExponential(1)}, trimmed ${(S.trimmed / S.added).toExponential(1)}`);
}

// A3 and A5: dam break in a channel, dam in the middle
function damBreak(hr, alongY) {
  const len = 200, width = 4, dx = 5, hl = 10, t = 20;
  const w = alongY ? width : len, h = alongY ? len : width;
  const S = Swe.create(w, h, dx, new Float64Array(w * h), 0, { open: false });
  const at = (i, j) => (alongY ? i * w + j : j * w + i);
  for (let i = 0; i < len; i++) for (let j = 0; j < width; j++) Swe.setDepth(S, at(i, j), i < len / 2 ? hl : hr);
  Swe.run(S, t);
  return { depth: Array.from({ length: len }, (_, i) => S.d[at(i, 1)]), x: (i) => (i + 0.5 - len / 2) * dx, t, hl };
}
// exact solution: Ritter (dry bed) or Stoker (wet bed)
function exact(hl, hr, s) {
  const cl = Math.sqrt(G * hl);
  if (hr === 0) return s <= -cl ? hl : s >= 2 * cl ? 0 : (2 * cl - s) ** 2 / (9 * G);
  const cr = Math.sqrt(G * hr);
  // middle state: rarefaction speed from the left meets the jump condition from the right
  let lo = hr, hi = hl;
  for (let i = 0; i < 200; i++) {
    const m = (lo + hi) / 2, left = 2 * (cl - Math.sqrt(G * m)), right = (m - hr) * Math.sqrt((G * (m + hr)) / (2 * m * hr));
    if (left > right) lo = m; else hi = m;
  }
  const hm = (lo + hi) / 2, cm = Math.sqrt(G * hm), um = 2 * (cl - cm), shock = (hm * um) / (hm - hr);
  if (s <= -cl) return hl;
  if (s <= um - cm) return (2 * cl - s) ** 2 / (9 * G);
  if (s <= shock) return hm;
  return cr * cr / G;
}
for (const [name, hr] of [["dry bed", 0], ["wet bed", 2]]) {
  const r = damBreak(hr, false);
  let err = 0, norm = 0;
  r.depth.forEach((d, i) => { const e = exact(r.hl, hr, r.x(i) / r.t); err += Math.abs(d - e); norm += e; });
  ok(err / norm <= 0.05, `A3 dam break, ${name}`, err / norm);
  console.log(`A3 ${name}: mean depth error ${((100 * err) / norm).toFixed(2)}%`);
  const turned = damBreak(hr, true);
  const gap = Math.max(...r.depth.map((d, i) => Math.abs(d - turned.depth[i])));
  ok(gap < 1e-9, `A5 ${name}: x and y agree`, gap);
}

// A4 uniform flow: a long sloping channel fed at the top, measured in the middle once steady
for (const slope of [0.01, 0.1, 0.3]) {
  const len = 200, width = 3, dx = 32, n = 0.1, unit = 20;       // m²/s per metre of width
  const z = new Float64Array(len * width);
  for (let j = 0; j < width; j++) for (let i = 0; i < len; i++) z[j * len + i] = (len - i) * dx * slope;
  const S = Swe.create(len, width, dx, z, n, { open: false });
  // sink at the bottom end so the flow can settle
  const cells = [0, 1, 2].map((j) => j * len + 1);
  Swe.run(S, 4000, { cells, q: () => unit * width * dx }, () => { for (let j = 0; j < width; j++) { S.d[j * len + len - 2] *= 0.5; S.qx[j * len + len - 2] *= 0.5; } });
  const c = len + 80, depth = S.d[c], speed = S.qx[c] / depth;
  const dn = Math.pow((unit * n) / Math.sqrt(slope), 3 / 5), un = unit / dn;
  ok(Math.abs(depth - dn) / dn <= 0.1 && Math.abs(speed - un) / un <= 0.1, `A4 uniform flow, slope ${slope}`, `${depth.toFixed(2)} vs ${dn.toFixed(2)} m, ${speed.toFixed(2)} vs ${un.toFixed(2)} m/s`);
  console.log(`A4 slope ${slope}: depth ${depth.toFixed(2)} (exact ${dn.toFixed(2)}) m, speed ${speed.toFixed(2)} (exact ${un.toFixed(2)}) m/s`);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
