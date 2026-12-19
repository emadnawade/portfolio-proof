# Pass mark: dynamic model with the lake's real volume (written 2026-12-07, before this run)

## Why there is a second mark

The first run of part B in `PASSMARK_dynamic.md` PASSED (`RESULT_dynamic_lhonak.md`), but it poured the peak flow for
hours: far more water than the lake held (about 50 million m³ released). That follows the old test's wording, "released
at once", which meant nothing to the old engine's volume and means a great deal to this one. The same flaw makes water
pile up in flat valleys. The first result is kept as it is, and read with this flaw.

## The change

The peak flow still starts at once, and stops when the lake's volume has gone: time = volume / peak.

| lake | smaller flood | larger flood | source |
|---|---|---|---|
| South Lhonak | 50 million m³ at 18,000 | 50 million m³ at 48,500 | Sattar et al. 2025, Science, abstract |
| Gepang Gath (Lahaul) | 17.54 million m³ (50%) at 3,100 | 35.08 million m³ (100%) at 9,700 | NRSC report, pp. 25 and 30 |
| Chorabari (Kedarnath) | 0.25 million m³ at 780 | 0.63 million m³ at 2,300 | Das et al. 2015, range of three terrain models |

## Mark

South Lhonak again, same checkpoints, roughness, terrain models and criteria as before: reached, never late and not
earlier than a third of the observed time, at the 7.12 km camp and at Chungthang. Run once.

## What is done with it, decided now

* These volume-limited floods replace the endless ones everywhere in the app. The endless floods are not added to
  anything, although the first rule said a pass would add them, because the lakes do not hold that water.
* If this run is **never late** at every checkpoint, the volume-limited floods are added to the walk routes and escape
  check as extra cases that can only remove routes or lower counts.
* If it is late anywhere, they are not added, and the replay says so.
