# Held-out test result, run 2026-11-29T21:16 UTC

Pass mark: PASSMARK.md. Engine files: config.js: as frozen; plan.js: as frozen; check.js: as frozen.

```
srtm: drainage line 80.0 km; passes 107 m from Chungthang at 77.0 km along it
srtm: checker accepts the drainage and path: true
srtm camp       modelled 5 to 16 min, observed 18 | reached true | never late true | not uselessly early false | bracketed false
srtm camp10     modelled 7 to 22 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
srtm chungthang modelled 55 to 156 min, observed 143 | reached true | never late true | not uselessly early true | bracketed true
cop: drainage line 80.0 km; passes 96 m from Chungthang at 74.3 km along it
cop: checker accepts the drainage and path: true
cop camp       modelled 6 to 17 min, observed 18 | reached true | never late true | not uselessly early false | bracketed false
cop camp10     modelled 7 to 23 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
cop chungthang modelled 50 to 141 min, observed 143 | reached true | never late true | not uselessly early true | bracketed false
OVERALL (criteria 1 to 3, camp at 7.12 km and Chungthang, both terrain models): FAIL
```

## What this means

**FAIL.** The engine is not shown to give arrival times near a lake that are close enough to be used.

* It was never late: at both checkpoints, on both terrain models, the earliest modelled arrival was before the reported one.
* At 7.12 km it was far too early: the whole modelled range (5 to 16 or 17 minutes) lay before the reported 18 minutes, and
  the earliest run was more than three times too early. The likely reason is that the scenario releases the peak flow all at
  once. **This was not changed or tuned.** It is a hypothesis to test on a different event.
* At Chungthang the range was 55 to 156 minutes (SRTM) and 50 to 141 (Copernicus) against 143 reported: bracketed on one
  model, short by about 2 minutes on the other.
* With the other published camp distance (10 km) the camp would have passed. 7.12 km was fixed as the one that counts
  before the run, so it does not change the result.
* Both reported times are approximate and come with no stated error.

Practical consequence for the app: for places within roughly 10 km of a lake, a time that says a warning is needed "before
the break" should be read as "very little time", not as a measured requirement.
