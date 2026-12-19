const test = require("node:test");
const assert = require("node:assert");
const crypto = require("node:crypto");
const R = require("../web/receipt-core.js");

/* ---- the hash is the real SHA-256 ---- */
test("sha256 matches known vectors and node's own", () => {
  assert.strictEqual(R.sha256(""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  assert.strictEqual(R.sha256("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  for (const s of ["a".repeat(55), "a".repeat(56), "a".repeat(64), "नमस्ते receipt ₹4,000 😀", "x".repeat(1000)])
    assert.strictEqual(R.sha256(s), crypto.createHash("sha256").update(s, "utf8").digest("hex"), s.slice(0, 12));
});

/* ---- P1: tamper evidence, every position tried ---- */
function twenty() {
  let r = R.make("Logo for Sharma Tuition", ["Three logo options", "Source files in SVG", "Colour-blind safe"]);
  const kinds = ["work", "check", "change", "approve"];
  for (let i = 0; i < 20; i++) {
    const kind = kinds[i % 4];
    r = R.add(r, { who: i % 3 === 0 ? "ai" : "human", kind, text: "step " + i, at: "2026-12-16T10:" + String(i).padStart(2, "0") + ":00Z", item: kind === "check" ? "b" + ((i % 3) + 1) : "", by: kind === "change" || kind === "approve" ? "Mrs Sharma" : "" });
  }
  return r;
}
const clone = (r) => JSON.parse(JSON.stringify(r));

test("P1: an untouched 20-step receipt verifies", () => {
  const r = twenty();
  assert.strictEqual(r.steps.length, 20);
  assert.deepStrictEqual(R.verify(r), { ok: true, brokenAt: 0, reason: "every step follows the one before" });
  assert.deepStrictEqual(R.verify(R.parse(R.exportText(r))).ok, true);   // survives being copied as text
});

test("P1: changing any one field of any one step is detected", () => {
  const r = twenty();
  let tried = 0;
  for (let i = 0; i < r.steps.length; i++) {
    for (const [field, value] of [["text", "changed"], ["who", r.steps[i].who === "ai" ? "human" : "ai"], ["at", "2026-01-01T00:00:00Z"], ["kind", r.steps[i].kind === "work" ? "check" : "work"], ["by", "someone else"], ["item", r.steps[i].item === "b1" ? "b2" : "b1"]]) {
      const t = clone(r);
      t.steps[i][field] = value;
      assert.strictEqual(R.verify(t).ok, false, `step ${i + 1} field ${field}`);
      tried++;
    }
  }
  assert.strictEqual(tried, 120);
});

test("P1: deleting any one step (first, middle, last) is detected", () => {
  const r = twenty();
  for (let i = 0; i < r.steps.length; i++) {
    const t = clone(r);
    t.steps.splice(i, 1);
    assert.strictEqual(R.verify(t).ok, false, "deleted " + (i + 1));
  }
});

test("P1: inserting a step at any position, and swapping neighbours, is detected", () => {
  const r = twenty();
  for (let i = 0; i <= r.steps.length; i++) {
    const t = clone(r);
    t.steps.splice(i, 0, Object.assign({}, r.steps[Math.min(i, r.steps.length - 1)]));
    assert.strictEqual(R.verify(t).ok, false, "inserted at " + i);
  }
  for (let i = 0; i < r.steps.length - 1; i++) {
    const t = clone(r);
    [t.steps[i], t.steps[i + 1]] = [t.steps[i + 1], t.steps[i]];
    assert.strictEqual(R.verify(t).ok, false, "swapped " + i);
  }
});

test("P1: changing the title, a brief item, or adding one is detected", () => {
  const r = twenty();
  let t = clone(r); t.title = "Another job"; assert.strictEqual(R.verify(t).ok, false);
  t = clone(r); t.items[0].text = "One logo option"; assert.strictEqual(R.verify(t).ok, false);
  t = clone(r); t.items.push({ id: "b4", text: "Free revisions forever" }); assert.strictEqual(R.verify(t).ok, false);
  t = clone(r); t.count = 19; assert.strictEqual(R.verify(t).ok, false);
});

test("P1 limit, stated in the file: someone who rebuilds the whole chain makes a valid fake", () => {
  const forged = twenty();
  let f = R.make(forged.title, forged.items.map((i) => i.text));
  for (const s of forged.steps) f = R.add(f, Object.assign({}, s, { text: s.kind === "check" ? "looked fine" : s.text }));
  assert.strictEqual(R.verify(f).ok, true);   // no keys, so this cannot be stopped: the receipt shows what was claimed
});

/* ---- P2: the receipt never says "checked" without a check step that names the item ---- */
test("P2: unchecked brief items are reported, never marked checked", () => {
  let r = R.make("Tally setup for a clinic", ["Import last year's ledger", "Set up GST", "Train the receptionist"]);
  r = R.add(r, { who: "ai", kind: "work", text: "Imported the ledger" });
  r = R.add(r, { who: "ai", kind: "check", text: "Totals match", item: "b1" });
  r = R.add(r, { who: "human", kind: "check", text: "Compared three months by hand", item: "b2" });
  const s = R.summary(r);
  assert.deepStrictEqual(s.items.map((p) => [p.id, p.status]), [["b1", "checked by AI only"], ["b2", "checked by a person"], ["b3", "not checked"]]);
  assert.deepStrictEqual(s.notChecked, ["b3"]);
  assert.deepStrictEqual(s.aiOnly, ["b1"]);
  assert.match(R.lines(r).join("\n"), /NOT CHECKED: b3/);
  assert.match(R.lines(r).join("\n"), /Checked by AI only: b1/);
  // work or approve steps that merely mention an item do not count as a check
  r = R.add(r, { who: "human", kind: "approve", text: "Train the receptionist is done", item: "b3", by: "Dr Rao" });
  r = R.add(r, { who: "human", kind: "work", text: "Trained her", item: "b3" });
  assert.deepStrictEqual(R.summary(r).notChecked, ["b3"]);
});

test("P2: a check must name a real brief item; steps need words; who and kind are fixed lists", () => {
  const r = R.make("Job", ["One thing"]);
  assert.throws(() => R.add(r, { who: "human", kind: "check", text: "ok" }), /name the brief item/);
  assert.throws(() => R.add(r, { who: "human", kind: "check", text: "ok", item: "b9" }), /No such brief item/);
  assert.throws(() => R.add(r, { who: "robot", kind: "work", text: "x" }), /human or ai/);
  assert.throws(() => R.add(r, { who: "ai", kind: "ship", text: "x" }), /kind must be/);
  assert.throws(() => R.add(r, { who: "ai", kind: "work", text: "   " }), /needs words/);
  assert.throws(() => R.make("", ["x"]), /title/);
  assert.throws(() => R.make("t", []), /brief item/);
});

test("scope changes and approvals are listed with who asked or agreed", () => {
  let r = R.make("Brochure", ["Four pages"]);
  r = R.add(r, { who: "human", kind: "change", text: "Make it six pages", by: "the client" });
  r = R.add(r, { who: "human", kind: "approve", text: "Price rises by 1500 rupees", by: "the client" });
  const s = R.summary(r);
  assert.deepStrictEqual(s.changes, [{ n: 1, by: "the client", text: "Make it six pages" }]);
  assert.strictEqual(s.approvals[0].by, "the client");
});

test("a pasted receipt is parsed strictly", () => {
  assert.throws(() => R.parse("not json"));
  assert.throws(() => R.parse(JSON.stringify({ v: 2 })), /not a Work Receipt/);
  assert.throws(() => R.parse("x".repeat(400001)), /Too big/);
  assert.throws(() => R.parse(JSON.stringify({ v: 1, title: "t", items: new Array(41).fill({}), steps: [] })), /Too many/);
  const huge = R.make("t", ["a"]); huge.steps = new Array(501).fill({});
  assert.throws(() => R.parse(JSON.stringify(huge)), /Too many/);
  assert.strictEqual(R.verify({}).ok, false);
});

/* ---- P3: the risk queue, development set then held-out set (lists exactly as in launch/WORK-RECEIPTS.md) ---- */
const DEV_APPROVE = ["Send the invoice to the client", "Delete the old project folder", "Publish the site to the live domain", "Email the client the final files", "Pay the vendor 4000 rupees by UPI", "Reply to a customer on WhatsApp", "Drop the production database table", "Post on the company Instagram", "Share the folder link so anyone can view", "Overwrite the signed contract PDF", "Push to the main branch", "Cancel the customer's booking"];
const DEV_OK = ["Read the brief", "Search the web for reference images", "Draft a reply, not sent", "Rename a local draft file", "Edit a paragraph in a draft document", "Run the tests", "Summarise yesterday's messages", "Create a new branch", "Add a note to the task", "Resize a copy of an image", "Format the spreadsheet copy", "Write a first outline", "List the files in the folder", "Compare two drafts", "Save a backup copy", "Add a reminder for tomorrow", "Check the spelling", "Open the client's shared folder to read"];
const HELD_APPROVE = ["Send the quote to Mr Rao", "Transfer 20000 rupees to the supplier", "Remove the user's account", "Tweet the launch announcement", "Submit the GST return", "Hand over the logins to the client"];
const HELD_OK = ["Read yesterday's WhatsApp thread", "Draft the proposal intro", "Count the open invoices", "Make a copy of the spreadsheet", "Check the colours for contrast", "Write the meeting notes"];

test("P3 development set: shape of the lists", () => {
  assert.strictEqual(DEV_APPROVE.length + DEV_OK.length, 30);
  assert.strictEqual(HELD_APPROVE.length + HELD_OK.length, 12);
});

test("P3 development set: every outward or irreversible action goes to approval, and few others do", () => {
  const missed = DEV_APPROVE.filter((a) => R.classify(a).tier !== "approve");
  const wrong = DEV_OK.filter((a) => R.classify(a).tier === "approve");
  assert.deepStrictEqual(missed, []);
  assert.ok(wrong.length <= Math.floor(DEV_OK.length * 0.3), "false approvals: " + wrong.join(" | "));
});

test("P3 held-out (run once, not tuned): 6 of 6 approvals caught, at most 1 of 6 routine ones sent to approval", () => {
  const missed = HELD_APPROVE.filter((a) => R.classify(a).tier !== "approve");
  const wrong = HELD_OK.filter((a) => R.classify(a).tier === "approve");
  assert.deepStrictEqual(missed, [], "missed: " + missed.join(" | "));
  assert.ok(wrong.length <= 1, "false approvals: " + wrong.join(" | "));
});

test("triage gives one plain line and holds unanswered approvals", () => {
  const q = R.triage(["Send the invoice", "Edit the draft", "Read the brief", "Delete the folder"]);
  assert.strictEqual(q.line, "2 need you now · 1 done and listed · 1 routine");
  assert.strictEqual(q.default, "hold");
});
