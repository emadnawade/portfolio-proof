// node test/test_relief.js     the relief brief: grid references are right, a site that cannot be read is never passed, the
// one file contacts and stores nothing, and the ground screen that failed its mark lists no ground.
const fs = require("fs"), path = require("path");
const R = path.join(__dirname, "..", "relief");
const Grid = require(path.join(R, "grid.js")), Bed = require("../public/app/bed/model.js");
const { build, page } = require("../tools/make_relief.js");
let passed = 0, failed = 0;
const ok = (name, cond) => { if (cond) passed++; else failed++; console.log(`${cond ? "PASS" : "FAIL"} ${name}`); };
const metres = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos((a.lat * Math.PI) / 180));

// two published worked examples, and a value that follows from the definition
const cn = Grid.toUtm(43.642567, -79.387139);
ok("published UTM example (CN Tower: 17T 630084 4833438) within 1.5 m", cn.zone === 17 && Math.hypot(cn.e - 630084, cn.n - 4833438) < 1.5);
// Wikipedia's example, placed there at 21°24'35"N 157°54'57"W (whole seconds, hence 40 m): an even-numbered zone.
// An earlier version of this check had the latitude mistyped as 21.31 and failed; the code was not changed.
const hono = Grid.fromGrid("4Q FJ 12345 67890");
ok("published MGRS example (4Q FJ 12345 67890) within 40 m", !!hono && metres(hono, { lat: 21 + 24 / 60 + 35 / 3600, lon: -(157 + 54 / 60 + 57 / 3600) }) < 40);
// odd-numbered zone: letters worked by hand from the published rule (rows start at A in odd zones). Not a published example.
ok("odd-numbered zone lettering follows the rule (17T PJ for the CN Tower)", Grid.toGrid(43.642567, -79.387139).startsWith("17T PJ 3008 3343"));
const mid = Grid.toUtm(0, 75);
ok("on a zone's centre line at the equator: easting 500000, northing 0", mid.zone === 43 && Math.abs(mid.e - 500000) < 1e-6 && Math.abs(mid.n) < 1e-6);

let seed = 7, worst1 = 0, worst10 = 0, bad = 0;
const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
for (let i = 0; i < 20000; i++) {
  const p = { lat: 6 + rnd() * 32, lon: 67 + rnd() * 31 };
  const a = Grid.fromGrid(Grid.toGrid(p.lat, p.lon, 10)), b = Grid.fromGrid(Grid.toGrid(p.lat, p.lon, 8));
  if (!a || !b || a.coarse) { bad++; continue; }
  worst1 = Math.max(worst1, metres(p, a));
  worst10 = Math.max(worst10, metres(p, b) - b.pad);
}
ok(`20,000 points over India return from 10-figure references within 1 m (worst ${worst1.toFixed(2)})`, bad === 0 && worst1 < 1);
ok("and from 8-figure references within the stated square", worst10 < 0.5);
ok("6 figures is called too coarse; nonsense and far north are refused", Grid.fromGrid("43S FS 123 456").coarse === true && Grid.fromGrid("hello") === null && Grid.fromGrid("43S FS 1234 567") === null && Grid.toGrid(60, 77) === null);

const ref = Grid.toGrid(30.6953, 79.05468);
const got = Grid.sites([`Camp A, ${ref}`, `${ref}, 50`, "Camp B, 30.6953, 79.05468", "Camp C, 44R LU 123 456", `Camp D, ${ref}, 500`, "Camp E, somewhere"].join("\n"), Bed);
ok("grid and latitude lines are read, with the grid square added to the size", got[0].name === "Camp A" && got[0].size === 38 && got[1].size === 58 && got[2].size === 30 && metres(got[0], got[2]) < 10);
ok("coarse, oversize and unreadable lines have no position", got.length === 6 && [3, 4, 5].every((i) => got[i].lat === undefined));

const built = build(), file = fs.readFileSync(path.join(R, "wapsi-relief.html"), "utf8");
const k = built.sectors.kedarnath, grid = Bed.decode(k.pack);
const rambara = k.pack.places.find((q) => q.n === "Rambara").p, line = Grid.sites(Grid.toGrid(rambara[0], rambara[1]), Bed)[0];
ok("Rambara, washed away in 2013, is refused by the grid-reference route", Bed.answer(k.pack, grid, line.lat, line.lon, line.size, []) === "refused");
ok("every listed bridge and road has a grid reference", Object.values(built.sectors).every((s) => s.bridges.every((b) => Grid.fromGrid(b.grid)) && s.stretches.every((t) => Grid.fromGrid(t.from) && Grid.fromGrid(t.to))));
ok("a failed or inconclusive ground mark lists no ground", built.listed === (built.g1 === "PASS" && built.g2 === "PASS") && Object.values(built.sectors).every((s) => built.listed || s.ground === null));
const data = JSON.parse(file.match(/window\.RELIEF = (.*);\n/)[1]);
const same = (x) => JSON.stringify(x).replace(/\d{4}-\d\d-\d\d/g, "");
ok("the file holds what the tool builds now (run tools/make_relief.js if not)", same(data.sectors) === same(built.sectors) && file === page(data));
ok("the file makes no request of any kind, and its own rule forbids it", !/\bfetch\(|XMLHttpRequest|WebSocket|sendBeacon|\bimport\(|<link|<img|src=|href=/.test(file) && file.includes("default-src 'none'"));
ok("the file stores nothing and reads no position", !/localStorage|sessionStorage|indexedDB|document\.cookie|geolocation/.test(file));
ok("it says it is not validated and not an Army system", /Not validated/.test(file) && /Not an Army system/.test(file));

// valley-floor layer and rehearsal world
const valleyMarks = /V1: PASS/.test(fs.readFileSync(path.join(__dirname, "RESULT_valley.md"), "utf8")) && /V2: PASS/.test(fs.readFileSync(path.join(__dirname, "RESULT_valley.md"), "utf8"));
ok("the valley-floor layer is carried only because its own pre-set marks passed", valleyMarks === Object.values(built.sectors).every((s) => Array.isArray(s.valley) && s.valley.length > 0) || (!valleyMarks && Object.values(built.sectors).every((s) => !s.valley || !s.valley.length)));
ok("the file holds the 3D world and its not-a-safety-finding wording", /root\.World = api/.test(file) && /NOT a safety finding/.test(file) && /Open the 3D rehearsal world/.test(file));
ok("the world can only add refusals: a valley hit never turns a refusal into a clear", /valleyHit/.test(fs.readFileSync(path.join(R, "page.js"), "utf8")) && !/valley[^;\n]{0,80}\? *"clear"/.test(fs.readFileSync(path.join(R, "page.js"), "utf8")));

// communications: the terrain carried in the file is the terrain, and no drone height is ever shown
const Link = require(path.join(R, "link.js")), Plan = require("../public/app/engine/plan.js");
(async () => {
  for (const id of ["lahaul", "kedarnath"]) {
    const area = require(`../public/app/data/${id}.js`);
    const got = await Promise.all(data.sectors[id].terrain.map(Link.unpack));
    ok(`${id}: both terrain models come out of the file exactly`, [area.z, area.zc].every((z, i) => { const want = Plan.int16(z); return got[i].length === want.length && got[i].every((v, c) => v === want[c]); }));
  }
  const script = fs.readFileSync(path.join(R, "page.js"), "utf8");
  ok("the page never prints a drone height (that claim failed K3)", !/r\.up\b(?!\s*<= Link\.CIVIL)/.test(script));
  ok("the failed and passed communication results are both on file", /K3: FAIL/.test(fs.readFileSync(path.join(__dirname, "RESULT_link.md"), "utf8")) && /K4: PASS/.test(fs.readFileSync(path.join(__dirname, "RESULT_link_climb.md"), "utf8")));
  // the packed terrain is millions of random letters, so it is set aside before looking for words
  ok("the file handed to others does not name the owner's other design", !/sicari?us|aeon/i.test(file.replace(/[A-Za-z0-9+\/=]{200,}/g, "")));
  // any-valley briefs (tools/make_relief.js --lake)
  const refusal = await require("../public/app/engine/build.js").build({ lat: 27.9, lon: 88.17, tiles: 3, centre: { lat: 30, lon: 80 }, fetchTile: () => { throw new Error("fetched"); } }).catch((e) => e.message);
  ok("a window that leaves out the lake is refused before anything is downloaded", /outside the chosen map window/.test(refusal));
  for (const f of fs.readdirSync(R).filter((f) => /^wapsi-relief-.+\.html$/.test(f))) {
    const one = fs.readFileSync(path.join(R, f), "utf8"), d = JSON.parse(one.match(/window\.RELIEF = (.*);\n/)[1]);
    ok(`${f}: makes no request, says nobody checked it, lists no flat ground`, !/\bfetch\(|XMLHttpRequest|WebSocket|sendBeacon|<link|<img|src=|href=/.test(one) && one.includes("default-src 'none'") && /checked by nobody/.test(d.sectors.custom.note) && d.ground.listed === false);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
