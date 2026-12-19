// node test/test_assist.js  : the briefing in both languages, and the rule that a model can only choose lines
const A = require("../public/app/assist.js"), llm = require("../lib/llm.js");
let pass = 0, fail = 0;
const ok = (c, name, extra) => { if (c) pass++; else { fail++; console.log("FAIL", name, extra ?? ""); } };
const mins = (s) => (s < 60 ? "under 1 min" : `${Math.floor(s / 60)} min`);
const budget = (v) => (v === null ? "not worked out" : v === Infinity ? "not reached by the water" : v === -Infinity ? "no walking way out" : v < 0 ? `${mins(Math.ceil(-v / 60) * 60)} BEFORE the break` : `within ${mins(v)}`);
const village = (name, worst, arrive = 660) => ({ name, buildings: 13, unrouted: 1, noway: 2, arrive, worst, ready: 50, small: 840 });
const info = { areaName: "Test valley", input: { qLow: 3100, qHigh: 9700, reactS: { ready: 300, harsh: 900 } }, mins, budget, notes: [], cut: [{ name: "Upper", has: false }, { name: "Lower", has: true }],
  villages: [village("Calm", 600), village("Sissu", -900)] };

const en = A.linesEnglish(info), hi = A.linesHindi(info);
ok(en.length === hi.length, "both languages have the same number of lines", `${en.length} ${hi.length}`);
ok(/NOT A WARNING/.test(en[0]) && /failed/i.test(en[2]) && /112/.test(en[3]), "the caveats come first");
ok(en.findIndex((l) => l.startsWith("Sissu")) < en.findIndex((l) => l.startsWith("Calm")), "the place with the least time is listed first");
ok(en.findIndex((l) => l.startsWith("Sissu")) === hi.findIndex((l) => l.startsWith("Sissu")), "a line number means the same place in both languages");
ok(/15 min BEFORE the break/.test(A.facts(info)) && /15 मिनट पहले/.test(A.factsHindi(info)), "the same numbers in both");
ok(/Upper/.test(en.at(-1)) && !/Lower/.test(en.at(-1)), "the lost road is listed");

const missing = { ...info, mapMissing: true, villages: [], cut: [], notes: ["MAP DATA MISSING: nothing loaded."] };
const m = A.facts(missing);
ok(/UNKNOWN who is in the flood zone/.test(m) && /UNKNOWN which roads/.test(m) && !/No mapped building|No named place/.test(m), "missing map data is reported as unknown, never as nobody at risk", m);
ok(/अज्ञात/.test(A.factsHindi(missing)) && /MAP DATA MISSING/.test(m), "also in Hindi, with the data note");

const many = { ...info, villages: Array.from({ length: 60 }, (_, i) => village("Place " + i, i * 60)), cut: Array.from({ length: 120 }, (_, i) => ({ name: "Hamlet number " + i, has: false })) };
const big = A.linesEnglish(many);
ok(big.length <= 60 && big.every((l) => l.length <= 900) && big.join("").length <= 12000, "a very large valley still fits the server's limits", `${big.length} lines, ${big.join("").length} chars`);
ok(/failed/.test(big.join("\n")) && big.some((l) => l.startsWith("Place 0:")) && /40 more places/.test(big.join("\n")), "and keeps the caveats and the tightest places");
ok(llm.validate({ lines: big, question: "which?" }), "the server accepts it");

ok(JSON.stringify(A.choose([3, 3, 1, 999, -1, "2", 0, 4, 5], en)) === JSON.stringify([en[3], en[1], en[0], en[4]]), "only valid line numbers are used, at most four");
ok(A.choose("Everything is fine", en).length === 0 && A.choose(undefined, en).length === 0, "text from a model is never shown");
ok(llm.parseChoice("Sure! The answer is [2, 5].", 10).join() === "2,5" && llm.parseChoice("Evacuation is not needed.", 10).length === 0 && llm.parseChoice("[1, 2, 50]", 10).join() === "1,2", "the server reduces any reply to line numbers");
ok(!llm.validate({ lines: ["a", "b", "c"], question: "x".repeat(301) }) && !llm.validate({ facts: "old style", question: "q" }) && !llm.validate({ lines: Array(61).fill("a"), question: "q" }), "oversized or old-style requests are refused");
console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
