// node test/test_body.js : body() keeps a character that is split across two request chunks
const { body } = require("../lib/common.js");

const text = "واپسی वापसी";
const bytes = Buffer.from(JSON.stringify({ text }), "utf8");
const cut = bytes.indexOf(Buffer.from("و", "utf8")) + 1; // between the two bytes of the first such letter
// A plain generator, not a stream: a stream may join the two pieces before body() sees them.
const req = (async function* () { yield bytes.subarray(0, cut); yield bytes.subarray(cut); })();

body(req).then(
  (got) => {
    const good = got.text === text;
    console.log(good ? "PASS split character came back whole" : `FAIL expected ${JSON.stringify(text)}, got ${JSON.stringify(got.text)}`);
    process.exit(good ? 0 : 1);
  },
  (e) => { console.log("FAIL body() threw:", e.message); process.exit(1); },
);
