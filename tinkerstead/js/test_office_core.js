"use strict";
const test = require("node:test");
const assert = require("node:assert");
const C = require("../web/office-core.js");

const KEY = "k".repeat(32);

test("the link is read only when it names a tunnel address and a long key", () => {
  assert.deepEqual(C.parseHash(`#remote=quiet-river-12.trycloudflare.com&key=${KEY}`), { kind: "remote", host: "quiet-river-12.trycloudflare.com", key: KEY });
  assert.equal(C.parseHash(`#remote=evil.example.com&key=${KEY}`).kind, "none");            // a stranger's address is never trusted
  assert.equal(C.parseHash(`#remote=a.trycloudflare.com.evil.com&key=${KEY}`).kind, "none");
  assert.equal(C.parseHash("#remote=a.trycloudflare.com&key=short").kind, "none");
  assert.equal(C.parseHash("#pair=ABCD-2345").code, "ABCD2345");
  assert.equal(C.parseHash("#pair=<script>").kind, "none");
  assert.equal(C.parseHash("").kind, "none");
});

test("the address to call is the tunnel for a remote device and this computer otherwise", () => {
  assert.equal(C.baseFor({ kind: "remote", host: "a-b.trycloudflare.com" }), "https://a-b.trycloudflare.com");
  assert.equal(C.baseFor({ kind: "local" }), "http://127.0.0.1:4317");
});

test("no ready-made command asks for commands or full access, and the editing ones are named as such", () => {
  assert.ok(C.PRESETS.length >= 5);
  for (const p of C.PRESETS) { assert.ok(["look", "edit"].includes(p.mode), p.id); assert.ok(p.prompt.length > 20 && p.prompt.length < 400); }
  assert.ok(C.PRESETS.filter((p) => p.mode === "look").every((p) => /do not change|plain words|list|say what/i.test(p.prompt)));
  assert.equal(C.presetById("nope"), null);
});

const NOW = 1_000_000;
const ev = (n, kind, text, agent = "office", ago = 5) => ({ n, kind, text, agent, at: NOW - ago * 1000 });

test("an agent card says what it is doing, counts its steps and shows who is waiting for a person", () => {
  const status = { running: true, review: true, folder: "shop", agents: [
    { id: "office", engine: "claude", mode: "edit", running: true, waiting: 0, seconds: 42, result: "working" },
    { id: "scout", engine: "codex", mode: "look", running: false, waiting: 0, seconds: 9, result: "done" },
    { id: "op", engine: "claude", mode: "full", running: true, waiting: 1, seconds: 3, result: "working" }] };
  const d = C.derive(status, [ev(1, "you", "fix it"), ev(2, "read", "Read a.py"), ev(3, "edit", "Edit a.py"), ev(4, "say", "done soon"), ev(5, "info", "x", "scout")], NOW);
  const [a, s, o] = d.agents;
  assert.equal(a.state, "working"); assert.equal(a.steps, 3); assert.equal(a.edits, 1); assert.equal(a.reads, 1); assert.equal(a.engine, "Claude Code");
  assert.equal(s.state, "done"); assert.equal(s.engine, "Codex");
  assert.equal(o.state, "waiting"); assert.match(o.label, /at the computer/);
  assert.equal(d.review, true); assert.equal(d.folder, "shop"); assert.match(d.lastSay, /done soon/);
});

test("only the latest run of an agent counts, and a failed run is not shown as finished", () => {
  const status = { agents: [{ id: "office", engine: "claude", mode: "look", running: false, result: "problem", seconds: 1 }] };
  const d = C.derive(status, [ev(1, "you", "old", "office", 90), ev(2, "read", "Read old", "office", 89), ev(3, "you", "new", "office", 10), ev(4, "error", "boom", "office", 9)], NOW);
  assert.equal(d.agents[0].state, "problem"); assert.equal(d.agents[0].steps, 0); assert.equal(d.agents[0].errors, 1);
});

test("the activity bars cover five minutes and ignore old or future events", () => {
  const d = C.derive({ agents: [] }, [ev(1, "read", "a", "x", 2), ev(2, "read", "b", "x", 14), ev(3, "read", "c", "x", 16), ev(4, "read", "old", "x", 400), ev(5, "read", "future", "x", -50)], NOW);
  assert.equal(d.bars.length, 20); assert.equal(d.bars[19], 2); assert.equal(d.bars[18], 1); assert.equal(d.bars.reduce((a, b) => a + b, 0), 3);
});

test("wrapping keeps lines short and marks cut text", () => {
  const lines = C.wrap("one two three four five six seven eight nine ten eleven twelve", 14, 2);
  assert.equal(lines.length, 2); assert.ok(lines.every((l) => l.length <= 15)); assert.match(lines[1], /…$/);
  assert.deepEqual(C.wrap("short", 20, 3), ["short"]);
  assert.equal(C.clock(75), "1:15"); assert.equal(C.clip("a".repeat(50), 10).length, 10);
});

test("pointing at a board finds the button under the point", () => {
  const buttons = [{ id: "a", x: 0.1, y: 0.1, w: 0.2, h: 0.1 }, { id: "b", x: 0.5, y: 0.5, w: 0.2, h: 0.2 }];
  assert.equal(C.hit(buttons, 0.15, 0.15).id, "a"); assert.equal(C.hit(buttons, 0.6, 0.6).id, "b"); assert.equal(C.hit(buttons, 0.9, 0.9), null);
});

test("spoken words are trimmed and kept short, and silence sends nothing", () => {
  assert.equal(C.spoken("  fix   the   button "), "fix the button"); assert.equal(C.spoken("a"), ""); assert.equal(C.spoken("x".repeat(2000)).length, 800);
});

test("the demo agent runs a made-up job and is marked as an agent called demo", () => {
  assert.equal(C.demoFeed(0).events[0].kind, "you"); assert.equal(C.demoFeed(1).running, true);
  const end = C.demoFeed(25); assert.equal(end.running, false); assert.equal(end.events.at(-1).kind, "done"); assert.ok(end.events.every((e) => e.agent === "demo"));
});

test("the keyboard board edits the text: letters, space, backspace, clear, and a length limit", () => {
  const OC = require("../web/office-core.js");
  let t = "";
  for (const k of ["h", "i", "space", "t", "back", "y"]) t = C.typeKey(t, k);
  assert.equal(t, "hi y");
  assert.equal(C.typeKey(t, "clear"), "");
  assert.equal(C.typeKey("", "ctrl"), "");
  assert.equal(C.typeKey("a".repeat(800), "b").length, 800);
  assert.equal(C.KEYROWS.join("").length, 39);
});

test("a diff is trimmed for a board: header lines dropped, plus and minus kept, long lines clipped", () => {
  const OC = require("../web/office-core.js");
  const d = ["--- a/x.js", "+++ b/x.js", "@@ -1,2 +1,2 @@", "-old line", "+new line " + "z".repeat(100), " same", ""].join(String.fromCharCode(10));
  const l = C.diffLines(d, 10, 30);
  assert.deepEqual(l.map((x) => x.k), ["@", "-", "+", " "]);
  assert.ok(l[2].text.length <= 30 && l[2].text.endsWith("…"));
  assert.deepEqual(C.counts(d), { add: 1, del: 1 });
  assert.equal(C.diffLines("", 5).length, 0);
});

test("energy shows only what Claude Code reports: the tighter allowance window, with its reset time, or nothing", () => {
  const OC = require("../web/office-core.js");
  const now = 1_000_000_000_000;
  const v = C.limitView({ five_hour: { used: 0.56, resets: now / 1000 + 7500, status: "allowed" }, seven_day: { used: 0.49, resets: now / 1000 + 86400 * 3 }, at: now / 1000 - 5 }, now);
  assert.equal(v.tight.key, "five_hour");
  assert.ok(Math.abs(v.tight.left - 0.44) < 1e-9);
  assert.equal(v.tight.resets, "2h 5m");
  assert.equal(v.rows[1].resets, "3d 0h");
  assert.equal(C.limitView(null, now), null);
  assert.equal(C.limitView({ five_hour: { used: null, resets: 0 } }, now).tight, null);   // reported but no number: no invented level
  assert.equal(C.fmtTokens(950), "950");
  assert.equal(C.fmtTokens(12345), "12k");
  assert.equal(C.fmtTokens(2_500_000), "2.5M");
});

test("an agent's usage: tokens, how full its context is, and whether the window size was reported", () => {
  const OC = require("../web/office-core.js");
  const a = C.usageView({ in: 4, out: 10, cache_read: 90000, cache_write: 10000, context: 100004, window: 0, cost: 0.2, model: "m" });
  assert.equal(a.windowKnown, false);
  assert.equal(a.window, 200000);
  assert.ok(a.fill > 0.49 && a.fill < 0.51);
  const b = C.usageView({ context: 100000, window: 1_000_000 });
  assert.equal(b.windowKnown, true);
  assert.ok(Math.abs(b.fill - 0.1) < 1e-9);
  assert.equal(C.usageView(null), null);
});

test("derive carries each agent's usage and the account limit", () => {
  const OC = require("../web/office-core.js");
  const st = { running: true, limits: { five_hour: { used: 0.2, resets: 0 } }, agents: [{ id: "main", engine: "claude", mode: "look", running: true, waiting: 0, seconds: 3, usage: { in: 1, out: 2, cache_read: 0, cache_write: 0, context: 3, window: 1000 } }] };
  const d = C.derive(st, [{ n: 1, kind: "you", agent: "main", text: "hi", at: 1 }], 10);
  assert.equal(d.agents[0].usage.out, 2);
  assert.ok(Math.abs(d.limit.tight.left - 0.8) < 1e-9);
});

test("spoken replies drop code and links; model files are recognised; the model prompt asks for a real file", () => {
  const OC = require("../web/office-core.js");
  const say = C.speakable("Done! See `x.js` and https://example.com now.\n```js\nsecret()\n```\nAll good.");
  assert.ok(!say.includes("secret") && !say.includes("http") && !say.includes("`"));
  assert.ok(say.includes("All good"));
  assert.equal(C.modelKind("models/Robot.GLB"), "glb");
  assert.equal(C.modelKind("notes.txt"), "");
  const p = C.modelPrompt("a small fox");
  assert.ok(p.includes("a small fox") && p.includes("models/"));
  assert.equal(C.modelIdeaFrom("Make a 3D model of a red robot"), "a red robot");
  assert.equal(C.modelIdeaFrom("please build me a 3-d model for a small bridge"), "a small bridge");
  assert.equal(C.modelIdeaFrom("explain this file"), "");
});

test("fingers: a pinch is read from the landmarks, and it does not flicker", () => {
  const lm = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5, z: 0 }));
  lm[0] = { x: 0.5, y: 0.9, z: 0 }; lm[9] = { x: 0.5, y: 0.5, z: 0 };            // palm length 0.4 of the picture height
  lm[4] = { x: 0.40, y: 0.30, z: 0 }; lm[8] = { x: 0.60, y: 0.30, z: 0 };       // fingers wide apart
  const open = C.handFromLandmarks(lm, 640, 480);
  assert.ok(open.ratio > 0.6, "open hand: " + open.ratio);
  assert.ok(Math.abs(open.nx - 0.5) < 1e-9 && Math.abs(open.ny - 0.3) < 1e-9);   // pointer = middle of the two tips
  lm[4] = { x: 0.49, y: 0.30, z: 0 }; lm[8] = { x: 0.51, y: 0.30, z: 0 };       // pinched
  const closed = C.handFromLandmarks(lm, 640, 480);
  assert.ok(closed.ratio < C.PINCH_DOWN, "pinched: " + closed.ratio);
  assert.equal(C.pinchStep(false, closed.ratio), true);
  assert.equal(C.pinchStep(true, 0.35), true);        // between the two limits it keeps its state
  assert.equal(C.pinchStep(false, 0.35), false);
  assert.equal(C.pinchStep(true, 0.5), false);
  assert.equal(C.handFromLandmarks(lm.slice(0, 5), 640, 480), null);
  assert.equal(C.handFromLandmarks(lm.map(() => ({ x: 0.5, y: 0.5, z: 0 })), 640, 480), null);   // all in one spot: no hand
});

test("fingers: the camera picture lines up with the screen", () => {
  const mid = C.coverMap(640, 480, 390, 780, 0.5, 0.5);
  assert.ok(Math.abs(mid.x - 195) < 1e-6 && Math.abs(mid.y - 390) < 1e-6);
  const left = C.coverMap(640, 480, 390, 780, 0, 0.5);                 // a tall phone crops the sides, so the picture's edge is off screen
  assert.ok(left.x < 0);
  const wide = C.coverMap(640, 480, 1280, 400, 0.5, 0);                // a wide window crops the top
  assert.ok(wide.y < 0);
});

test("poking: arm it by pulling back, press it by reaching the face, only once", () => {
  let st = C.pokeStep(false, 0.2);
  assert.deepEqual(st, { armed: true, fire: false });
  st = C.pokeStep(st.armed, 0.01); assert.equal(st.fire, false);       // not close enough yet
  st = C.pokeStep(st.armed, 0.002); assert.equal(st.fire, true); assert.equal(st.armed, false);
  assert.equal(C.pokeStep(st.armed, 0.001).fire, false);               // holding the finger there does nothing
  assert.equal(C.pokeStep(true, -0.2).fire, false);                    // a finger far behind the board is not a press
});

test("placing: things face you, stay in reach, and only numbers are kept", () => {
  assert.ok(Math.abs(C.faceAngles(0, 0, 1).yaw) < 1e-9);
  assert.ok(Math.abs(C.faceAngles(1, 0, 0).yaw - Math.PI / 2) < 1e-9);
  assert.ok(C.faceAngles(0, 5, 1).pitch >= -0.5 && C.faceAngles(0, -5, 1).pitch <= 0.5);
  const near = C.clampFromHead([0.01, 0, -0.01], [0, 0, 0]);
  assert.ok(Math.abs(Math.hypot(...near) - 0.5) < 1e-9);
  const far = C.clampFromHead([0, 0, -40], [0, 0, 0]);
  assert.ok(Math.abs(Math.hypot(...far) - 4.5) < 1e-9);
  assert.equal(C.clampScale(99), 2.6); assert.equal(C.clampScale(0.01), 0.4); assert.equal(C.clampScale(NaN), 1);
  const clean = C.sanitizeLayout({ near: true, items: { agents: { p: [1, 0, -2], s: 1.2, evil: "<script>" }, nope: { p: [1, 1, 1] }, log: { p: ["a", 0, 0] }, deck: { p: [0, 0, 1e9] } } }, ["agents", "log", "deck"]);
  assert.equal(clean.near, true);
  assert.deepEqual(Object.keys(clean.items), ["agents"]);
  assert.deepEqual(clean.items.agents, { p: [1, 0, -2], s: 1.2 });
  assert.deepEqual(C.sanitizeLayout("junk", ["agents"]), { near: false, items: {} });
});

test("the overnight company's agents show as working, finished or stopped, with their phase and a short result", () => {
  const status = { agents: [
    { id: "vp:design", engine: "company", mode: "Leadership", running: true, result: null, waiting: 0, seconds: 0, excerpt: "" },
    { id: "ceo:charter", engine: "company", mode: "Charter", running: false, result: "done", waiting: 0, seconds: 0, excerpt: "Wrote charter.md and decided the cause track" },
    { id: "qa:a11y", engine: "company", mode: "QA", running: false, result: "problem", waiting: 0, seconds: 0, excerpt: "usage limit" },
  ] };
  const d = C.derive(status, [], Date.now());
  const by = Object.fromEntries(d.agents.map((a) => [a.id, a]));
  assert.equal(by["vp:design"].state, "working");
  assert.equal(by["ceo:charter"].state, "done");
  assert.equal(by["ceo:charter"].label, "Finished");
  assert.equal(by["qa:a11y"].state, "problem");
  assert.equal(by["ceo:charter"].engine, "Company agent");
  assert.equal(by["ceo:charter"].engineKey, "company");
  assert.equal(by["ceo:charter"].phase, "Charter");
  assert.ok(by["ceo:charter"].line.startsWith("Wrote charter.md"));
  assert.equal(by["ceo:charter"].usage, null);   // no token numbers are invented for them
});
