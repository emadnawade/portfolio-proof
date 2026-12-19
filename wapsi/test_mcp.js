// node test/test_mcp.js   (add "online" to also test the any-valley build and live conditions)
const { spawn } = require("child_process"), path = require("path");
const child = spawn("node", [path.join(__dirname, "..", "mcp.js")], { stdio: ["pipe", "pipe", "inherit"] });
let buffer = "", next = 1;
const waiting = new Map();
child.stdout.on("data", (d) => {
  buffer += d;
  let i;
  while ((i = buffer.indexOf("\n")) >= 0) { const m = JSON.parse(buffer.slice(0, i)); buffer = buffer.slice(i + 1); waiting.get(m.id)?.(m); }
});
const rpc = (method, params) => new Promise((res) => { const id = next++; waiting.set(id, res); child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n"); });
const tool = async (name, args) => { const r = await rpc("tools/call", { name, arguments: args }); return { data: JSON.parse(r.result.content[0].text), error: r.result.isError }; };
let pass = 0, fail = 0;
const ok = (c, name, extra) => { if (c) pass++; else { fail++; console.log("FAIL", name, extra ?? ""); } };

(async () => {
  const init = await rpc("initialize", { protocolVersion: "2024-11-05" });
  ok(init.result.serverInfo.name === "wapsi", "initialises");
  const list = await rpc("tools/list", {});
  ok(list.result.tools.length === 10, "ten tools", list.result.tools.length);
  const places = require("../public/app/bed/data/kedarnath.json").places, at = (n) => { const p = places.find((q) => q.n === n).p; return { name: n, lat: p[0], lon: p[1] }; };
  const ask = { area: "kedarnath", base: at("Sonprayag"), villages: [at("Gaurikund")] };
  const first = await tool("wapsi_relay_web", ask);
  ok(!first.error && !!first.data.next_test && first.data.radios_left.length === 0, "the relay agent asks for a first test", first.data.error);
  const t1 = first.data.next_test.report_as, second = await tool("wapsi_relay_web", { ...ask, tests: [{ from: t1.from, to: t1.to, heard: false }] });
  ok(!second.error && JSON.stringify(second.data.next_test?.report_as) !== JSON.stringify(t1), "told it was not heard, it asks for something else", second.data.error);
  ok((await tool("wapsi_relay_web", { ...ask, tests: [{ from: 0 }] })).error, "a half-given test is an error, not a guess");
  const areas = await tool("wapsi_areas", {});
  ok(areas.data.length === 2, "two areas");
  const study = await tool("wapsi_study", { area: "lahaul" });
  ok(!study.error && /^checked/.test(study.data.status), "lahaul study is checked", study.data.status || study.data.error);
  ok(study.data.places?.some((p) => p.name === "Sissu"), "Sissu is in the study");
  ok(/NOT A WARNING/.test(study.data.note) && /FAILED/.test(study.data.note), "every study carries the warning and the failed test");
  const spot = await tool("wapsi_spot", { area: "lahaul", lat: 32.47, lon: 77.128 });
  ok(!spot.error && (spot.data.water_can_arrive || spot.data.result), "a spot answers", JSON.stringify(spot.data).slice(0, 200));
  const outside = await tool("wapsi_spot", { area: "lahaul", lat: 10, lon: 10 });
  ok(outside.error, "a point outside the map is an error");
  const lake = await tool("wapsi_lake_record", {});
  ok(lake.data.series.length === 10, "ten years of lake record", lake.data.series?.length);
  const limits = await tool("wapsi_limits", {});
  ok(/FAIL/.test(limits.data.held_out_test), "limits include the failed test");
  const bad = await tool("wapsi_study", { area: "atlantis" });
  ok(bad.error, "unknown area is an error");
  const early = await tool("wapsi_spot", { area: "custom", lat: 1, lon: 1 });
  ok(early.error, "custom spot before building is an error");
  const beds = await tool("wapsi_bed_check", { area: "kedarnath", sites: [{ name: "Rambara", lat: require("../public/app/bed/data/kedarnath.json").places.find((p) => p.n === "Rambara").p[0], lon: require("../public/app/bed/data/kedarnath.json").places.find((p) => p.n === "Rambara").p[1] }, { name: "far", lat: 10, lon: 10 }, { name: "no position" }, { name: "too big", lat: 30.7, lon: 79.06, size_m: 500 }] });
  const said = beds.data.sites?.map((s) => s.result) || [];
  ok(!beds.error && /^NO BED/.test(said[0]) && /^OUTSIDE/.test(said[1]) && /^NOT CHECKED/.test(said[2]) && /^NOT CHECKED/.test(said[3]), "bed check refuses Rambara and answers nothing it cannot", said);
  ok(/safety certificate/.test(beds.data.note || ""), "bed check carries its limits");
  if (process.argv[2] === "online") {
    const t = Date.now();
    const any = await tool("wapsi_study_anywhere", { lat: -9.397, lon: -77.381, lake_hectares: 50, name: "Palcacocha, Peru" });
    console.log(`anywhere: ${((Date.now() - t) / 1000).toFixed(0)} s`, any.data.error || any.data.status, "| terrain models", any.data.terrain_models, "| notes", (any.data.area_notes || []).join(" ") || "none");
    for (const p of (any.data.places || []).slice(0, 5)) console.log("  ", p.name, p.mapped_buildings, "bld, water", p.water_from, "|", p.warning_needed.large_flood_ready_people, "| no way", p.no_way_out);
    ok(!any.error && /^checked/.test(any.data.status) && any.data.places.length > 0, "any-valley study works");
    const cond = await tool("wapsi_conditions", { area: "lahaul" });
    ok(cond.data.weather_daily && cond.data.earthquakes_30_days_300_km, "live conditions arrive", cond.data.weather_error || cond.data.earthquake_error);
  }
  console.log(`${pass} passed, ${fail} failed`);
  child.kill();
  process.exit(fail ? 1 : 0);
})();
