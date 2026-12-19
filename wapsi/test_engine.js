// node test/test_engine.js
const fs = require("fs"), path = require("path");
const E = path.join(__dirname, "..", "public", "app", "engine");
const C = require(E + "/config.js"), Plan = require(E + "/plan.js"), Check = require(E + "/check.js"), Ens = require(E + "/ensemble.js"), Compute = require(E + "/compute.js");

let pass = 0, fail = 0;
const ok = (cond, name, extra) => { if (cond) pass++; else { fail++; console.log("FAIL", name, extra === undefined ? "" : extra); } };
const failed = (r) => r.checks.filter((c) => !c.ok).map((c) => `${c.id}: ${c.why}`).join(" | ");

// --- independence ---
const src = fs.readFileSync(E + "/check.js", "utf8").replace(/\/\/.*$/gm, "");
ok(!/\bPlan\b|plan\.js|ensemble|require\(/.test(src), "check.js does not use the engine");

// --- a V-shaped valley whose answer can be worked out separately ---
const W = 220, H = 61, CELL = 30, MID = 30, SIDE = Math.tan((15 * Math.PI) / 180), LONG = 0.02;
const zs = new Int16Array(W * H);
for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) zs[y * W + x] = Math.round(2000 - x * CELL * LONG + Math.abs(y - MID) * CELL * SIDE);
const b64 = (a) => Buffer.from(a.buffer).toString("base64");
const synth = { w: W, h: H, cell: CELL, z: b64(zs), mask: b64(new Uint8Array(W * H)), bounds: { w: 0, e: 1, n: 1, s: 0 }, osm: { places: [] }, buildingCells: [] };
const merc = (v) => Math.log(Math.tan(Math.PI / 4 + (v * Math.PI) / 360));
const latLonOf = (a, x, y) => ({ lon: a.bounds.w + ((x + 0.5) / a.w) * (a.bounds.e - a.bounds.w), lat: (Math.atan(Math.sinh(merc(a.bounds.n) - ((y + 0.5) / a.h) * (merc(a.bounds.n) - merc(a.bounds.s)))) * 180) / Math.PI });
const synthInput = { source: latLonOf(synth, 20, MID), qLow: 2000, qHigh: 2000, roughness: [0.07], reactS: { kind: 300, harsh: 300, ready: 300 } };
const sd = Ens.onDem(synth, C, "srtm", synthInput), g = sd.g, p = sd.path, run = sd.runs[0], sc = run.sc, source = MID * W + 20;
{
  ok(sd.source === source && sc.id === "kind" && sc.Q === 2000, "synthetic setup is what the test assumes", `${sd.source} ${sc.id}`);
  const x = 110, rt = run.flood.rt, k = p.cells.findIndex((c) => c % W === x);
  ok(p.cells.every((c) => ((c / W) | 0) === MID), "the flood path stays on the valley floor");
  const R = rt.reaches[rt.reachOf[k]];
  const heights = [];
  for (let y = 0; y < H; y++) heights.push(zs[y * W + x] - zs[MID * W + x]);
  const q = (d) => { const wet = heights.filter((v) => v <= d); const A = wet.reduce((s, v) => s + (d - v) * CELL, 0), B = wet.length * CELL; return (1 / sc.roughness) * A * (A / B) ** (2 / 3) * Math.sqrt(LONG); };
  let d = 0.25; while (q(d) < sc.Q) d += 0.25;
  ok(Math.abs(R.depth - d) <= 1.25, "flow depth matches an independent cross-section calculation", `${R.depth} vs ${d}`);
  const offs = Math.max(1, Math.floor(R.depth / (CELL * SIDE) / 2));
  const c = (MID + offs) * W + x;
  let y = MID + offs, t = 0;
  while (zs[y * W + x] - zs[MID * W + x] <= R.depth + C.freeboardM) { t += Plan.stepTime(g, C, y * W + x, (y + 1) * W + x, sc); y++; }
  const straight = run.flood.arr[c] - C.marginS - t;
  ok(run.flood.arr[c] < Infinity, "the test cell is flooded");
  ok(run.L[c] >= straight - 1e-6, "deadline is at least the straight walk uphill", `${run.L[c]} < ${straight}`);
  ok(run.L[c] <= straight + 60, "deadline is close to the straight walk uphill", `${run.L[c]} vs ${straight}`);
  ok(run.L[c] < run.flood.arr[c], "the deadline is before the water arrives");
  ok(run.L[p.cells[2]] < 0, "next to the source there is no time left", run.L[p.cells[2]]);
}
{ const r = Check.check(synth, C, "srtm", sd.cert, synthInput); ok(r.certified, "synthetic valley certifies", failed(r)); }
{
  const jn = sd.jn, slow = Plan.run(g, C, p, jn, { ...sc, walker: 0.6 }), big = Plan.run(g, C, p, jn, { ...sc, Q: 6000 });
  let a = true, bb = true;
  for (let c = 0; c < g.n; c++) if (run.flood.arr[c] < Infinity) { if (!(slow.L[c] <= run.L[c] + 1e-6)) a = false; if (!(big.L[c] <= run.L[c] + 1e-6)) bb = false; }
  ok(a, "slower walkers never get a later deadline");
  ok(bb, "a bigger flood never gives a later deadline");
}

// --- real areas ---
const SOURCES = require(E + "/scenarios.js");
const reduced = (id) => { const s = SOURCES[id]; return { source: s.source, roughness: s.roughness, qLow: s.qLow, qHigh: s.qHigh, reactS: { kind: 300, harsh: 900, ready: 300 } }; };
let lahaul = null;
for (const id of ["lahaul", "kedarnath"]) {
  const area = require(path.join(__dirname, "..", "public", "app", "data", id + ".js")), input = reduced(id);
  let t = Date.now();
  const a = Compute.analyse(area, input);
  const planMs = Date.now() - t;
  t = Date.now();
  const sets = Compute.verify(area, a);
  ok(sets.length === 3 && sets.every((s) => s.certified), `${id} certifies, both terrain models and the numbers on screen`, sets.map(failed).filter(Boolean).join(" || "));
  console.log(`${id}: engine ${planMs} ms, checker ${Date.now() - t} ms`);
  for (const x of a.villages) console.log(`   ${x.name}: ${x.buildings} buildings (${x.unrouted} not routed), water from ${(x.arrive / 60).toFixed(0)} min; large slow ${fmt(x.worst)}, large ready ${fmt(x.ready)}, smaller ${fmt(x.small)}`);
  let ordered = true;
  for (let c = 0; c < area.w * area.h; c++) if (a.res.flooded[c] && !(a.res.lo[c] <= a.res.hi[c] && a.res.lo[c] <= a.res.worst[c] && a.res.lo[c] <= a.res.small[c])) ordered = false;
  ok(ordered, id + " range is ordered");
  // no way out crosses the corner of a river past a lost bridge
  let bad = 0;
  for (const d of a.dems) for (const r of d.runs) {
    const lost = Uint8Array.from({ length: d.g.n }, (_, c) => (d.g.mask[c] & Plan.BRIDGE && d.g.noCross[c] && r.flood.arr[c] < Infinity ? 1 : 0));
    for (let c = 0; c < d.g.n; c++) if (r.flood.arr[c] < Infinity && Number.isFinite(r.L[c]) && !Plan.moveOk(d.g, c, r.ptr[c], lost)) bad++;
  }
  ok(bad === 0, id + " no way out squeezes past a lost bridge", bad);
  console.log(`${id}: places losing road connection:`, a.cut.filter((x) => !x.has).map((x) => `${x.name} (${isFinite(x.walk) ? (x.walk / 60).toFixed(0) + " min walk" : "no walking route"})`).join(", ") || "none");
  if (id === "lahaul") lahaul = { area, input, a };
}
function fmt(v) { return v === null ? "n/a" : v === Infinity ? "not reached" : v === -Infinity ? "no way" : (v / 60).toFixed(0) + " min"; }

// --- planted faults and attacks must be refused ---
{
  const { area, input, a } = lahaul, d = a.dems[0];
  const copyRun = (r) => ({ ...r, flood: { ...r.flood, arr: Float64Array.from(r.flood.arr) }, L: Float64Array.from(r.L), ptr: Int32Array.from(r.ptr) });
  const base = () => ({ g: { f: d.g.f, dir: d.g.dir, acc: d.g.acc }, path: d.path, runs: d.runs.map(copyRun), roads: { ...d.cert.roads } });
  const clean = Check.check(area, C, "srtm", base(), input);
  ok(clean.certified, "clean certificate passes before faults", failed(clean));
  const flooded = [];
  for (let c = 0; c < d.g.n; c++) if (d.runs[0].flood.arr[c] < Infinity && Number.isFinite(d.runs[0].L[c])) flooded.push(c);
  ok(flooded.length > 50, "enough flooded cells with a deadline for fault tests", flooded.length);
  const refuse = (name, cert, expect, inp) => { const r = Check.check(area, C, "srtm", cert, inp || input); ok(!r.certified && r.checks.some((c) => !c.ok && c.id === expect), "refused: " + name, r.certified ? "was certified" : failed(r)); };
  let f = base(); for (const c of flooded) f.runs[0].L[c] += 120; refuse("deadlines 2 minutes too generous", f, "deadline");
  f = base(); f.runs[0].L[flooded[flooded.length >> 1]] -= 90; refuse("one deadline too tight", f, "deadline");
  f = base(); f.runs[0].ptr[flooded[10]] = d.path.cells[d.path.cells.length - 1]; refuse("a way out that jumps", f, "deadline");
  f = base(); for (const c of flooded) f.runs[0].flood.arr[c] *= 1.2; refuse("water claimed to arrive later", f, "flood");
  f = base(); f.runs[0].flood.arr[flooded[3]] = Infinity; refuse("a flooded cell claimed dry", f, "flood");
  f = base(); { const arr = f.runs[0].flood.arr; for (let c = 0; c < arr.length; c++) if (arr[c] === Infinity) arr[c] = 999999; } refuse("dry cells claimed to flood much later", f, "flood");
  f = base(); f.g.f = Float64Array.from(f.g.f); f.g.f[(d.g.h >> 1) * d.g.w + (d.g.w >> 1)] += 3; refuse("filled surface altered", f, "drainage");
  f = base(); f.g.acc = Float64Array.from(f.g.acc); f.g.acc[d.path.cells[5]] += 100; refuse("upstream areas altered", f, "drainage");
  f = base(); f.runs[0] = copyRun(Plan.run(d.g, { ...C, offPath: 1 }, d.path, d.jn, d.runs[0].sc)); refuse("engine forgets that rough ground slows people", f, "deadline");
  f = base(); f.runs[0] = copyRun(Plan.run({ ...d.g, noCross: new Uint8Array(d.g.n) }, C, d.path, d.jn, d.runs[0].sc)); refuse("engine lets people walk across rivers", f, "deadline");
  f = base(); f.runs = []; refuse("no runs at all", f, "scenarios");
  f = base(); delete f.roads; refuse("road cut-off left out", f, "roads");
  const harsh = d.runs.findIndex((r) => r.sc.id === "harsh");
  f = base(); f.runs[harsh] = copyRun(Plan.run(d.g, C, d.path, d.jn, { ...d.runs[harsh].sc, Q: 50, walker: 5 })); refuse("a harsher run quietly made easy", f, "scenarios");
  f = base(); f.roads = { ...f.roads, sc: { ...f.roads.sc, Q: 1 } }; refuse("road cut-off for a tiny flood", f, "roads");
  const moved = { ...input, source: latLonOf(area, d.path.cells[200] % area.w, (d.path.cells[200] / area.w) | 0) };
  refuse("result computed from another source than asked", base(), "path", moved);
  f = base(); { const reach = Uint8Array.from(d.roads.after.reach); const i = reach.findIndex((v, c) => v && c % d.g.w > 2 && c % d.g.w < d.g.w - 3 && c > 3 * d.g.w && c < d.g.n - 3 * d.g.w); reach[i] = 0; f.roads = { ...f.roads, after: { reach, parent: d.roads.after.parent } }; } refuse("a road cell hidden from the cut-off result", f, "roads");
  f = base(); { const T = Float64Array.from(d.cert.roads.foot.T); for (let c = 0; c < T.length; c++) if (T[c] > 0 && T[c] < Infinity) T[c] *= 0.7; f.roads = { ...f.roads, foot: { T, ptr: d.cert.roads.foot.ptr } }; } refuse("walks to the road claimed shorter", f, "foot");

  // the numbers on screen
  const certs = a.dems.map((x) => ({ dem: x.dem, cert: x.cert }));
  const summary = (change) => { const shown = { res: { ...a.res }, villages: a.villages.map((v) => ({ ...v })), cut: a.cut.map((c) => ({ ...c })) }; change(shown); return Check.checkSummary(area, C, certs, input, shown); };
  ok(summary(() => {}).certified, "clean summary passes", failed(summary(() => {})));
  const refuseSummary = (name, change, expect) => { const r = summary(change); ok(!r.certified && r.checks.some((c) => !c.ok && c.id === expect), "refused: " + name, failed(r)); };
  refuseSummary("combined map made kinder", (s) => { const lo = Float64Array.from(s.res.lo); const c = lo.findIndex((v) => Number.isFinite(v)); lo[c] += 60; s.res.lo = lo; }, "combine");
  refuseSummary("a village time made kinder", (s) => { const v = s.villages.find((x) => Number.isFinite(x.worst)); v.worst += 60; }, "villages");
  refuseSummary("a village left out", (s) => s.villages.pop(), "villages");
  refuseSummary("a lost road shown as open", (s) => { s.cut[0].has = !s.cut[0].has; }, "cuttable");
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
