# Pass marks: dynamic flood model (written 2026-12-07, before any code)

## The new hypothesis

Replace the rating-curve shortcut by solving the 2D shallow-water equations on the terrain (finite volumes, HLL fluxes,
hydrostatic reconstruction, Manning friction). It has no per-stretch depth, so it cannot have that fault, and no assumed
front speed. It runs NEXT TO the old engine; the old results and pass marks stay as they are.

## A. Does the solver solve the equations? (exact answers)

1. **Still water stays still** over rough ground with dry islands: fastest cell below 1e-8 m/s after 1,000 steps.
2. **No water made or lost:** inflow = stored + left the map, to within 1 part in 1,000,000.
3. **Dam break**, flat frictionless bed, dry and wet downstream: mean depth error at most 5% of the exact solution
   (about 200 cells along the channel).
4. **Uniform flow** down slopes of 0.01, 0.1 and 0.3 with friction: depth and speed within 10% of Manning's exact values.
5. **No favoured direction:** the same dam break run along x and along y agrees to 1e-9 m.

## B. The real flood (South Lhonak, 3 October 2023)

Same event, checkpoints, observations and criteria as `PASSMARK.md`, and the **same inputs as the first test, which the
old engine failed**: 18,000 and 48,500 m³/s released at once, roughness 0.05 and 0.1, both terrain models. "Arrived" means
at least 0.5 m of water. Terrain pits are filled first, as the old engine does.

Pass: reached, never late and not earlier than a third of the observed time, at the 7.12 km camp and at Chungthang, on
both terrain models. Run once; nothing is adjusted afterwards. **This event has been seen before, so a pass is not
validation.** It only shows the new model does or does not do better on it.

## C. Report only (no pass or fail)

Travel time and depth at Sissu beside NRSC's published model; where the old engine says "safe" and this one puts water.

## D. What is done with it, decided now

* If any of A fails after fixing plain coding errors, the model is not shown to anyone.
* The replay screen is shown only with the result of B written on it, pass or fail.
* If A passes and B is **never late** at any checkpoint, its floods are added to the escape check and walk routes as
  extra cases. Extra cases can only remove routes or lower counts. If B is late anywhere, they are not added.
* Nothing is deployed.
