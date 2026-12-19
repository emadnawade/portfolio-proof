const test = require("node:test");
const assert = require("node:assert");
const S = require("../web/studio-core.js");
const I = require("../web/island-core.js");

const good = { kind: "restaurant", name: "Rasa Bakery", about: "A neighbourhood bakery that bakes sourdough every morning.", tone: ["warm", "calm"], depth: "three" };

test("a brief needs a name and a real sentence", () => {
  assert.throws(() => S.brief({ about: "A bakery that bakes bread" }), /name/i);
  assert.throws(() => S.brief({ name: "Rasa", about: "bakery" }), /sentence/i);
  const b = S.brief(good);
  assert.strictEqual(b.name, "Rasa Bakery");
  assert.deepStrictEqual(b.tone, ["warm", "calm"]);
});

test("the instruction names the client and keeps the honesty rules", () => {
  const p = S.prompt(good);
  assert.match(p, /CLIENT: Rasa Bakery/);
  assert.match(p, /Never invent facts/);
  assert.match(p, /PLACEHOLDERS\.md/);
  assert.match(p, /prefers-reduced-motion/);
  assert.match(p, /three\.js/);
  assert.ok(p.length <= S.MAX_PROMPT && S.MAX_PROMPT < 8000);
});

test("without 3D the instruction asks for no 3D library", () => {
  const p = S.prompt({ ...good, depth: "none" });
  assert.doesNotMatch(p, /cdn\.jsdelivr/);
  assert.match(p, /No 3D/);
});

test("unknown values fall back, long text is cut, and the result stays under the connector's limit", () => {
  const p = S.prompt({ ...good, kind: "nonsense", tone: ["loud", "bold"], depth: "x", extra: "x".repeat(5000), sections: Array.from({ length: 40 }, (_, i) => "Section " + i) });
  assert.ok(p.length <= S.MAX_PROMPT);
  assert.match(p, /TONE: bold/);
  assert.doesNotMatch(p, /Section 12/);
});

test("optional lines leave no blank gaps", () => {
  const lines = S.prompt(good).split(String.fromCharCode(10));
  const at = lines.findIndex((l) => l.startsWith("WHAT THEY DO:"));
  assert.ok(lines[at + 1].startsWith("KIND OF SITE"));
});

test("a spoken idea fills the form but sends nothing", () => {
  const f = S.fromIdea("a bakery in Pune called Rasa");
  assert.strictEqual(f.kind, "restaurant");
  assert.strictEqual(f.name, "Rasa");
  assert.match(f.about, /^A bakery in Pune/);
  assert.deepStrictEqual(S.fromIdea(""), {});
});

test("saying build a website opens the studio with the idea", () => {
  assert.deepStrictEqual(I.parse("build a website for a bakery"), { kind: "build", about: "A bakery" });
  assert.deepStrictEqual(I.parse("Create me a landing page"), { kind: "build", about: "" });
  assert.deepStrictEqual(I.parse("open studio"), { kind: "open", room: "studio" });
  assert.deepStrictEqual(I.parse("take me to the crew"), { kind: "open", room: "crew" });
});

test("the premium scroll motion option asks for hand-written effects, a reduced-motion switch-off and no library", () => {
  const p = S.prompt({ ...good, depth: "premium" });
  assert.match(p, /Aceternity UI/);
  assert.match(p, /prefers-reduced-motion/);
  assert.match(p, /no library/);
  assert.ok(p.length <= S.MAX_PROMPT);
});

/* Pass marks for the property-tower kind (set before it was run): the instruction asks for the whole flow in the reel
   (collection, then floor, then a camera flight into the home and a turn around the room), built with no outside models
   and no paid footage tool; it keeps the honesty rules (nothing is sold, priced or real); it works without 3D;
   it stays under the connector's limit even with long answers; and an idea about homes finds it, a bakery does not. */
test("the property tower asks for collection, floor and a flight into the room, honestly", () => {
  const tower = { kind: "property", name: "Alta Selva", about: "A tower of trees with sky villas and private pools above the mist.", tone: ["luxury", "calm"], depth: "tower" };
  const p = S.prompt(tower);
  assert.match(p, /picks a collection, then picks a floor/);
  assert.match(p, /camera flies/);
  assert.match(p, /turns slowly around the room/);
  assert.match(p, /simple boxes and procedural geometry/);
  assert.ok(/outside models/.test(p) && !/Higgsfield|video|footage/i.test(p));
  assert.match(p, /Do not claim anything is sold, available or priced/);
  assert.match(p, /plain list of the same homes/);
  assert.match(p, /prefers-reduced-motion/);
  assert.match(p, /Never invent facts/);
  assert.ok(p.length <= S.MAX_PROMPT && S.MAX_PROMPT < 8000);
  const long = S.prompt({ ...tower, about: "x ".repeat(400), sections: Array.from({ length: 12 }, () => "y".repeat(120)), name: "N".repeat(80) });
  assert.ok(long.length <= S.MAX_PROMPT, "long answers: " + long.length);
  assert.ok(S.KINDS.property.sections.length >= 5 && S.DEPTH.tower);
});

test("an idea about homes finds the tower, and other ideas are not pulled into it", () => {
  for (const idea of ["a penthouse tower called Alta Selva", "an apartment block in Pune named Rivera", "sky villas at a resort"]) {
    const f = S.fromIdea(idea);
    assert.strictEqual(f.kind, "property", idea); assert.strictEqual(f.depth, "tower", idea);
  }
  assert.strictEqual(S.fromIdea("a bakery in Pune called Rasa").kind, "restaurant");
  assert.strictEqual(S.fromIdea("a launch page for my saas app").kind, "product");
  assert.strictEqual(S.fromIdea("a portfolio for a freelance designer").depth, undefined);
});
