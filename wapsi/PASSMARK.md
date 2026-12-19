# Held-out test: South Lhonak lake outburst, Sikkim, 3 October 2023

Written **before** the test was run, and before I had the event's peak flow or the coordinates of the checkpoints.

## What is frozen
Engine settings and code as they were when this file was written:

| file | sha256 |
|---|---|
| public/app/engine/config.js | 265612eab335e223d6a85c3c23f626054615cec95371c5c9b9f49062cde323db |
| public/app/engine/plan.js | b54064b1278da8230b29c78e8d057e881af9ef0f7e30914e7a5e9552e080cd2b |
| public/app/engine/check.js | c055119f9b0043766c3f4c2a6a37a157c1475f551759e77cd3ee1c571577d651 |

Roughness 0.05 and 0.1, front speed factor 1.0 and 1.5: the generic values, not tuned to this event.
Peak flow: taken from the published reconstruction of the event, not chosen by me.
Terrain: both models (SRTM-based and Copernicus GLO-30), elevation level 12 as in the app.

## What I already knew (so this is not a blind test)
From the research step: observed arrival of about 18 minutes at a border-police camp 7.12 km downstream and about 2 hours 18
minutes at Chungthang, 67.5 km downstream. The engine settings above were fixed before I saw those numbers.

## Inputs, added after the pass mark above and below was written but still before any run

From the published reconstruction (https://eprints.whiterose.ac.uk/id/eprint/224098/), fetched by a research step:

* Lake: 27°54′20″N, 88°10′20″E. Moraine collapse 22:12:20 IST.
* Peak flow below the lake: 48,500 m³/s for about 3 minutes, then a broader hump of about 18,000 m³/s. I use 18,000 for
  the kinder case and 48,500 for the harsher case. No other values will be tried to obtain a pass.
* Checkpoints: the camp is given as 7.12 km (text) and also as 10 km (figure caption) with no coordinates, so it is taken
  as the point that far along the modelled drainage line, and **both** distances are reported; the 7.12 km one counts.
  Chungthang is 27°36′16″N, 88°38′44″E.
* Observed: camp about 22:30 (**18 minutes**; the paper calibrated its model to this), Chungthang reported about 00:35
  (**143 minutes**). Neither has a stated uncertainty. (My first note said 2 h 18 for Chungthang; that was the paper's model
  value, not the report. Corrected here before running.)
* "Reached" for the camp is automatic, because the point is on the drainage line, so it counts only for Chungthang.

## Pass mark
For each checkpoint (the 7.12 km camp and Chungthang) and each elevation model:

1. **Reached:** the modelled flood covers ground within 200 m of the checkpoint.
2. **Never late (the safety criterion):** the earliest modelled arrival over all runs is no later than the observed arrival.
3. **Not uselessly early:** the earliest modelled arrival is at least one third of the observed arrival.
4. **Bracketed:** the observed arrival lies between the earliest and the latest modelled arrival.

**Overall PASS** needs 1, 2 and 3 at both checkpoints on both terrain models. Criterion 4 is reported but not required.

Whatever happens, the result is published in this folder and on the website, and the settings are **not** adjusted to make
the test pass. If I change the engine later for another reason, the test is rerun and both results are kept.

## What a pass would not show
One event, two points, arrival time only. It says nothing about flood depth, the walking model, or Lahaul.
