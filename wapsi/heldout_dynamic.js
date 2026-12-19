// Mark B of PASSMARK_dynamic.md: the dynamic model on the South Lhonak flood, with the inputs of the first (failed) test.
// usage: node test/heldout_dynamic.js            runs the 8 cases in parallel and writes RESULT_dynamic_lhonak.md
//        node test/heldout_dynamic.js volume     the same with the lake's volume (PASSMARK_dynamic_volume.md)
const fs = require("fs"), path = require("path"), os = require("os"), { fork } = require("child_process");
const E = path.join(__dirname, "..", "public", "app", "engine");
const C = require(E + "/config.js"), Plan = require(E + "/plan.js"), Swe = require(E + "/swe.js");

const LAKE = { lat: 27 + 54 / 60 + 20 / 3600, lon: 88 + 10 / 60 + 20 / 3600 };
const CHUNGTHANG = { lat: 27 + 36 / 60 + 16 / 3600, lon: 88 + 38 / 60 + 44 / 3600 };
const OBS = { camp: 18, camp10: 18, chungthang: 143 };
const CASES = [];
for (const dem of ["srtm", "cop"]) for (const Q of [18000, 48500]) for (const n of [0.05, 0.1]) CASES.push({ dem, Q, n });

const VOLUME = 50e6;                                                   // m3, Sattar et al. 2025

function one({ dem, Q, n, limited }) {
  const A = JSON.parse(fs.readFileSync(path.join(__dirname, "cache", "lhonak.json"), "utf8"));
  const g = Plan.drainage(A, C, dem), p = Plan.mainPath(g, C, Plan.cellOf(A, LAKE.lat, LAKE.lon));
  const town = Plan.cellOf(A, CHUNGTHANG.lat, CHUNGTHANG.lon);
  const gap = (a, b) => Math.hypot((a % A.w) - (b % A.w), ((a / A.w) | 0) - ((b / A.w) | 0)) * A.cell;
  let kt = 0;
  p.cells.forEach((c, i) => { if (gap(c, town) < gap(p.cells[kt], town)) kt = i; });
  const at = (m) => p.cells[p.dist.findIndex((d) => d >= m)];
  const points = { camp: at(7120), camp10: at(10000), chungthang: p.cells[kt] };
  const near = (cell, m) => {
    const out = [], r = Math.ceil(m / A.cell), x0 = cell % A.w, y0 = (cell / A.w) | 0;
    for (let y = y0 - r; y <= y0 + r; y++) for (let x = x0 - r; x <= x0 + r; x++) if (x >= 0 && y >= 0 && x < A.w && y < A.h && Math.hypot(x - x0, y - y0) * A.cell <= m) out.push(y * A.w + x);
    return out;
  };
  const watch = Object.fromEntries(Object.entries(points).map(([k, c]) => [k, near(c, 100)])), townCells = near(town, 200);
  const S = Swe.create(A.w, A.h, A.cell, g.f, n);
  const found = {};
  let next = 60, steps = 0, end = 0;
  const started = Date.now();
  Swe.run(S, 6 * 3600, { cells: p.cells.slice(0, 6), q: (t) => (limited && t >= VOLUME / Q ? 0 : Q) }, () => {
    steps++;
    if (S.t < next) return true;
    next += 60;
    for (const [k, cells] of Object.entries(watch)) if (!(k in found)) { const t = Math.min(...cells.map((c) => S.arrive[c])); if (t < Infinity) found[k] = t / 60; }
    if (Object.keys(found).length === 3 && !end) end = S.t + 600;
    return !(end && S.t >= end) && Date.now() - started < 40 * 60000;
  });
  return { dem, Q, n, found, reached: townCells.some((c) => S.arrive[c] < Infinity), simulated: S.t / 60, steps, seconds: (Date.now() - started) / 1000,
    massError: Math.abs(S.added - Swe.stored(S) - S.left + S.trimmed) / S.added, trimmed: S.trimmed / S.added };
}

if (process.send) {
  process.on("message", (c) => { process.send(one(c)); process.exit(0); });
} else if (require.main === module) {
  const queue = CASES.slice(), done = [], workers = Math.max(1, Math.min(8, os.cpus().length - 2));
  const start = () => {
    const c = queue.shift();
    if (!c) return;
    const child = fork(__filename);
    child.on("message", (r) => {
      done.push(r);
      console.log(JSON.stringify(r));
      if (done.length === CASES.length) report(done); else start();
    });
    child.on("exit", (code) => { if (code) { console.log("case failed", JSON.stringify(c)); process.exit(1); } });
    child.send({ ...c, limited: process.argv[2] === "volume" });
  };
  console.log(`${CASES.length} cases, ${workers} at a time`);
  for (let i = 0; i < workers; i++) start();
}

function report(done) {
  const lines = [], results = [];
  for (const dem of ["srtm", "cop"]) {
    const runs = done.filter((r) => r.dem === dem);
    for (const name of Object.keys(OBS)) {
      const times = runs.map((r) => (name in r.found ? r.found[name] : Infinity)), early = Math.min(...times), late = Math.max(...times), obs = OBS[name];
      const r = { dem, name, reached: name === "chungthang" ? runs.every((x) => x.reached) : times.every((t) => t < Infinity), neverLate: early <= obs, notEarly: early >= obs / 3, bracketed: early <= obs && obs <= late };
      results.push(r);
      lines.push(`${dem} ${name.padEnd(10)} modelled ${early.toFixed(0)} to ${late.toFixed(0)} min, observed ${obs} | reached ${r.reached} | never late ${r.neverLate} | not uselessly early ${r.notEarly} | bracketed ${r.bracketed}`);
    }
  }
  const pass = results.filter((r) => r.name !== "camp10").every((r) => r.reached && r.neverLate && r.notEarly);
  lines.push(`OVERALL (camp at 7.12 km and Chungthang, both terrain models): ${pass ? "PASS" : "FAIL"}`);
  lines.push("", ...done.map((r) => `${r.dem} Q=${r.Q} n=${r.n}: ${Object.entries(r.found).map(([k, v]) => `${k} ${v.toFixed(0)}`).join(", ")} | simulated ${r.simulated.toFixed(0)} min in ${r.seconds.toFixed(0)} s | mass error ${r.massError.toExponential(1)}, trimmed ${r.trimmed.toExponential(1)}`));
  console.log(lines.join("\n"));
  fs.writeFileSync(path.join(__dirname, process.argv[2] === "volume" ? "RESULT_dynamic_lhonak_volume.md" : "RESULT_dynamic_lhonak.md"), `# South Lhonak with the dynamic model, run ${new Date().toISOString().slice(0, 16)} UTC\n\nPass mark: ${process.argv[2] === "volume" ? "PASSMARK_dynamic_volume.md (lake volume 50 million m3)" : "PASSMARK_dynamic.md, part B (peak flow never stops)"}. Run once.\n\n\`\`\`\n${lines.join("\n")}\n\`\`\`\n`);
}
module.exports = { one };
