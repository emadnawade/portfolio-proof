// node test/test_actions.js : siren placement and action counts against brute force
const A = require("../public/app/engine/actions.js");
let pass = 0, fail = 0;
const ok = (c, name, extra) => { if (c) pass++; else { fail++; console.log("FAIL", name, extra ?? ""); } };
let seed = 3;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const w = 40, cell = 30;
for (let t = 0; t < 40; t++) {
  const L = new Float64Array(w * w), points = [];
  for (let i = 0; i < 25; i++) { const c = Math.floor(rnd() * w * w); L[c] = (rnd() * 30 - 5) * 60; points.push({ c, weight: 1 + Math.floor(rnd() * 9) }); }
  const opt = { w, cell, L, points, count: 2, radiusM: 200, sirenMin: 2, baselineMin: 15, reactMin: 5 };
  const r = A.sirens(opt);
  // brute force: the best pair of sites among all candidate cells used by the greedy
  const sites = [...new Set(points.map((p) => p.c))];
  const gainOf = (chosen) => points.reduce((s, p) => s + (L[p.c] >= 7 * 60 && L[p.c] < 20 * 60 && chosen.some((c) => Math.hypot((c % w) - (p.c % w), Math.floor(c / w) - Math.floor(p.c / w)) * cell <= 200) ? p.weight : 0), 0);
  let best = 0;
  for (const a of sites) for (const b of sites) best = Math.max(best, gainOf([a, b]));
  ok(r.gained === gainOf(r.sites.map((x) => x.c)), "the claimed gain matches a recount", `${r.gained} ${gainOf(r.sites.map((x) => x.c))}`);
  ok(r.gained >= 0.63 * best, "greedy reaches at least 63% of the best pair", `${r.gained} of ${best}`);
  ok(r.without + r.couldGain + r.cannot === r.total, "every point is counted once");
}
const L = new Float64Array([600, -60, Infinity, 1200]), pts = [{ c: 0, weight: 2 }, { c: 1, weight: 3 }, { c: 3, weight: 4 }];
const g = A.grid(L, pts, [0, 5, 10], [5, 15]);
ok(JSON.stringify(g) === JSON.stringify([[6, 4], [6, 4], [4, 0]]), "grid counts who gets out for each warning and start time", JSON.stringify(g));
const walk = { arr: [10, 10, Infinity, 10], L: [5, 4, Infinity, -Infinity], ptr: [1, 2, -1, -1] };
const spots = A.assembly({ w: 4, cell: 30, walk, points: [{ c: 0, weight: 2 }, { c: 1, weight: 1 }, { c: 3, weight: 5 }] });
ok(spots.length === 1 && spots[0].c === 2 && spots[0].weight === 3, "assembly points are where the ways out end; no-way cells are left out", JSON.stringify(spots));
console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
