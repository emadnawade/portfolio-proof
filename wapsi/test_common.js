// node test/test_common.js : query(), send() and limited() from lib/common.js, with fake req/res and no network
const zlib = require("zlib");
const { limited, send, query } = require("../lib/common.js");
let fail = 0;
const check = (c, name, extra) => { if (c) console.log("PASS", name); else { fail++; console.log("FAIL", name, extra ?? ""); } };
const fakeRes = () => {
  const r = { status: null, headers: null, body: null };
  r.writeHead = (s, h) => { r.status = s; r.headers = h; };
  r.end = (b) => { r.body = b; };
  return r;
};

// query: reads the search parameters of req.url
const q = query({ url: "/x?a=1&b=two" });
check(q.get("a") === "1", "query reads a=1", q.get("a"));
check(q.get("b") === "two", "query reads b=two", q.get("b"));

// send: status, no-store header and JSON body
const r1 = fakeRes();
send({ headers: {} }, r1, 200, { ok: true });
check(r1.status === 200, "send passes the status", r1.status);
check(r1.headers["Cache-Control"] === "no-store", "send sets Cache-Control: no-store", r1.headers["Cache-Control"]);
check(r1.headers["Content-Type"] === "application/json; charset=utf-8", "send sets a JSON content type", r1.headers["Content-Type"]);
check(JSON.parse(r1.body.toString()).ok === true, "send body is the JSON", r1.body.toString());
check(r1.headers["Content-Encoding"] === undefined, "small body without gzip request is not gzipped", r1.headers["Content-Encoding"]);

// send: a body over 1500 bytes is gzipped when the client accepts gzip
const big = { text: "x".repeat(3000) };
const r2 = fakeRes();
send({ headers: { "accept-encoding": "gzip" } }, r2, 200, big);
check(r2.headers["Content-Encoding"] === "gzip", "send gzips a large body when accept-encoding has gzip", r2.headers["Content-Encoding"]);
check(JSON.parse(zlib.gunzipSync(r2.body).toString()).text === big.text, "gzipped body unzips to the original JSON");

// limited: the call that goes over perMinute is the first one to return true
const fakeReq = () => ({ headers: {}, socket: { remoteAddress: "1.2.3.4" } });
const cases = [["test_common_limit_a", 3], ["test_common_limit_b", 5]];
for (const [bucket, perMinute] of cases) {
  const req = fakeReq();
  const results = [];
  for (let i = 0; i < perMinute + 1; i++) results.push(limited(req, bucket, perMinute));
  const earlier = results.slice(0, -1).every((x) => x === false);
  const last = results[results.length - 1];
  check(earlier && last === true, `limited allows ${perMinute} calls then blocks the next (${bucket})`, JSON.stringify(results));
}

process.exit(fail ? 1 : 0);
