# Dynamic flood model: result (2026-12-07)

**Verdict: the solver passes its exact-answer tests, but the model FAILED against a real flood. It feeds no route, no
escape count and no advice.** It is shown only as a replay (`public/app/sim/`) with the failure written on it. Not deployed.

Marks: `PASSMARK_dynamic.md` (before any code) and `PASSMARK_dynamic_volume.md` (before the second run).

## A. Exact answers (`test_dynamic.js`, 12 checks, all pass)

| mark | limit | result |
|---|---|---|
| still water stays still | below 1e-8 m/s | 2.7e-14 m/s |
| no water made or lost | 1 part in 1e6 | 1.8e-15 |
| dam break, dry and wet bed | mean depth error 5% | 1.28% and 0.86% |
| uniform flow, slopes 0.01 / 0.1 / 0.3 | 10% | depth within 6.4%, speed within 5.4% |
| x and y give the same answer | 1e-9 m | pass |

**Not within the letter of the mark:** the first, first-order version failed uniform flow on a steep slope (5.24 against
6.61 m/s). One coding error was fixed first; the scheme was then made second order. The mark allowed fixing "plain coding
errors", and a change of scheme is more than that.

## B. South Lhonak 2023 (event already seen, so not validation)

| run | 7.12 km camp (observed about 18 min) | Chungthang (observed about 143 min) | verdict |
|---|---|---|---|
| peak flow poured without end (`RESULT_dynamic_lhonak.md`) | 11 to 26 min | 123 to 224 min | pass |
| stops when the lake's 50 million m³ has gone (`RESULT_dynamic_lhonak_volume.md`) | 11 to 26 min | 169 to 268 min | **FAIL: late** |

The pass is not real: it used far more water than the lake held. The second mark was written after seeing that.
One attempted second run was made with the code unchanged (an editing script had failed); it reproduced the first
numbers, was noticed, and the change was then applied and run.

Why it is late far downstream is not known. Sediment bulking and 30 m terrain are guesses that were not tested.

## C. Report only

`node tools/compare_dynamic.js`, 8 floods per valley, volume-limited, 3 hours, water means 0.3 m or more.

| | Lahaul | Kedarnath |
|---|---|---|
| buildings flooded: old model / dynamic | 21 / 61 | 66 / 63 (17 of them not in the old) |
| cells the old model keeps dry that the dynamic one floods (with buildings) | 626 (29) | 333 (11) |
| walk-route end points the dynamic model floods | 9 of 10 | 1 of 12 |

Sissu: 22 to 36 min and 4.9 to 18.2 m deep. NRSC publishes 21 min and 21.5 m.

### Against NRSC's flood map (Lahaul, Figure 33, full release)

The map was placed by hand from its coordinate ticks, so treat this as approximate. It compares one model with another,
not with anything that happened.

| of 222 buildings on the map, NRSC floods 8 | found | extra |
|---|---|---|
| old shortcut model | 8 | 13 |
| dynamic model | 8 | 53 |

So near Sissu the new model is **worse** than the old one.

**Walk routes:** none of the 10 end points reads as inside NRSC's flood, but nine are within 31 m of its edge (the tenth,
109 m). One map pixel is about 4.6 m, so this cannot say how much margin any end really has. Because of it the walk card
now says not to stop at B and to keep climbing.

## Later the same day

A repaired version (`engine/river.js`) was tried on an unseen flood and was also late: `RESULT_river_summary.md`.

## D. What was done with it

* Added to routes and escape counts: nothing, because the run with the real volume was late.
* Replay page: works with no network after one online visit (desktop browser). No real phone was tried.
* Not independently reviewed. No flood scientist or local person has seen it.
* Nothing here is new: 2D shallow-water flood models (HEC-RAS and others) are standard tools.
