// node test/heldout_link.js     K4 of PASSMARK_link_climb.md, on two valleys not used before. Run once. Needs internet.
const fs = require("fs"), path = require("path");
const E = path.join(__dirname, "..", "public", "app", "engine");
const Build = require(E + "/build.js"), Plan = require(E + "/plan.js"), C = require(E + "/config.js"), Link = require("../relief/link.js");
const OUT = path.join(__dirname, "RESULT_link_climb.md");
if (fs.existsSync(OUT)) { console.log("Already run: see RESULT_link_climb.md. Not run again."); process.exit(0); }
const VALLEYS = [["Harsil and Dharali", 31.04, 78.75], ["Rishiganga and Tapovan", 30.49, 79.70]];

async function get(url, headers) {
  for (let i = 0; ; i++) {
    try {
      const r = await fetch(url, { headers: { "User-Agent": "terrain-check/1.0", ...headers }, signal: AbortSignal.timeout(90000) });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return await r.arrayBuffer();
    } catch (e) { if (i >= 3) throw e; await new Promise((s) => setTimeout(s, 2000 * (i + 1))); }
  }
}

(async () => {
  const lines = [], say = (t) => { lines.push(t); console.log(t); };
  let seed = 23, pass = true;
  const rnd = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  for (const [name, lat, lon] of VALLEYS) {
    const area = await Build.build({
      lat, lon, tiles: 3, name, plan: Plan, config: C,
      fetchTile: (z, x, y) => get(`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${z}/${x}/${y}.png`),
      copRange: (t, s, e) => { const n = `Copernicus_DSM_COG_10_${t.slice(0, 3)}_00_${t.slice(3)}_00_DEM`; return get(`https://copernicus-dem-30m.s3.amazonaws.com/${n}/${n}.tif`, { Range: `bytes=${s}-${e}` }); }
    });
    if (!area.zc) { pass = false; say(`K4 ${name}: no second terrain model`); continue; }
    const [one, two] = [area.z, area.zc].map((z) => Link.terrain({ w: area.w, h: area.h, cell: area.cell, bounds: area.bounds, z: Plan.int16(z) }));
    const point = () => ({ x: 1 + rnd() * (area.w - 2), y: 1 + rnd() * (area.h - 2) });
    let pairs = 0, kept = 0, tries = 0;
    while (pairs < 100 && tries < 3000) {
      const p = point(), angle = rnd() * 2 * Math.PI, dist = (1000 + rnd() * 4000) / area.cell;
      const q = { x: p.x + dist * Math.cos(angle), y: p.y + dist * Math.sin(angle) };
      if (q.x < 1 || q.y < 1 || q.x > area.w - 2 || q.y > area.h - 2 || Link.sees(one, p, q)) continue;
      tries++;
      const best = Link.relays([one], p, q, 1, 6)[0];
      if (!best || best.up > Link.CIVIL) continue;
      pairs++;
      kept += Link.holds(two, p, q, best, Link.CIVIL);       // a link only gets better with height, so the ceiling decides
    }
    const share = pairs ? kept / pairs : 0;
    if (pairs < 100 || share < 0.8) pass = false;
    say(`K4 ${name}: ${kept} of ${pairs} positions worked on the other terrain model by 120 m (${(100 * share).toFixed(0)}%)`);
  }
  say(`K4: ${pass ? "PASS" : "FAIL"}`);
  fs.writeFileSync(OUT, `# K4 result, run ${new Date().toISOString().slice(0, 16)} UTC\n\nMarks: PASSMARK_link_climb.md.\n\n\`\`\`\n${lines.join("\n")}\n\`\`\`\n`);
})();
