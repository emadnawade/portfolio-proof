// node test/test_escape.js     the marks in PASSMARK_escape.md that need no browser (2, 3, 4, 5; mark 6 is in test_pocket.js)
const fs = require("fs"), path = require("path"), zlib = require("zlib");
const ROOT = path.join(__dirname, ".."), APP = path.join(ROOT, "public", "app"), DIR = path.join(APP, "escape");
const Escape = require(path.join(DIR, "model.js")), Walk = require(path.join(APP, "pocket", "code.js"));
const { build } = require(path.join(ROOT, "tools", "make_escape.js")), { study } = require(path.join(ROOT, "tools", "make_pocket.js"));
let pass = 0, fail = 0;
const ok = (cond, name, extra) => { if (cond) pass++; else { fail++; console.log("FAIL", name, extra === undefined ? "" : extra); } };

let seed = 11;
const rnd = (n) => { seed = (seed * 48271) % 2147483647; return seed % n; };

for (const id of ["lahaul", "kedarnath"]) {
  const data = JSON.parse(fs.readFileSync(path.join(DIR, "data", `${id}.json`), "utf8"));
  const pack = JSON.parse(fs.readFileSync(path.join(APP, "pocket", "data", `${id}.json`), "utf8"));
  const { area, analysis } = study(id);
  const fresh = build(id, area, analysis);
  ok(JSON.stringify({ ...fresh, made: 0 }) === JSON.stringify({ ...data, made: 0 }), `${id}: the shipped file is what the builder gives now`);
  ok(data.pack === pack.id && data.routes.length === pack.routes.length && data.routes.every((r, i) => r.n === pack.routes[i].n && r.buildings === pack.routes[i].buildings), `${id}: same routes as the walk cards`);
  ok(data.cases.length === 8 && data.buildings.every((b) => b.c.length === 8), `${id}: 8 flood cases`);
  const flooded = area.buildingCells.filter((c) => analysis.res.flooded[c]).length;
  ok(data.total === flooded && data.buildings.length + data.noRoute === flooded, `mark 4: ${id}: every flood-ground building is in the file`);

  const none = Escape.adjust(data, []);
  const at = (adj, minutes, who) => Escape.counts(data, adj, minutes * 60, who);
  let order = 0, slowWins = 0, lost = 0;
  for (let m = 0; m <= 75; m++) {
    for (const who of ["fit", "slow"]) {
      const now = at(none, m, who), later = at(none, m + 1, who);
      now.forEach((b, i) => { if (later[i].out > b.out) order++; });
      const g = Escape.groups(data, now);
      if (g.inTime + g.quicker + g.noDelayEnough + g.blocked + g.noRoute !== g.total) lost++;
    }
    const fit = at(none, m, "fit"), slow = at(none, m, "slow");
    fit.forEach((b, i) => { if (slow[i].out > b.out) slowWins++; });
  }
  ok(order === 0, `mark 2: ${id}: more delay never raises a count`, order);
  ok(slowWins === 0, `mark 2: ${id}: a slow walker never does better`, slowWins);
  ok(lost === 0, `mark 4: ${id}: every building is in exactly one group`, lost);

  // mark 3: random piles of reports, true or forged
  const report = () => ({ pack: rnd(8) ? data.pack : rnd(65536), route: rnd(data.routes.length + 2), result: rnd(3), problem: rnd(8), where: rnd(16), minutes: rnd(rnd(2) ? 512 : 20), day: rnd(2048), gps: rnd(4), who: rnd(3), night: rnd(2) });
  let raised = 0, grew = 0, wrongBlock = 0;
  for (let i = 0; i < 3000; i++) {
    const pile = Array.from({ length: rnd(6) }, report), more = pile.concat(report());
    const a = Escape.adjust(data, pile), b = Escape.adjust(data, more), m = rnd(40), who = rnd(2) ? "fit" : "slow";
    const base = at(none, m, who), x = at(a, m, who), y = at(b, m, who);
    base.forEach((v, k) => {
      if (x[k].known && x[k].out > v.out) raised++;
      if (y[k].known && (!x[k].known || y[k].out > x[k].out)) grew++;
      const blocked = pile.some((r) => r.pack === data.pack && r.route === v.route && r.result === 2);
      if (x[k].known === blocked) wrongBlock++;
    });
  }
  ok(raised === 0, `mark 3: ${id}: no reports raise a count above the model's`, raised);
  ok(grew === 0, `mark 3: ${id}: one more report never raises a count or unblocks`, grew);
  ok(wrongBlock === 0, `mark 3: ${id}: a blocked report withdraws exactly its route`, wrongBlock);
  const base = { pack: data.pack, route: 1, result: 2, problem: 1, where: 7, minutes: 9, day: 340, gps: 1, who: 0, night: 0 };
  const same = (list) => JSON.stringify(at(Escape.adjust(data, list), 10, "fit")) === JSON.stringify(at(none, 10, "fit"));
  ok(same([{ ...base, route: 0 }]) && same([{ ...base, pack: (data.pack + 1) % 65536 }]), `mark 3: ${id}: practice and other-valley codes change nothing`);
  const slowWalk = { ...base, result: 0, minutes: 200 };
  ok(Escape.adjust(data, [slowWalk]).get(1).fit > 1 && Escape.adjust(data, [slowWalk]).get(1).slow >= Escape.adjust(data, [slowWalk]).get(1).fit, `${id}: a very slow walk stretches the times`);
  ok(same([{ ...slowWalk, gps: 2 }]), `${id}: a walk the position shows went elsewhere gives no time`);
  ok(Walk.decode(Walk.encode(slowWalk)).ok, `${id}: such a report fits in a code`);
  // faults the independent check found
  const long = data.routes.find((r) => r.fitS >= 200), mins = Math.round((long.fitS * 1.35) / 60) + 1;
  const darkFit = { ...base, route: long.n, result: 0, minutes: mins, who: 0, night: 1 };
  const expected = ((mins - 0.5) * 60) / (long.fitS * data.night);
  ok(Math.abs(Escape.adjust(data, [darkFit]).get(long.n).fit - Math.max(1, expected)) < 1e-9, `${id}: a fit walk in the dark is judged against the dark pace`);
  const quick = { ...base, result: 0, minutes: 1 };
  ok(Escape.adjust(data, [quick]).used === 0 && Escape.adjust(data, [base, base]).used === 1, `${id}: only reports that change something are counted, once`);
  ok(Escape.adjust(data, [{ ...base, pack: (data.pack + 1) % 65536 }]).other === 1, `${id}: a report for older routes is mentioned`);
  ok(at(none, 30, "slow").filter((b) => b.limit < 120).length <= Escape.groups(data, at(none, 30, "slow")).noDelayEnough, `${id}: "quicker" never means walking within seconds`);
}

const files = ["index.html", "escape.css", "escape.js", "model.js", "sw.js", "data/lahaul.json", "data/kedarnath.json", "../pocket/pocket.css", "../pocket/code.js", "../pocket/icon.svg"];
const gz = files.reduce((s, f) => s + zlib.gzipSync(fs.readFileSync(path.join(DIR, f)), { level: 9 }).length, 0);
ok(gz <= 40000, "mark 5: page and both valleys at most 40,000 bytes gzipped", gz);
console.log(`size: ${gz} bytes gzipped`);
const text = ["index.html", "escape.js"].map((f) => fs.readFileSync(path.join(DIR, f), "utf8").replace(/<meta[^>]*>/g, "")).join("\n");
ok(!/\d\s?%|\}%|percent|probab|chance|surviv|\bodds\b/i.test(text), "mark 4: no percentage, probability or chance wording");

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
