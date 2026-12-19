# Result: walk check and weak-network fixes (2026-12-07)

Marks are in `PASSMARK_pocket.md`, written first and not changed. Run: `node test/test_pocket.js` (52 checks).

| Mark | Result |
|---|---|
| 1 Size | Pass. About 21 KB gzipped for both valleys (limit 60 KB; the full app's offline set is about 10.6 MB). |
| 2 Offline | Pass in desktop Chromium with the local server shut down and the network off: reload, route, simulated GPS walk, code. **Not tried on a phone.** |
| 3 Code | Pass. 17 characters. 100,000 round trips; 0 of 478,504 damaged codes accepted; other-pack codes rejected. |
| 4 Routes | Pass. 10 routes in Lahaul (all 21 flood-ground buildings), 12 in Kedarnath (39 of 66; 27 sit on cells counted as river). |
| 5 No countdown | Pass. |
| 6 Gate | Pass. |
| 7 Weak network | Pass against a simulated browser store and network; not measured on a real slow link. |

## Found on the way: a fault in the main engine (not fixed)

The flood depth is constant along each 500 m stretch of river and steps between stretches. Ground the engine calls safe
can therefore sit **below** the water modelled right beside it. On the harsher, roughest run, per terrain model:

| | safe cells touching water | more than 5 m below that water | of those, with mapped buildings |
|---|---|---|---|
| Lahaul | 1029 / 1196 | 58 / 57 | 0 |
| Kedarnath | 1187 / 1203 | 137 / 85 | 2 / 1 |

(SRTM / Copernicus.) The main app's deadline map and drawn routes use that definition of safe. The independent checker
shares it, so it does not catch this. The walk-check routes add a stricter rule (5 m above all model water within two
cells). Changing the engine changes every published number, so it needs its own pass mark first.

## Not shown

That anyone in either valley can or will use this; that the routes exist on the ground (they come from a 32 m grid and
some cut across ground with no mapped path); that GPS works in a deep valley; Hindi quality. Codes are not signed.
Not independently code-reviewed. **Not deployed.**
