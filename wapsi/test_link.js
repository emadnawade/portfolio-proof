// node test/test_link.js     K1, K2 and K3 of PASSMARK_link.md. Writes test/RESULT_link.md.
const fs = require("fs"), path = require("path");
const Link = require("../relief/link.js"), Plan = require("../public/app/engine/plan.js");
let passed = 0, failed = 0;
const ok = (name, cond) => { if (cond) passed++; else failed++; console.log(`${cond ? "PASS" : "FAIL"} ${name}`); };

// K1: made-up ground, 200 x 200 squares of 30 m on the equator
const flat = () => ({ w: 200, h: 200, cell: 30, bounds: { w: 82.97, e: 83.024, s: -0.027, n: 0.027 }, z: new Float64Array(40000) });
const under = Link.look(0, 83, 83), far = Link.look(30, 83, 83);
const hand = (Math.atan((Math.cos(Math.PI / 6) - 6378137 / 42164000) / Math.sin(Math.PI / 6)) * 180) / Math.PI;
ok("directly under the satellite it is straight up", Math.abs(under.el - 90) < 0.1);
ok(`from 30 N on the same longitude: due south, ${hand.toFixed(1)} degrees up`, Math.abs(far.az - 180) < 0.1 && Math.abs(far.el - hand) < 0.1);
ok("a satellite to the east is south-east from India", Link.look(30, 77, 83).az > 90 && Link.look(30, 77, 83).az < 180);
const open = Link.terrain(flat()), a = { x: 20.5, y: 100.5 }, b = { x: 120.5, y: 100.5 };
// flat ground, 3 km apart, 2 m masts: the Earth's bulge is under 0.2 m, so they see each other
ok("flat ground: direct line of sight", Link.sees(open, a, b));
const walled = flat();
for (let y = 0; y < 200; y++) walled.z[y * 200 + 70] = 100;               // a 100 m wall halfway, 1,500 m from each end
const wall = Link.terrain(walled);
ok("a wall blocks it", !Link.sees(wall, a, b));
// by hand: the wall is a 30 m square, so its NEAR edge, 1,485 m along, decides. (The first run used its middle and failed
// this check by 2 m; the code was not changed.)
const bulge = (1485 * (3000 - 1485)) / (2 * (4 / 3) * 6371000);
const want = 2 + ((100 + bulge - 2) * 3000) / 1485;
ok(`over the wall, the far end needs ${want.toFixed(1)} m`, Math.abs(Link.needed(wall, a, b) - want) < 1);
const hover = Link.relays([wall], a, b, 3);
ok("a hover point is found, and it holds", hover.length > 0 && Link.holds(wall, a, b, hover[0], hover[0].up));
ok("ten metres lower than answered does not hold, or is the 30 m floor", hover[0].up <= 30 || !Link.holds(wall, a, b, hover[0], hover[0].up - 10));
const low = flat();
for (let y = 0; y < 200; y++) low.z[y * 200 + 110] = 3000;                 // a wall 300 m to the east
ok("a satellite low in the east is hidden by a wall to the east, one overhead is not", Link.skyOne(Link.terrain(low), { x: 100.5, y: 100.5 }, 143) === "no" && Link.skyOne(Link.terrain(low), { x: 100.5, y: 100.5 }, 83) === "yes");
ok("a ray that leaves the map before clearing the highest ground is unknown", Link.skyOne(Link.terrain(low), { x: 0.5, y: 100.5 }, 23) === "unknown");

// K2 and K3 on the two real valleys
const lines = [], say = (t) => { lines.push(t); console.log(t); };
let seed = 11;
const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
let k2 = true, k3 = true;
for (const id of ["lahaul", "kedarnath"]) {
  const area = require(`../public/app/data/${id}.js`);
  const models = [area.z, area.zc].map((z) => Link.terrain({ w: area.w, h: area.h, cell: area.cell, bounds: area.bounds, z: Plan.int16(z) }));
  const point = () => ({ x: 1 + rnd() * (area.w - 2), y: 1 + rnd() * (area.h - 2) });
  let same = 0, n = 0;
  const count = { yes: 0, no: 0, doubtful: 0, unknown: 0 };
  while (n < 2000) {
    const p = point(), one = Link.skyOne(models[0], p, 83), two = Link.skyOne(models[1], p, 83);
    if (one === "unknown" || two === "unknown") { count.unknown++; continue; }
    n++; same += one === two; count[one === two ? one : "doubtful"]++;
  }
  if (same / n < 0.95) k2 = false;
  say(`K2 ${id}: models agree on ${((100 * same) / n).toFixed(1)}% of ${n} points (yes ${count.yes}, no ${count.no}, disagree ${count.doubtful}; ${count.unknown} near the map edge left out)`);
  let pairs = 0, kept = 0, tries = 0, none = 0;
  while (pairs < 100 && tries < 3000) {
    const p = point(), angle = rnd() * 2 * Math.PI, dist = (1000 + rnd() * 4000) / area.cell;
    const q = { x: p.x + dist * Math.cos(angle), y: p.y + dist * Math.sin(angle) };
    if (q.x < 1 || q.y < 1 || q.x > area.w - 2 || q.y > area.h - 2 || Link.sees(models[0], p, q)) continue;
    tries++;
    const best = Link.relays([models[0]], p, q, 1, 6)[0];
    if (!best || best.up > Link.CIVIL) { none++; continue; }
    pairs++;
    kept += Link.holds(models[1], p, q, best, best.up);
  }
  if (!pairs || kept / pairs < 0.8) k3 = false;
  say(`K3 ${id}: ${kept} of ${pairs} hover points found on one model held on the other (${((100 * kept) / pairs).toFixed(0)}%); ${none} blocked pairs had none at 120 m or less`);
}
say(`K1: ${failed ? "FAIL" : "PASS"}`);
say(`K2: ${k2 ? "PASS" : "FAIL"}`);
say(`K3: ${k3 ? "PASS" : "FAIL"}`);
const result = path.join(__dirname, "RESULT_link.md");
// the first run's result is the result: it is not overwritten
if (!fs.existsSync(result)) fs.writeFileSync(result, `# Communications marks, first run ${new Date().toISOString().slice(0, 16)} UTC\n\nMarks: PASSMARK_link.md.\n\n\`\`\`\n${lines.join("\n")}\n\`\`\`\n`);
console.log(`\n${passed} exact-answer checks passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
