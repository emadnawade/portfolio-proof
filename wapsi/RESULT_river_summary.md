# The unseen flood (Lugge Tsho, Bhutan, 1994): what the run shows (2026-12-07)

Mark: `PASSMARK_lugge.md`. Raw output, left as it was written: `RESULT_river_lugge.md`. Frozen files: `FREEZE_lugge.md`
(hashes unchanged after the run).

## My error in the test

The engine traces a river for at most 80 km (`maxPathKm`). Punakha Dzong is 97 km down this one. The test script did not
check that the line got there, so **both checkpoints were measured too far upstream** (the line stopped 12.9 km short).
The run is therefore not the test the mark described.

## Dynamic model: FAIL, and the error does not change it

It was already late short of the real points, and water reaches farther points later.

| real point (km down the line) | observed | modelled earliest |
|---|---|---|
| 20 km above Punakha (77 km) | 240 min | at least 252 (what it showed at 58.6 km) |
| Punakha Dzong (97 km) | 315 min | at least 352 (what it showed at 78.6 km) |

So the repairs that made it pass on South Lhonak did not carry over to a flood they were not built on. As decided
beforehand: **it feeds no route, count or bed check, and no further change is tried on this flood.**

## Old engine: meets every mark once the line is long enough (after the fact)

Computed after seeing the run, with the same inputs and the line traced to 130 km (passing 340 m from the dzong). **Not
counted as a planned pass.** The settings file was not changed.

| point | SRTM | Copernicus | observed |
|---|---|---|---|
| 20 km above Punakha | 133 to 379 min | 139 to 393 min | 240 |
| Punakha Dzong | 169 to 482 min | 175 to 496 min | 315 |

Reached, never late, not uselessly early and bracketed at both points on both terrain models. The ranges are very wide
(about three times from earliest to latest). Its first test, on South Lhonak, failed for being far too early near the lake.

The 80 km limit does not affect the app's own valleys, whose maps are only a few tens of kilometres across.

## What this does not show

Two arrival times for one flood, one from seismometers and one from eyewitnesses, with no published uncertainty. Nothing
about depth, extent or walking.
