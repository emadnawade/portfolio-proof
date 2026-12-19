// PASSMARK_lugge.md. The same code runs the development flood (South Lhonak) and the unseen one (Lugge Tsho 1994).
// usage: node test/heldout_lugge.js terrain     downloads the Bhutan terrain once into test/cache
//        node test/heldout_lugge.js lhonak      development flood, dynamic model (proves nothing)
//        node test/heldout_lugge.js lugge       THE TEST: old engine and dynamic model, run once
const fs = require("fs"), path = require("path"), os = require("os"), crypto = require("crypto"), { fork } = require("child_process");
const E = path.join(__dirname, "..", "public", "app", "engine");
const C = require(E + "/config.js"), Plan = require(E + "/plan.js"), Swe = require(E + "/swe.js"), River = require(E + "/river.js");

const dms = (d, m, s) => d + m / 60 + s / 3600;
const EVENTS = {
  lhonak: {
    cache: "lhonak.json", source: { lat: dms(27, 54, 20), lon: dms(88, 10, 20) },
    floods: [{ size: "smaller", Q: 18000, volume: 50e6 }, { size: "larger", Q: 48500, volume: 50e6 }],
    points: [{ name: "camp 7.12 km", obs: 18, along: 7120 }, { name: "Chungthang", obs: 143, at: { lat: dms(27, 36, 16), lon: dms(88, 38, 44) } }]
  },
  lugge: {
    cache: "lugge.json", source: { lat: 28.0937, lon: 90.2963 },
    floods: [{ size: "smaller", Q: 3400, volume: 17.2e6 }, { size: "larger", Q: 6000, volume: 25e6 }],
    points: [{ name: "20 km above Punakha", obs: 240, at: { lat: 27.5823, lon: 89.8632 }, upstream: 20000 }, { name: "Punakha Dzong", obs: 315, at: { lat: 27.5823, lon: 89.8632 } }]
  }
};
const CACHE = (e) => path.join(__dirname, "cache", EVENTS[e].cache);

async function terrain() {
  if (fs.existsSync(CACHE("lugge"))) return console.log("terrain already saved");
  const { elevation } = require("../tools/fetch_area.js"), { resample } = require("../tools/add_copernicus.js");
  const D = await elevation({ x0: 3069, y0: 1714, nx: 8, ny: 9 });
  D.zc = Buffer.from((await resample(D)).buffer).toString("base64");
  D.mask = Buffer.alloc(D.w * D.h).toString("base64");
  fs.writeFileSync(CACHE("lugge"), JSON.stringify(D));
  console.log(`terrain ${D.w}x${D.h} cells of ${D.cell.toFixed(1)} m`);
}

// the drainage line, the cells that stand for each checkpoint, and how far the line passes from it
function setup(event, dem) {
  const ev = EVENTS[event], A = JSON.parse(fs.readFileSync(CACHE(event), "utf8"));
  const g = Plan.drainage(A, C, dem), p = Plan.mainPath(g, C, Plan.cellOf(A, ev.source.lat, ev.source.lon));
  const gap = (a, b) => Math.hypot((a % A.w) - (b % A.w), ((a / A.w) | 0) - ((b / A.w) | 0)) * A.cell;
  const around = (cell, m) => {
    const out = [], r = Math.ceil(m / A.cell), x0 = cell % A.w, y0 = (cell / A.w) | 0;
    for (let y = y0 - r; y <= y0 + r; y++) for (let x = x0 - r; x <= x0 + r; x++) if (x >= 0 && y >= 0 && x < A.w && y < A.h && Math.hypot(x - x0, y - y0) * A.cell <= m) out.push(y * A.w + x);
    return out;
  };
  const points = ev.points.map((pt) => {
    let k, spot, off = 0;
    if (pt.along) { k = p.dist.findIndex((d) => d >= pt.along); spot = p.cells[k]; }
    else {
      const town = Plan.cellOf(A, pt.at.lat, pt.at.lon);
      let kt = 0;
      p.cells.forEach((c, i) => { if (gap(c, town) < gap(p.cells[kt], town)) kt = i; });
      off = gap(p.cells[kt], town);
      if (pt.upstream) { k = p.dist.findIndex((d) => d >= p.dist[kt] - pt.upstream); spot = p.cells[k]; }
      else { k = kt; spot = town; }
    }
    return { name: pt.name, obs: pt.obs, k, km: p.dist[k] / 1000, off, mark: around(p.cells[k], 100), reach: around(spot, 200) };
  });
  return { A, g, p, points };
}

function one({ event, dem, size, n }) {
  const ev = EVENTS[event], { g, p, points } = setup(event, dem), sc = ev.floods.find((f) => f.size === size);
  const started = Date.now(), longest = Math.max(...points.map((q) => q.obs));
  const first = (rose, cells) => Math.min(...cells.map((c) => rose[c]));
  let end = 0;
  const { S, rose } = River.flood(Swe, g, p, n, sc, 4 * longest * 60, (S, rose, t) => {
    if (!end && points.every((q) => first(rose, q.mark) < Infinity && first(rose, q.reach) < Infinity)) end = t + 600;
    return !(end && t >= end) && Date.now() - started < 90 * 60000;
  });
  return {
    event, dem, size, n, seconds: (Date.now() - started) / 1000, simulated: (S.t - River.SPIN) / 60,
    massError: Math.abs(S.added - Swe.stored(S) - S.left + S.trimmed) / S.added,
    points: points.map((q) => ({ name: q.name, at: first(rose, q.mark) / 60, reached: first(rose, q.reach) < Infinity }))
  };
}

// the old engine, as the app runs it
function old(event) {
  const ev = EVENTS[event], out = [];
  for (const dem of ["srtm", "cop"]) {
    const { g, p, points } = setup(event, dem), jn = Plan.joins(g, p);
    for (const f of ev.floods) for (const roughness of C.roughness) {
      const id = f.size === "smaller" ? "kind" : "harsh";
      const fl = Plan.flood(g, C, p, jn, { Q: f.Q, roughness, celerity: C.cases[id].celerity });
      out.push({ dem, size: f.size, n: roughness, points: points.map((q) => ({ name: q.name, at: fl.at[q.k] / 60, reached: q.reach.some((c) => fl.arr[c] < Infinity) })) });
    }
  }
  return out;
}

function judge(event, runs) {
  const lines = [];
  let pass = true;
  for (const dem of ["srtm", "cop"]) for (const pt of EVENTS[event].points) {
    const got = runs.filter((r) => r.dem === dem).map((r) => r.points.find((q) => q.name === pt.name));
    const times = got.map((q) => (Number.isFinite(q.at) ? q.at : Infinity)), early = Math.min(...times), late = Math.max(...times);
    const reached = got.every((q) => q.reached), neverLate = early <= pt.obs, notEarly = early >= pt.obs / 3;
    pass = pass && reached && neverLate && notEarly;
    lines.push(`${dem} ${pt.name.padEnd(20)} modelled ${early.toFixed(0)} to ${late.toFixed(0)} min, observed ${pt.obs} | reached ${reached} | never late ${neverLate} | not uselessly early ${notEarly} | bracketed ${early <= pt.obs && pt.obs <= late}`);
  }
  lines.push(`OVERALL: ${pass ? "PASS" : "FAIL"}`);
  return lines;
}

const hashes = () => ["config.js", "plan.js", "swe.js", "river.js"].map((f) => `${f} ${crypto.createHash("sha256").update(fs.readFileSync(path.join(E, f))).digest("hex").slice(0, 16)}`).join(", ");

function main(event) {
  const cases = [];
  for (const dem of ["srtm", "cop"]) for (const size of ["smaller", "larger"]) for (const n of C.roughness) cases.push({ event, dem, size, n });
  const workers = Number(process.env.WORKERS) || Math.max(1, Math.min(3, os.cpus().length - 2)), queue = cases.slice(), done = [];
  const frozen = hashes();
  const start = () => {
    const c = queue.shift();
    if (!c) return;
    const child = fork(__filename, [], { execArgv: ["--max-old-space-size=3000"] });
    child.on("message", (r) => { done.push(r); console.log(JSON.stringify(r)); if (done.length === cases.length) report(); else start(); });
    child.on("exit", (code) => { if (code) { console.log("case failed", JSON.stringify(c)); process.exit(1); } });
    child.send(c);
  };
  const report = () => {
    const lines = ["DYNAMIC MODEL", ...judge(event, done), "", ...done.map((r) => `${r.dem} ${r.size} n=${r.n}: ${r.points.map((q) => `${q.name} ${q.at.toFixed(0)}`).join(", ")} | simulated ${r.simulated.toFixed(0)} min in ${r.seconds.toFixed(0)} s | mass error ${r.massError.toExponential(1)}`)];
    if (event === "lugge") {
      const o = old(event);
      lines.push("", "OLD ENGINE (the live app's)", ...judge(event, o), "", ...o.map((r) => `${r.dem} ${r.size} n=${r.n}: ${r.points.map((q) => `${q.name} ${q.at.toFixed(0)}`).join(", ")}`));
      for (const dem of ["srtm", "cop"]) { const s = setup(event, dem); lines.push(`${dem}: ${s.points.map((q) => `${q.name} is ${q.km.toFixed(1)} km down the line (line passes ${q.off.toFixed(0)} m from Punakha Dzong)`).join("; ")}`); }
    }
    console.log(lines.join("\n"));
    const what = event === "lugge" ? "THE TEST: the unseen 1994 Lugge Tsho flood. Run once." : "Development flood (South Lhonak). Agreement here is not evidence.";
    fs.writeFileSync(path.join(__dirname, `RESULT_river_${event}.md`), `# ${what}\n\nRun ${new Date().toISOString().slice(0, 16)} UTC, mark PASSMARK_lugge.md. Code: ${frozen}.\n\n\`\`\`\n${lines.join("\n")}\n\`\`\`\n`);
  };
  for (let i = 0; i < workers; i++) start();
}

if (process.send) process.on("message", (c) => process.send(one(c), () => process.exit(0)));
else if (require.main === module) {
  const what = process.argv[2];
  if (what === "terrain") terrain();
  else if (EVENTS[what]) {
    if (what === "lugge" && fs.existsSync(path.join(__dirname, "RESULT_river_lugge.md"))) { console.log("The test has already been run once. See RESULT_river_lugge.md."); process.exit(1); }
    main(what);
  } else console.log("usage: node test/heldout_lugge.js terrain|lhonak|lugge");
}
