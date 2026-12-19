// node test/test_bed.js     the bed-site check: the map on the phone is the screen that was marked, a doubtful position is
// never answered "not refused", nothing is called safe, and the page stays small.
const fs = require("fs"), path = require("path"), zlib = require("zlib");
const APP = path.join(__dirname, "..", "public", "app"), DIR = path.join(APP, "bed");
const Bed = require(path.join(DIR, "model.js")), Plan = require(path.join(APP, "engine", "plan.js"));
const { make } = require("../tools/make_bedline.js"), { stamp } = require("../tools/stamp.js");
const text = (f) => fs.readFileSync(path.join(DIR, f), "utf8");
let passed = 0, failed = 0;
const ok = (name, cond) => { if (cond) passed++; else failed++; console.log(`${cond ? "PASS" : "FAIL"} ${name}`); };

// a 10 x 10 map of 34 m squares with one refused square, to know the answers by hand
const merc = (v) => Math.log(Math.tan(Math.PI / 4 + (v * Math.PI) / 360));
const toy = { w: 10, h: 10, cell: 34, bounds: { w: 77, e: 77.0036, n: 32.003, s: 32 }, runs: [55, 1, 44] };
const latOf = (y) => (Math.atan(Math.sinh(merc(toy.bounds.n) - (y / 10) * (merc(toy.bounds.n) - merc(toy.bounds.s)))) * 180) / Math.PI;
const lonOf = (x) => toy.bounds.w + (x / 10) * (toy.bounds.e - toy.bounds.w);
const g = Bed.decode(toy), at = (x, y, acc) => Bed.judge(toy, g, latOf(y), lonOf(x), acc);
ok("one refused square decodes where it was put", g.reduce((s, v) => s + v, 0) === 1 && g[55] === 1);
ok("inside the refused square: refused", at(5.5, 5.5, 0) === "refused" && at(5.5, 5.5, 50) === "refused");
ok("one square away, exact position: not refused", at(3.5, 5.5, 0) === "clear");
ok("same spot with a 60 m error circle: too close", at(3.5, 5.5, 60) === "close");
ok("same spot with a 40 m error circle stays clear (refused square is 51 m off)", at(3.5, 5.5, 40) === "clear");
ok("a circle running off the map is not answered clear", at(0.2, 0.2, 30) === "outside");
ok("off the map", Bed.judge(toy, g, 10, 10, 0) === "outside");
ok("a vague or missing position answers nothing", at(1, 1, 101) === "weak" && at(1, 1, NaN) === "weak" && at(1, 1, undefined) === "weak" && at(1, 1, -1) === "weak");
let damaged = false;
try { Bed.decode({ ...toy, runs: [55, 1] }); } catch (e) { damaged = true; }
ok("cut-short map data is refused, not read as empty ground", damaged);

for (const id of ["lahaul", "kedarnath"]) {
  const pack = JSON.parse(text(`data/${id}.json`)), grid = Bed.decode(pack), s = make(id);
  ok(`${id}: the phone's map is exactly the screen (rebuild with tools/make_bedline.js if not)`, grid.length === s.refused.length && grid.every((v, c) => v === s.refused[c]));
  // every cell the old engine floods in any flood must be refused
  let missed = 0;
  for (const d of s.analysis.dems) for (const r of d.runs) for (let c = 0; c < grid.length; c++) if (r.flood.arr[c] < Infinity && !grid[c]) missed++;
  ok(`${id}: no flooded square is left unrefused`, missed === 0);
  ok(`${id}: compressed map under 5 KB`, zlib.gzipSync(text(`data/${id}.json`)).length < 5000);
  if (id === "kedarnath") for (const name of ["Rambara", "Gaurikund", "Kedarnath"]) {
    const p = pack.places.find((q) => q.n === name);
    ok(`${name}, hit in 2013, is answered "refused" through the page's own reading`, !!p && Bed.judge(pack, grid, p.p[0], p.p[1], 0) === "refused");
    ok(`${name} agrees with the engine's cell numbering`, !!p && grid[Plan.cellOf(s.area, p.p[0], p.p[1])] === 1);
  }
}

// flood marks and the site list, on the toy map
const nowhere = [], here = [{ lat: latOf(1.5), lon: lonOf(1.5), year: 1995, how: "told" }];
const withMarks = (x, y, acc, m) => Bed.answer(toy, g, latOf(y), lonOf(x), acc, m);
ok("with no marks the answer is the model's", withMarks(3.5, 5.5, 0, nowhere) === "clear" && withMarks(5.5, 5.5, 0, nowhere) === "refused");
ok("a mark refuses ground the model did not", withMarks(1.5, 1.5, 0, nowhere) === "clear" && withMarks(1.5, 1.5, 0, here) === "marked" && withMarks(3.5, 1.5, 0, here) === "marked");
ok("past 100 m it does not, until the position error reaches it", withMarks(5.5, 1.5, 0, here) === "clear" && withMarks(5.5, 1.5, 60, here) === "marked");
// every square, error size and set of marks: a mark may only turn an answer into a refusal
let lifted = 0;
for (let x = 0.5; x < 10; x++) for (let y = 0.5; y < 10; y++) for (const acc of [0, 30, 100, 101]) {
  const a = withMarks(x, y, acc, nowhere), b = withMarks(x, y, acc, here);
  if (a !== b && !(b === "marked" && a !== "refused" && a !== "weak")) lifted++;
}
ok("no mark ever lifts a refusal or answers for a vague position", lifted === 0);
const listed = Bed.sites("Upper camp, 32.4756, 77.1234\n32.4,77.1,0\nbad line\nTents, 32.4, 77.1, 500\n32,4756, 77,1234\n\nA; 32.4; 77.1; 40");
ok("a list keeps every non-empty line, readable or not", listed.length === 6);
ok("name, point and size are read; size defaults to 30 m", listed[0].name === "Upper camp" && listed[0].size === 30 && listed[1].name === "" && listed[1].size === 0 && listed[5].size === 40);
ok("a nameless line, a size over 100 m and comma decimals are not checked", [2, 3, 4].every((i) => listed[i].lat === undefined && listed[i].line));
const back = Bed.readMarks(here.map(Bed.markLine).join("\n") + "\nWM 1 2 3\nWM 95.0 77.0 - saw\nhello");
ok("a mark survives being copied and pasted; other text is not taken as one", back.marks.length === 1 && back.marks[0].year === 1995 && back.marks[0].how === "told" && Math.abs(back.marks[0].lat - here[0].lat) < 1e-5 && back.bad.length === 3);
ok("speech uses only a voice on the phone", /v\.localService/.test(text("bed.js")));

const sw = text("sw.js"), s = stamp("bed");
ok("every file the page needs is saved for offline use", ["index.html", "bed.css", "bed.js", "model.js", "data/lahaul.json", "data/kedarnath.json"].every((f) => sw.includes(`"${f}"`)) && s.files.every((f) => f === "./" || fs.existsSync(path.join(DIR, f))));
ok("the offline store is named after the files (run tools/stamp.js)", s.current);
const all = s.files.filter((f) => f !== "./").reduce((n, f) => n + zlib.gzipSync(fs.readFileSync(path.join(DIR, f))).length, 0);
ok(`the whole page is under 25 KB compressed (${(all / 1024).toFixed(1)} KB)`, all < 25 * 1024);

const js = text("bed.js"), html = text("index.html");
const en = js.slice(js.indexOf("en: {"), js.indexOf("hi: {")), hi = js.slice(js.indexOf("hi: {"), js.indexOf("const $"));
const keys = (b) => [...b.matchAll(/(?:^|[,{]\s*)(\w+): "/gm)].map((m) => m[1]).filter((k) => k !== "en" && k !== "hi").sort().join();
ok("every line exists in English and Hindi", keys(en) === keys(hi) && keys(en).length > 100);
ok("every line the page asks for exists", [...html.matchAll(/data-t="(\w+)"/g)].every((m) => new RegExp(`\\b${m[1] === "other" ? "otherHead" : m[1]}: "`).test(en)));
ok("'safe' appears only to deny it", [...en.matchAll(/[^.;]*\bsafe(?:ty)?\b[^.;"]*/gi)].every((m) => /never|not/i.test(m[0])));
ok("the page contacts nothing outside itself", !/https?:\/\//.test(js + html));
ok("the position is read only after a tap", js.indexOf("watchPosition") > js.indexOf('$("here").addEventListener'));

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
