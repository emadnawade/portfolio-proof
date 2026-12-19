# Pass mark: a relief brief for any valley (written 2026-12-08, before the code)

Test sector: South Lhonak lake (Sikkim) to Chungthang, built by `tools/make_relief.js --lake`, about 70 km square, lake area
167 hectares (round figure for the lake before October 2023).

* **S1.** It builds with both terrain models and the map, and the independent checker accepts the study.
* **S2.** The Chungthang point used in the earlier tests, a town wrecked in the 2023 flood, is refused by the site screen.

If S1 fails, no brief is written. S2 is a **sanity check on a flood already seen, not validation**: this engine has been run on
this flood before (it failed there for being too early near the lake). The result is recorded either way.
