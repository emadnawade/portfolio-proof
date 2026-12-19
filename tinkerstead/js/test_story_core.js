// The scroll story's rules: six stages, a sky that goes dawn, day, dusk, night, and nothing outside its range.
const test = require("node:test");
const assert = require("node:assert");
const C = require("../web/story-core.js");

test("six stages, each with a title and a sentence", () => {
  assert.strictEqual(C.STAGES.length, 6);
  for (const s of C.STAGES) assert.ok(s.title.length > 3 && s.text.length > 10);
});

test("the scroll position maps to the right stage and never leaves the range", () => {
  assert.strictEqual(C.stageOf(0).index, 0);
  assert.strictEqual(C.stageOf(1).index, 5);
  assert.strictEqual(C.stageOf(-3).index, 0);
  assert.strictEqual(C.stageOf(9).index, 5);
  assert.strictEqual(C.stageOf(0.5).index, 3); // halfway is 2.5, which rounds to the street
  const seen = [0, 0.1, 0.3, 0.5, 0.7, 0.9, 1].map((p) => C.stageOf(p).index);
  assert.deepStrictEqual(seen, [...seen].sort((a, b) => a - b)); // only ever forwards as you scroll down
});

test("things grow once, smoothly, and do not exist before their stage", () => {
  assert.strictEqual(C.grown(1.9, 2), 0);
  assert.strictEqual(C.grown(3, 2), 1);
  const mid = C.grown(2.5, 2);
  assert.ok(mid > 0 && mid < 1);
});

test("the sky is light by day and dark at night", () => {
  const lum = (c) => { const n = [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)); return (n[0] + n[1] + n[2]) / 3; };
  assert.ok(lum(C.sky(1.5)[1]) > 180);
  assert.ok(lum(C.sky(5)[0]) < 40);
  assert.strictEqual(C.night(2), 0);
  assert.strictEqual(C.night(5), 1);
  for (let a = 0; a <= 5; a += 0.25) for (const c of C.sky(a)) assert.match(c, /^#[0-9a-f]{6}$/);
});
