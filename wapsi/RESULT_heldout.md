# Held-out test result, run 2026-11-29T21:43 UTC

Pass mark: PASSMARK.md. Engine files: config.js: as frozen; plan.js: CHANGED since the pass mark was written; check.js: CHANGED since the pass mark was written.

```
srtm: drainage line 80.0 km; passes 107 m from Chungthang at 77.0 km along it
srtm: checker accepts the drainage model: true
srtm camp       modelled 5 to 16 min, observed 18 | reached true | never late true | not uselessly early false | bracketed false
srtm camp10     modelled 7 to 22 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
srtm chungthang modelled 55 to 156 min, observed 143 | reached true | never late true | not uselessly early true | bracketed true
cop: drainage line 80.0 km; passes 96 m from Chungthang at 74.3 km along it
cop: checker accepts the drainage model: true
cop camp       modelled 6 to 17 min, observed 18 | reached true | never late true | not uselessly early false | bracketed false
cop camp10     modelled 7 to 23 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
cop chungthang modelled 50 to 141 min, observed 143 | reached true | never late true | not uselessly early true | bracketed false
OVERALL (criteria 1 to 3, camp at 7.12 km and Chungthang, both terrain models): FAIL
```

## What this means

Rerun after review fixes to walking and checking (flood physics unchanged): the numbers are identical to the first run,
kept in `RESULT_heldout_first.md`, and the verdict is still **FAIL**. See that file for the reading of the result. The test
used roughness 0.05 and 0.1 only; the 0.26 used by the Lahaul scenario has not been tested.
