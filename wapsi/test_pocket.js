// node test/test_pocket.js     the marks in PASSMARK_pocket.md that need no browser (1, 3, 4, 5, 6, 7)
const fs = require("fs"), path = require("path"), zlib = require("zlib"), vm = require("vm");
const ROOT = path.join(__dirname, ".."), POCKET = path.join(ROOT, "public", "app", "pocket"), E = path.join(ROOT, "public", "app", "engine");
const Walk = require(path.join(POCKET, "code.js"));
const C = require(E + "/config.js"), Plan = require(E + "/plan.js"), Compute = require(E + "/compute.js"), SC = require(E + "/scenarios.js");
let pass = 0, fail = 0;
const ok = (cond, name, extra) => { if (cond) pass++; else { fail++; console.log("FAIL", name, extra === undefined ? "" : extra); } };
const packOf = (id) => JSON.parse(fs.readFileSync(path.join(POCKET, "data", `${id}.json`), "utf8"));

// ---------- mark 1: size ----------
const shell = ["index.html", "pocket.css", "pocket.js", "code.js", "help.js", "sw.js", "manifest.webmanifest", "icon.svg", "data/lahaul.json", "data/kedarnath.json"];
const gz = shell.reduce((s, f) => s + zlib.gzipSync(fs.readFileSync(path.join(POCKET, f)), { level: 9 }).length, 0);
ok(gz <= 60000, "mark 1: everything needed offline is at most 60,000 bytes gzipped", gz);
console.log(`size: ${gz} bytes gzipped`);
const sw = fs.readFileSync(path.join(POCKET, "sw.js"), "utf8");
ok(shell.filter((f) => f !== "sw.js").every((f) => sw.includes(`"${f}"`)), "the walk check saves every file it needs");

// ---------- mark 3: the code ----------
let seed = 7;
const rnd = (n) => { seed = (seed * 48271) % 2147483647; return seed % n; };
const random = () => ({ pack: rnd(65536), route: rnd(64), result: rnd(3), problem: rnd(8), where: rnd(16), minutes: rnd(512), day: rnd(2048), gps: rnd(4), who: rnd(3), night: rnd(2) });
let wrong = 0, longest = 0;
for (let i = 0; i < 100000; i++) {
  const r = random(), code = Walk.encode(r), d = Walk.decode(code);
  longest = Math.max(longest, code.length);
  if (!d.ok || Object.keys(r).some((k) => d.report[k] !== r[k])) wrong++;
}
ok(wrong === 0, "mark 3: 100,000 reports come back exactly", wrong);
ok(longest <= 20, "mark 3: a code is at most 20 characters", longest);
const ABC = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
let tried = 0, slipped = 0;
for (let i = 0; i < 1000; i++) {
  const s = Walk.encode(random()).replace(/-/g, "");
  for (let k = 0; k < s.length; k++) {
    for (const ch of ABC) if (ch !== s[k]) { tried++; if (Walk.decode(s.slice(0, k) + ch + s.slice(k + 1)).ok) slipped++; }
    if (k + 1 < s.length && s[k] !== s[k + 1]) { tried++; if (Walk.decode(s.slice(0, k) + s[k + 1] + s[k] + s.slice(k + 2)).ok) slipped++; }
  }
}
ok(slipped === 0, "mark 3: every wrong character and swapped pair is rejected", `${slipped} of ${tried}`);
console.log(`code: ${tried} damaged codes tried, ${slipped} accepted`);
const r1 = random(), c1 = Walk.encode(r1);
ok(Walk.decode(c1.toLowerCase().replace(/-/g, " ")).ok, "spaces and small letters are accepted");
ok(!Walk.decode(c1.slice(0, -1)).ok && !Walk.decode(c1 + "7").ok && !Walk.decode("").ok, "short, long and empty text are rejected");
const two = [random(), random()].map(Walk.encode);
const msg = Walk.find(`Wapsi ${two[0]} and also route two ${two[1].replace(/-/g, " ")} thanks`);
ok(msg.good.length === 2 && msg.bad === 0, "two codes are found inside an ordinary message", JSON.stringify(msg.bad));
const garbled = two[0].slice(0, -1) + ABC[(ABC.indexOf(two[0].slice(-1)) + 1) % 32];
ok(Walk.find(`Wapsi ${garbled}`).bad === 1, "a damaged code is reported, not dropped silently");

// ---------- marks 3 and 6: reading reports against a pack ----------
const lah = packOf("lahaul"), ked = packOf("kedarnath");
const base = { pack: lah.id, route: 1, result: 0, problem: 0, where: 0, minutes: 9, day: 340, gps: 1, who: 0, night: 0 };
const at = (list) => Walk.standing(list, lah);
ok(lah.id !== ked.id, "the two valleys have different pack ids");
ok(at([]).routes.every((s) => !s.latest), "mark 6: with no code, no route is shown as walked");
ok(at([base]).routes.filter((s) => s.latest).length === 1, "mark 6: one report marks one route");
const stale = at([{ ...base, pack: (lah.id + 1) % 65536 }]);
ok(stale.routes.every((s) => !s.latest) && stale.other === 1, "mark 3: a code for different routes is rejected and counted");
ok(at([{ ...base, route: 0 }]).routes.every((s) => !s.latest), "mark 6: practice walks mark nothing");
ok(at([{ ...base, route: 63 }]).routes.every((s) => !s.latest), "a route number the pack does not have marks nothing");
ok(at([base, { ...base, result: 2, day: 341 }]).routes[0].latest.result === 2, "mark 6: a later blocked replaces walked");
ok(at([{ ...base, result: 2, day: 341 }, base]).routes[0].latest.result === 2, "mark 6: the order of arrival does not matter");
ok(at([base, { ...base, result: 2 }]).routes[0].latest.result === 2 && at([{ ...base, result: 2 }, base]).routes[0].latest.result === 2, "same day: the worst result wins");
ok(at([base, base]).routes[0].count === 1, "a message sent twice counts once");

// ---------- GPS judgement ----------
const line = [[0, 0], [100, 0], [200, 0]];
const fix = (x, y, acc = 10) => ({ p: [x, y], acc });
ok(Walk.judge([], line, true) === 0, "no position");
ok(Walk.judge([fix(0, 0, 200), fix(9, 0, 200)], line, true) === 3, "weak position is called weak");
ok(Walk.judge([0, 40, 80, 120, 160, 200].map((x) => fix(x, 12)), line, true) === 1, "followed the route");
ok(Walk.judge([0, 40, 80, 120, 160, 200].map((x) => fix(x, 300)), line, true) === 2, "walked somewhere else");
ok(Walk.judge([0, 10, 20, 30, 40, 50].map((x) => fix(x, 0)), line, true) === 2, "claimed arrival without reaching the end");
ok(Walk.judge([0, 10, 20, 30, 40, 50].map((x) => fix(x, 0)), line, false) === 1, "stopped part way, on the route");

// ---------- faults an independent review found (2026-12-07) ----------
const still = Array.from({ length: 6 }, () => fix(0, 0));
ok(Walk.judge(still, line, true) !== 1, "standing at A is not a walk");
ok(Walk.judge(still, [[0, 0], [60, 0]], true) !== 1, "a very short route cannot be confirmed from one spot");
ok(Walk.judge(still.concat(fix(200, 0)), line, true) !== 1, "A then B with nothing between is not a walk");
const hurt = two[1].replace(/-/g, "").slice(0, -1) + ABC[(ABC.indexOf(two[1].slice(-1)) + 1) % 32];
for (const [name, bad] of [["spaced", `${hurt.slice(0, 5)} ${hurt.slice(5, 10)} ${hurt.slice(10)}`], ["short", hurt.slice(1)], ["split", `${hurt.slice(0, 10)} ${hurt.slice(10)}`]]) {
  const f = Walk.find(`Wapsi ${two[0]} then ${bad}`);
  ok(f.good.length === 1 && f.bad >= 1, `a mangled second code is reported (${name})`, JSON.stringify([f.good.length, f.bad]));
}
ok(Walk.find(`Wapsi ${two[0]} sent 10am, 25 min, route 4`).bad === 0, "ordinary words are not called mangled codes");
ok(at([{ ...base, result: 2 }, { ...base, day: 900 }]).routes[0].latest.result === 2, "a wrong or later date cannot hide a blocked report");
const { stamp } = require(path.join(ROOT, "tools", "stamp.js"));
for (const page of ["pocket", "escape"]) ok(stamp(page).current, `${page}: the offline store name matches the files (run node tools/stamp.js)`);

// ---------- help message (PASSMARK_escape mark 6) ----------
const Help = require(path.join(POCKET, "help.js"));
const full = Help.message({ people: 4, hurt: 1, cannotWalk: 2, near: "Sissu", pos: { lat: 32.52965, lon: 77.21033, acc: 12.4, time: "14:05" } });
ok(full === "HELP. Flood. 4 people, 1 hurt, 2 cannot walk. Near Sissu. GPS 32.52965,77.21033 (within 12 m at 14:05).", "help: readable text with position", full);
ok(Help.message({ people: 1, pos: null }) === "HELP. Flood. 1 person. No GPS position.", "help: says when there is no position");
ok(full.length <= 160, "help: fits one SMS", full.length);
ok(Help.link("11 2", "a b&c") === "sms:112?body=a%20b%26c", "help: the SMS link is built safely");
ok(!/fetch\(|XMLHttpRequest|sendBeacon|WebSocket/.test(fs.readFileSync(path.join(POCKET, "help.js"), "utf8")), "help: the message code makes no request");
const requests = fs.readFileSync(path.join(POCKET, "pocket.js"), "utf8").match(/fetch\([^)]*\)|XMLHttpRequest|sendBeacon|WebSocket/g) || [];
ok(requests.length === 1 && requests[0].startsWith("fetch(`data/"), "help: the page's only request is for its own route file", requests.join());

// ---------- the walk card says not to stop at B ----------
const card = fs.readFileSync(path.join(POCKET, "pocket.js"), "utf8");
ok(/past: "Do NOT stop at B/.test(card) && /past: "B पर न रुकें/.test(card) && fs.readFileSync(path.join(POCKET, "index.html"), "utf8").includes('data-t="past"'), "the walk card says to keep climbing past B, in both languages");

// ---------- marks 4 and 5: routes and no countdown (does not call tools/make_pocket.js) ----------
for (const id of ["lahaul", "kedarnath"]) {
  const pack = packOf(id), area = require(path.join(ROOT, "public", "app", "data", `${id}.js`));
  const { dems, res } = Compute.analyse(area, SC[id]);
  const { w, h } = area, merc = (v) => Math.log(Math.tan(Math.PI / 4 + (v * Math.PI) / 360));
  const cellAt = ([x, y]) => {
    const lat = pack.lat0 + y / 110540, lon = pack.lon0 + x / (111320 * Math.cos((pack.lat0 * Math.PI) / 180));
    const cx = Math.floor(((lon - area.bounds.w) / (area.bounds.e - area.bounds.w)) * w);
    const cy = Math.floor(((merc(area.bounds.n) - merc(lat)) / (merc(area.bounds.n) - merc(area.bounds.s))) * h);
    return cy * w + cx;
  };
  // the pack's lines are thinned (up to 8 m off the cells), so walk each segment finely and look at the cells entered
  let river = 0, jumps = 0, wetEnd = 0, lowEnd = 0;
  for (const r of pack.routes) {
    const cells = [cellAt(r.pts[0])];
    for (let i = 1; i < r.pts.length; i++) {
      const [ax, ay] = r.pts[i - 1], [bx, by] = r.pts[i], steps = Math.ceil(Math.hypot(bx - ax, by - ay) / 4);
      for (let s = 1; s <= steps; s++) { const c = cellAt([ax + ((bx - ax) * s) / steps, ay + ((by - ay) * s) / steps]); if (c !== cells[cells.length - 1]) cells.push(c); }
    }
    for (let i = 1; i < cells.length; i++) if (Math.max(Math.abs((cells[i] % w) - (cells[i - 1] % w)), Math.abs(((cells[i] / w) | 0) - ((cells[i - 1] / w) | 0))) > 1) jumps++;
    for (const d of dems) for (const c of cells) if (d.g.noCross[c] && !(d.g.mask[c] & Plan.BRIDGE)) river++;
    const end = cellAt(r.pts[r.pts.length - 1]), ex = end % w, ey = (end / w) | 0;
    for (const d of dems) for (const run of d.runs) {
      if (run.flood.near[end] || run.flood.arr[end] < Infinity) wetEnd++;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
        const x = ex + dx, y = ey + dy; if (x < 0 || y < 0 || x >= w || y >= h) continue;
        const c = y * w + x;
        if (run.flood.arr[c] < Infinity && d.g.z[end] < d.g.z[c] + run.flood.depth[c] + C.freeboardM - 1e-3) lowEnd++;
      }
    }
  }
  const runs = dems.reduce((s, d) => s + d.runs.length, 0);
  ok(runs === 12, `${id}: 12 model runs`, runs);
  ok(jumps === 0, `mark 4: ${id}: every step goes to a neighbouring cell`, jumps);
  ok(river === 0, `mark 4: ${id}: no step enters river on either terrain model`, river);
  ok(wetEnd === 0, `mark 4: ${id}: every end is dry in all 12 runs`, wetEnd);
  ok(lowEnd === 0, `${id}: every end is 5 m above all model water within two cells`, lowEnd);
  const inFlood = area.buildingCells.filter((c) => res.flooded[c]).length;
  const served = pack.routes.reduce((s, r) => s + r.buildings, 0);
  ok(pack.buildings === inFlood && served + pack.noRoute === inFlood, `mark 4: ${id}: every building in the flood ground is served or counted`, `${served} + ${pack.noRoute} vs ${inFlood}`);

  const keys = new Set();
  JSON.stringify(pack, (k, v) => { if (k && isNaN(+k)) keys.add(k); return v; });
  const allowed = new Set("v area name made lat0 lon0 box noRoute buildings step routes ways rivers wet places id place hi len up min minSlow pts n p".split(" "));
  ok([...keys].every((k) => allowed.has(k)), `mark 5: ${id}: the pack holds no arrival time or deadline`, [...keys].filter((k) => !allowed.has(k)).join());
}
const page = fs.readFileSync(path.join(POCKET, "pocket.js"), "utf8");
ok(!/arrive[^d]|arrival|deadline|\.arr\b/i.test(page), "mark 5: the page code reads no arrival time or deadline");

// ---------- mark 7: the main app's offline support on a bad link ----------
async function weakNetwork() {
  const stores = new Map(), asked = [];
  let network = async () => ({ ok: true, clone() { return this; }, from: "network" });
  const keyOf = (x) => new URL(typeof x === "string" ? x : x.url, "https://w.test/app/").pathname;
  const store = (name) => {
    if (!stores.has(name)) stores.set(name, new Map());
    const m = stores.get(name);
    return {
      match: async (r) => m.get(keyOf(r)),
      keys: async () => [...m.keys()].map((k) => ({ url: "https://w.test" + k })),
      put: async (r, v) => m.set(keyOf(r), v),
      add: async (r) => { const v = await fakeFetch(r); if (!v.ok) throw new Error("bad"); m.set(keyOf(r), v); },
      addAll: async (list) => { const got = await Promise.all(list.map(fakeFetch)); list.forEach((r, i) => m.set(keyOf(r), got[i])); }
    };
  };
  const caches = { open: async (n) => store(n), keys: async () => [...stores.keys()], delete: async (n) => stores.delete(n) };
  const fakeFetch = (r) => { asked.push(keyOf(r)); return network(keyOf(r)); };
  const on = {};
  const self = { addEventListener: (n, f) => { on[n] = f; }, skipWaiting: async () => {}, clients: { claim: async () => {} } };
  const src = fs.readFileSync(path.join(ROOT, "public", "app", "sw.js"), "utf8").replace("const PATIENCE = 5000", "const PATIENCE = 60");
  vm.runInNewContext(src, { self, caches, fetch: fakeFetch, location: { origin: "https://w.test" }, URL, Promise, setTimeout });
  const fire = async (name) => { let p; on[name]({ waitUntil: (x) => { p = x; } }); await p; };
  const get = (url) => { let p = null; on.fetch({ request: { url, method: "GET" }, respondWith: (x) => { p = x; }, waitUntil: () => {} }); return p; };
  const big = /\/data\/(lahaul|kedarnath)\.js|\/data\/img\//;

  network = async (p) => { if (big.test(p)) throw new Error("link dropped"); return { ok: true, clone() { return this; }, from: "network" }; };
  let installed = true;
  await fire("install").catch(() => { installed = false; });
  ok(installed, "mark 7: installs even though no large file can be fetched");
  for (const k of ["wapsi-v4", "pocket-v1", "wapsi-data-v1"]) store(k);
  await store("wapsi-v4").put("data/kedarnath.js", { from: "old version" });
  await store("wapsi-v4").put("app.js", { from: "old version" });
  await fire("activate");
  ok((await store("wapsi-data-v1").match("data/kedarnath.js"))?.from === "old version" && !(await store("wapsi-data-v1").match("app.js")), "an update keeps the large files already saved, and no old code");
  ok(stores.has("pocket-v1") && !stores.has("wapsi-v4") && stores.has("wapsi-data-v1"), "mark 7: never deletes the walk check's files; drops only old app stores");

  await store("wapsi-data-v1").put("data/lahaul.js", { from: "saved" });
  asked.length = 0;
  ok((await get("https://w.test/app/data/lahaul.js")).from === "saved" && asked.length === 0, "mark 7: a saved data file is served without touching the network");

  await store("wapsi-code-v5").put("app.js", { from: "saved" });
  network = () => new Promise(() => {});                                  // a link that never answers
  const t0 = Date.now();
  ok((await get("https://w.test/app/app.js")).from === "saved" && Date.now() - t0 < 2000, "mark 7: saved code is served when the network does not answer");
  ok(/PATIENCE = 5000/.test(fs.readFileSync(path.join(ROOT, "public", "app", "sw.js"), "utf8")), "mark 7: the wait is 5 s");
  network = async () => { throw new Error("offline"); };
  ok((await get("https://w.test/app/app.js")).from === "saved", "offline: saved code is served");
  network = async () => ({ ok: true, clone() { return this; }, from: "network" });
  ok((await get("https://w.test/app/app.js")).from === "network", "with a good link the newer code is used");
  ok(get("https://w.test/app/pocket/pocket.js") === null && get("https://w.test/api/llm") === null, "the walk check and server functions are left alone");

  const Offline = require(path.join(ROOT, "public", "app", "offline.js"));
  stores.clear();
  network = async (p) => { if (p.endsWith("kedarnath.js")) throw new Error("dropped"); return { ok: true, clone() { return this; } }; };
  const n = await Offline.saveLarge(caches, false);
  ok(n === Offline.FILES.length - 1, "one failed file does not stop the others being saved", n);
  stores.clear();
  ok((await Offline.saveLarge(caches, true)) === 1, "with data saver on only the first area is fetched");
  ok(Offline.DATA === "wapsi-data-v1" && Offline.FILES.every((f) => big.test("/app/" + f) && fs.existsSync(path.join(ROOT, "public", "app", f))), "the two lists name real files and the same store");
  const core = JSON.parse(src.match(/const CORE = (\[[\s\S]*?\]);/)[1]);
  ok(core.every((f) => f === "./" || fs.existsSync(path.join(ROOT, "public", "app", f))), "every file needed to install exists");
}

weakNetwork().then(() => { console.log(`\n${pass} passed, ${fail} failed`); process.exit(fail ? 1 : 0); });
