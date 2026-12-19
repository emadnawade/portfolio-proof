// node test/test_world.js     the rehearsal world's maths: matrices, picking the ground under a click, the mesh, the sun, line simplifying.
// Exact answers: each check has a known result worked out from the definition, not from the code.
const path = require("path");
const W = require(path.join(__dirname, "..", "relief", "world.js")), { M } = W;
let passed = 0, failed = 0;
const ok = (name, cond, extra) => { if (cond) passed++; else failed++; console.log(`${cond ? "PASS" : "FAIL"} ${name}${cond ? "" : " " + (extra ?? "")}`); };
let seed = 11;
const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;

// matrices: m times its inverse is the identity
let worst = 0;
for (let i = 0; i < 200; i++) {
  const eye = [rnd() * 9e4, 500 + rnd() * 5e3, rnd() * 9e4], at = [rnd() * 9e4, rnd() * 4e3, rnd() * 9e4];
  const vp = M.mul(M.perspective((30 + rnd() * 60) * Math.PI / 180, 0.5 + rnd() * 1.5, 1 + rnd() * 50, 2e5), M.lookAt(eye, at, [0, 1, 0])), inv = M.invert(vp), id = M.mul(vp, inv);
  for (let k = 0; k < 16; k++) worst = Math.max(worst, Math.abs(id[k] - (k % 5 === 0 ? 1 : 0)));
}
ok(`a view-projection matrix times its inverse is the identity (worst error ${worst.toExponential(1)})`, worst < 1e-6);
ok("a matrix with no inverse says so", M.invert(new Float64Array(16)) === null);

// a screen position and a camera give a ray that passes through the point that was projected
let miss = 0;
for (let i = 0; i < 300; i++) {
  const eye = [rnd() * 6e4, 2000 + rnd() * 3e3, rnd() * 6e4], P = [eye[0] + (rnd() - 0.5) * 2e4, rnd() * 3e3, eye[2] - 3e3 - rnd() * 2e4];
  const vp = M.mul(M.perspective(55 * Math.PI / 180, 1.6, 5, 2e5), M.lookAt(eye, [eye[0], eye[1] - 800, eye[2] - 8e3], [0, 1, 0])), q = M.apply(vp, P);
  if (q[3] <= 0 || Math.abs(q[0] / q[3]) > 1 || Math.abs(q[1] / q[3]) > 1) continue;
  const r = W.rayAt(M.invert(vp), q[0] / q[3], q[1] / q[3]), v = [P[0] - r.o[0], P[1] - r.o[1], P[2] - r.o[2]], along = v[0] * r.d[0] + v[1] * r.d[1] + v[2] * r.d[2];
  miss = Math.max(miss, Math.hypot(v[0] - r.d[0] * along, v[1] - r.d[1] * along, v[2] - r.d[2] * along));
}
ok(`unprojecting a projected point gives a ray through it (worst miss ${miss.toFixed(4)} m)`, miss < 0.05);

// heights: a tilted plane is reproduced exactly at square centres and linearly between
const make = (w, h, f) => { const z = new Int16Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) z[y * w + x] = f(x, y); return { w, h, cell: 30, z, top: Math.max(...z) }; };
const plane = make(40, 30, (x, y) => 1000 + 4 * x + 2 * y);
ok("height at a square's centre is that square's height", W.heightAt(plane, 10.5 * 30, 7.5 * 30) === 1000 + 40 + 14);
ok("height half way between two centres is the mean", Math.abs(W.heightAt(plane, 11 * 30, 7.5 * 30) - (1000 + 4 * 10.5 + 14 + 0)) < 1e-9 + 0);
ok("height outside the map is the nearest edge's", W.heightAt(plane, -500, -500) === 1000);

// picking: straight down lands on the spot; and a slanting ray from a camera lands where it was aimed on smooth hills
ok("a ray straight down hits the ground under it", (() => { const p = W.pick(plane, [300, 9000, 400], [0, -1, 0]); return p && Math.abs(p.X - 300) < 1e-6 && Math.abs(p.Y - W.heightAt(plane, 300, 400)) < 1e-6; })());
ok("a ray that points away from the ground finds none", W.pick(plane, [300, 9000, 400], [0, 1, 0]) === null);
ok("a ray that passes beside the map finds none", W.pick(plane, [-9000, 3000, 400], [0, -0.3, 0.01]) === null);
const hills = make(300, 300, (x, y) => Math.round(3000 + 400 * Math.sin(x / 31) * Math.cos(y / 27) + 150 * Math.sin((x + y) / 11)));
let off = 0, tried = 0;
for (let i = 0; i < 300; i++) {
  const X = 500 + rnd() * 8000, Z = 500 + rnd() * 8000, Y = W.heightAt(hills, X, Z), a = rnd() * 2 * Math.PI, el = (35 + rnd() * 50) * Math.PI / 180;
  const eye = [X + Math.cos(a) * Math.cos(el) * 3000, Y + Math.sin(el) * 3000, Z + Math.sin(a) * Math.cos(el) * 3000], d = [X - eye[0], Y - eye[1], Z - eye[2]], l = Math.hypot(...d);
  // a hill between the camera and the target would be hit first, and that is right: count only clear lines
  let clear = true;
  for (let s = 10; s < l - 10; s += 10) { const p = [eye[0] + (d[0] / l) * s, eye[1] + (d[1] / l) * s, eye[2] + (d[2] / l) * s]; if (p[1] < W.heightAt(hills, p[0], p[2])) { clear = false; break; } }
  if (!clear) continue;
  const hit = W.pick(hills, eye, d.map((v) => v / l));
  tried++; off = hit ? Math.max(off, Math.hypot(hit.X - X, hit.Z - Z, hit.Y - Y)) : Infinity;
}
ok(`a slanting ray lands on the point it was aimed at (${tried} clear lines, worst miss ${off.toFixed ? off.toFixed(3) : off} m)`, tried > 100 && off < 1.5);

// the mesh
const mh = W.mesh(hills, 7), vertices = mh.nx * mh.ny;
ok("mesh covers the whole map: first vertex at the first square's centre, last at the last square's", mh.data[0] === 15 && mh.data[2] === 15 && mh.data[(vertices - 1) * 6] === 299.5 * 30 && mh.data[(vertices - 1) * 6 + 2] === 299.5 * 30);
ok("mesh has two triangles per quad and every index is a vertex", mh.index.length === (mh.nx - 1) * (mh.ny - 1) * 6 && mh.index.every((v) => v < vertices));
ok("mesh heights are the terrain's and normals have length 1 and point up", (() => {
  for (let k = 0; k < vertices; k += 37) {
    const x = Math.round(mh.data[k * 6] / 30 - 0.5), y = Math.round(mh.data[k * 6 + 2] / 30 - 0.5), n = Math.hypot(mh.data[k * 6 + 3], mh.data[k * 6 + 4], mh.data[k * 6 + 5]);
    if (mh.data[k * 6 + 1] !== hills.z[y * hills.w + x] || Math.abs(n - 1) > 1e-5 || mh.data[k * 6 + 4] <= 0) return false;
  }
  return true;
})());
const flatMesh = W.mesh(make(9, 9, () => 500), 2);
ok("flat ground has normals straight up", flatMesh.data.every((v, i) => i % 6 < 3 || (i % 6 === 4 ? Math.abs(v - 1) < 1e-6 : Math.abs(v) < 1e-6)));
const slope = W.mesh(make(9, 9, (x) => 100 * x), 1), cx = (4 * 6);
ok("a slope rising to the east has a normal leaning west, by the right angle", (() => { const k = (4 * 9 + 4) * 6; return Math.abs(slope.data[k + 3] - (-100 / 30) / Math.hypot(100 / 30, 1)) < 1e-5; })());

// the sun
const noon = W.sun(12), dawn = W.sun(6), dusk = W.sun(18);
ok("the sun is east at 6, south and high at noon, west at 18, always a unit direction", dawn[0] > 0.9 && noon[2] > 0.3 && noon[1] > 0.9 && Math.abs(noon[0]) < 1e-9 && dusk[0] < -0.9 && [noon, dawn, dusk].every((s) => Math.abs(Math.hypot(...s) - 1) < 1e-9));

// simplifying a line
ok("points on a straight line reduce to the two ends", W.simplify([[0, 0], [1, 1], [2, 2], [3, 3], [10, 10]], 0.1).length === 2);
ok("a corner is kept", W.simplify([[0, 0], [5, 0], [5, 5]], 0.5).length === 3);
let dev = 0;
for (let n = 0; n < 50; n++) {
  const pts = [[0, 0]]; for (let i = 1; i < 60; i++) pts.push([pts[i - 1][0] + 1 + rnd() * 3, pts[i - 1][1] + (rnd() - 0.5) * 6]);
  const keep = W.simplify(pts, 1.5);
  for (const p of pts) { let best = Infinity; for (let i = 1; i < keep.length; i++) { const [a, b] = [keep[i - 1], keep[i]], dx = b[0] - a[0], dy = b[1] - a[1], k = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy))); best = Math.min(best, Math.hypot(p[0] - a[0] - k * dx, p[1] - a[1] - k * dy)); } dev = Math.max(dev, best); }
}
ok(`no removed point is more than the limit from the simplified line (worst ${dev.toFixed(2)} for a limit of 1.5)`, dev <= 1.5 + 1e-9);

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
