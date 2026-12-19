const test = require("node:test");
const assert = require("node:assert");
const C = require("../web/island-core.js");

test("opening a room by voice", () => {
  assert.deepStrictEqual(C.parse("Open money"), { kind: "open", room: "money" });
  assert.deepStrictEqual(C.parse("go to the workshop"), { kind: "open", room: "work" });
  assert.deepStrictEqual(C.parse("show me my invoices"), { kind: "open", room: "money" });
  assert.deepStrictEqual(C.parse("farm"), { kind: "open", room: "farm" });
  assert.deepStrictEqual(C.parse("take me to ideas."), { kind: "open", room: "brain" });
});

test("a chatty sentence that only mentions a room is just shown", () => {
  const r = C.parse("I should check the money situation with my accountant tomorrow");
  assert.strictEqual(r.kind, "say");
  assert.match(r.text, /accountant/);
});

test("adding a task keeps the person's own words and asks for a yes", () => {
  assert.deepStrictEqual(C.parse("add task buy printer paper"), { kind: "task", title: "Buy printer paper" });
  assert.deepStrictEqual(C.parse("Remind me to call Asha on Friday."), { kind: "task", title: "Call Asha on Friday" });
  assert.deepStrictEqual(C.parse("add send the invoice to my list"), { kind: "task", title: "Send the invoice" });
  assert.strictEqual(C.parse("add task").kind, "say");
});

test("yes, no, close and time of day", () => {
  assert.strictEqual(C.parse("Yes").kind, "yes");
  assert.strictEqual(C.parse("never mind").kind, "no");
  assert.strictEqual(C.parse("go back").kind, "close");
  assert.deepStrictEqual(C.parse("make it night"), { kind: "time", hour: 22 });
  assert.deepStrictEqual(C.parse("real time"), { kind: "time", hour: null });
  assert.strictEqual(C.parse("").kind, "say");
});

test("today's items become counts per room", () => {
  const n = C.summarise([{ kind: "task" }, { kind: "money" }, { kind: "client" }, { kind: "meeting" }, { kind: "test" }, { kind: "reply" }]);
  assert.deepStrictEqual(n, { today: 6, brain: 1, money: 1, work: 2 });
  assert.deepStrictEqual(C.summarise(null), { today: 0, brain: 0, money: 0, work: 0 });
  assert.strictEqual(C.countText("today", 0), "Nothing needs you");
  assert.strictEqual(C.countText("money", 3), "3 waiting");
  assert.strictEqual(C.countText("farm", undefined), "");
});

test("parts of the day", () => {
  assert.strictEqual(C.dayPart(3), "Night");
  assert.strictEqual(C.dayPart(9), "Morning");
  assert.strictEqual(C.dayPart(18.8), "Dusk");
});
