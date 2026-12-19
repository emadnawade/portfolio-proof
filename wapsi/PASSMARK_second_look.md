# Second look at the South Lhonak 2023 test (written 2026-12-03, before running)

This is NOT a fresh held-out test. The same event already failed once (RESULT_heldout.md, kept unchanged) and I know why it failed:
at the 7.12 km camp the earliest modelled arrival was 5 to 6 minutes against 18 observed, below the one-third limit.

Single change, chosen for a reason that does not come from this event: channel roughness 0.1 and 0.26 instead of 0.05 and 0.1.
Source of the reason: NRSC/ISRO's risk assessment of Gepang Gath lake (the same source Wapsi's Lahaul scenario already uses),
which says 0.26 is right for this kind of steep boulder channel and that 0.05 gives about twice the real top speed.
No other value will be tried. Peak flows (18,000 and 48,500 m3/s), the front speed factors (1.0, 1.5), checkpoints, terrain and the
four criteria are exactly those in PASSMARK.md. Engine code is not touched; only the roughness list passed in.

Overall PASS needs criteria 1 to 3 at the 7.12 km camp and Chungthang on both terrain models, as before.

What a pass would NOT show: it was chosen after seeing this event fail, on the same event, one event, two points.
It would only show the earlier failure was explained by roughness. Nothing here proves the model for other valleys.
Whatever happens, both results are kept and the live app defaults are not changed without the owner's decision.
