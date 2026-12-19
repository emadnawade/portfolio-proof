// Held-out test against the South Lhonak flood of 3 October 2023. The pass mark is in PASSMARK.md and was written first.
// usage: node test/heldout_lhonak.js        (downloads terrain once into test/cache)
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const E = path.join(__dirname, "..", "public", "app", "engine");
const C = require(E + "/config.js"), Plan = require(E + "/plan.js"), Check = require(E + "/check.js");
const { elevation } = require("../tools/fetch_area.js"), { resample } = require("../tools/add_copernicus.js");

const LAKE = { lat: 27 + 54 / 60 + 20 / 3600, lon: 88 + 10 / 60 + 20 / 3600 };
const CHUNGTHANG = { lat: 27 + 36 / 60 + 16 / 3600, lon: 88 + 38 / 60 + 44 / 3600 };
const Q = { kind: 18000, harsh: 48500 };                 // fixed in PASSMARK.md
const OBS = { camp: 18, camp10: 18, chungthang: 143 };   // minutes after 22:12
const CACHE = path.join(__dirname, "cache", "lhonak.json");

async function area() {
  if (fs.existsSync(CACHE)) return JSON.parse(fs.readFileSync(CACHE, "utf8"));
  const D = await elevation({ x0: 3050, y0: 1716, nx: 8, ny: 6 });
  const zc = await resample(D);
  D.zc = Buffer.from(zc.buffer).toString("base64");
  D.mask = Buffer.alloc(D.w * D.h).toString("base64");
  fs.mkdirSync(path.dirname(CACHE), { recursive: true });
  fs.writeFileSync(CACHE, JSON.stringify(D));
  return D;
}

(async () => {
  const frozen = fs.readFileSync(path.join(__dirname, "PASSMARK.md"), "utf8");
  const hashes = ["config.js", "plan.js", "check.js"].map((f) => {
    const h = crypto.createHash("sha256").update(fs.readFileSync(path.join(E, f))).digest("hex");
    return `${f}: ${frozen.includes(h) ? "as frozen" : "CHANGED since the pass mark was written"}`;
  });
  console.log(hashes.join(" | "));
  const A = await area();
  console.log(`terrain ${A.w}x${A.h} cells of ${A.cell.toFixed(1)} m`);
  const scenarios = ["kind", "harsh"].flatMap((id) => [0.1, 0.26].map((n) => ({ id, Q: Q[id], roughness: n, celerity: C.cases[id].celerity })));
  const lines = [], results = [];
  for (const dem of ["srtm", "cop"]) {
    const g = Plan.drainage(A, C, dem), source = Plan.cellOf(A, LAKE.lat, LAKE.lon), p = Plan.mainPath(g, C, source), jn = Plan.joins(g, p);
    const town = Plan.cellOf(A, CHUNGTHANG.lat, CHUNGTHANG.lon);
    const gap = (a, b) => Math.hypot((a % A.w) - (b % A.w), ((a / A.w) | 0) - ((b / A.w) | 0)) * A.cell;
    let kt = 0;
    p.cells.forEach((c, i) => { if (gap(c, town) < gap(p.cells[kt], town)) kt = i; });
    const at = (m) => p.dist.findIndex((d) => d >= m);
    const points = { camp: at(7120), camp10: at(10000), chungthang: kt };
    lines.push(`${dem}: drainage line ${(p.dist[p.dist.length - 1] / 1000).toFixed(1)} km; passes ${gap(p.cells[kt], town).toFixed(0)} m from Chungthang at ${(p.dist[kt] / 1000).toFixed(1)} km along it`);
    const times = {}, reached = [];
    lines.push(`${dem}: checker accepts the drainage model: ${Check.drainage(Check.world(A, C, dem), g) === null}`);
    for (const sc of scenarios) {
      const fl = Plan.flood(g, C, p, jn, sc);
      let near = false;
      const r = Math.ceil(200 / A.cell), tx = town % A.w, ty = (town / A.w) | 0;
      for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) if (Math.hypot(dx, dy) * A.cell <= 200 && fl.arr[(ty + dy) * A.w + tx + dx] < Infinity) near = true;
      reached.push(near);
      for (const [name, k] of Object.entries(points)) (times[name] = times[name] || []).push(k < 0 ? Infinity : fl.at[k] / 60);
    }
    for (const name of Object.keys(points)) {
      const early = Math.min(...times[name]), late = Math.max(...times[name]), obs = OBS[name];
      const r = { dem, name, early, late, obs, reached: name === "chungthang" ? reached.every(Boolean) : true, neverLate: early <= obs, notUselesslyEarly: early >= obs / 3, bracketed: early <= obs && obs <= late };
      results.push(r);
      lines.push(`${dem} ${name.padEnd(10)} modelled ${early.toFixed(0)} to ${late.toFixed(0)} min, observed ${obs} | reached ${r.reached} | never late ${r.neverLate} | not uselessly early ${r.notUselesslyEarly} | bracketed ${r.bracketed}`);
    }
    if (reached.some((v) => !v)) lines.push(`${dem}: flood within 200 m of Chungthang in ${reached.filter(Boolean).length} of ${reached.length} runs`);
  }
  const pass = results.filter((r) => r.name !== "camp10").every((r) => r.reached && r.neverLate && r.notUselesslyEarly);
  lines.push(`OVERALL (criteria 1 to 3, camp at 7.12 km and Chungthang, both terrain models): ${pass ? "PASS" : "FAIL"}`);
  console.log(lines.join("\n"));
  fs.writeFileSync(path.join(__dirname, "RESULT_second_look.md"), `# Held-out test result, run ${new Date().toISOString().slice(0, 16)} UTC\n\nPass mark: PASSMARK_second_look.md (roughness 0.1 and 0.26). Engine files: ${hashes.join("; ")}.\n\n\`\`\`\n${lines.join("\n")}\n\`\`\`\n`);
})();
