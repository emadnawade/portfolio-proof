# Pass mark: "valley-floor ground", a screen for floods and debris flows from ANY stream (written 2026-12-17, before the code)

**Why.** A research lab of four agents (landscape, field decisions, testability, sceptic) put one failed decision first: people
and vehicles kept overnight on a valley floor or debris fan (Sikkim 2023, Dharali 2025, Chasoti 2025). The existing screen only
covers floods from the one modelled lake, so side streams and cloudburst fans are a named blind spot.

**Rule, fixed now** (`relief/valley.js`). For every 30 m square, follow the drainage downhill to the first square with at least
0.5 km² draining into it, and take the height above that square. The square is *valley-floor ground* if that height is at most
**4 m** where the stream has under 5 km² above it, **8 m** for 5 to 50 km², **12 m** for 50 to 500 km², **15 m** for 500 km² or
more; then every square touching it is added. Both terrain models are used and either may flag. This is geometry only: no water
volume, no probability, no time.

**Not new.** Height above nearest drainage is a standard published method (Nobre et al. 2011). No claim of novelty.

**Events** (place found by name in the free Open-Meteo geocoder and OpenStreetMap, window of 4 tiles of about 35 km centred on
it, `tools/valley_check.js`). A place is *found* if a flagged square lies within 100 m of its map point.

1. Dharali, Uttarkashi: debris flood down Kheer Gad, 5 Aug 2025.
2. Chasoti, Kishtwar: cloudburst at the road-head, 14 Aug 2025.
3. Rambara, Kedarnath valley: destroyed, 16-17 Jun 2013 (existing bundled area).
4. Chungthang, Sikkim: wrecked in the 3-4 Oct 2023 flood.
5. Choglamsar, Leh: cloudburst, 6 Aug 2010.

* **V1 (finds).** At least **4 of the 5** places are found.
* **V2 (does not flag everything).** Over the five windows together, at most **20%** of all squares are flagged, and at least
  **80%** of mapped buildings that are flagged have unflagged ground within 500 m.

Both must pass for the layer to appear in the relief brief or the world. **Not tested, and said so:** that unflagged ground is
safe (it is not; nothing here says so), and that places that were never hit are left unflagged (no never-hit places with known
positions were found). A crash may be fixed and the run repeated; no setting above is changed after a result.

---
**Harness repair, 2026-12-17, before any result existed.** The first run stopped before measuring anything: the Open-Meteo
geocoder returned a different Dharali (Himachal Pradesh) and nothing for Chasoti or Chungthang. Places are now located with
OpenStreetMap's Nominatim, with the district named in the query, and OpenStreetMap spells Chasoti "Chositi" (either spelling
is accepted). The rule, the events and both marks above are unchanged.
