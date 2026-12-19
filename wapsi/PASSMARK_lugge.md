# Pass mark: an unseen real flood (written 2026-12-07, before any change to the model and before any run of this event)

## The rule

* **South Lhonak 2023 is now only for development.** Both models have been run on it and the dynamic one failed. It may be
  used to find what is wrong. Passing it after a change proves nothing and will not be called a pass of anything.
* **The test is the 1994 Lugge Tsho outburst, Bhutan.** No code in this project has ever been run on it. It is run once,
  after the code is frozen.

I know the observed times below, so the test is not blind. The protection is that nothing may be changed after it runs.

## The event and what was observed

Source: Maurer et al. 2020, Science Advances (open copy PMC7494340). Local time.

| point | where | observed | minutes after 01:45 | how |
|---|---|---|---|---|
| upstream of Punakha | 20 km up the drainage line from Punakha Dzong | had arrived by about 05:45 | **240** | seismometers |
| Punakha Dzong | 27.5823 N, 89.8632 E | about 07:00 | **315** | eyewitnesses |

01:45 is the first seismic signal at the lake. The flood may have started earlier, which would make the true travel times
longer. Using 01:45 makes "never late" as strict as it can be. No uncertainty is published for either time.

## Inputs (none chosen by me for this event)

* Source: Lugge Tsho, 28.0937 N, 90.2963 E (OpenStreetMap).
* Water released: 17.2 million m³ (GPS survey) for the smaller flood, 25 million m³ (river gauge) for the larger.
* Peak flow: the app's own rule for any lake (Evans 1986, `engine/build.js`): smaller = peak of half the smaller volume,
  **3,400 m³/s**; larger = peak of the larger volume, **6,000 m³/s**.
* Both terrain models, elevation level 12, as the app uses.

## Criteria (the same as every earlier flood test here)

At each of the two points, on each terrain model:

1. **Reached:** modelled water within 200 m of the point.
2. **Never late:** the earliest modelled arrival over all cases is no later than observed.
3. **Not uselessly early:** the earliest modelled arrival is at least one third of observed.

**PASS** needs all three at both points on both terrain models. Whether the observed time falls inside the modelled range
is reported, not required.

## Which models are tested

1. **The old engine, unchanged** (the one the live app uses), with its generic roughness 0.05 and 0.1 and front speed
   factors 1.0 and 1.5.
2. **The dynamic model**, after the development step below.

## Development step (South Lhonak only)

Only these kinds of change are allowed, each from a published relation or a measurement, none with a constant picked to
hit a time:

1. The river is already flowing when the lake breaks (pre-flood river flow).
2. Bed roughness worked out from the river's slope (Jarrett 1984) instead of two fixed values.
3. The 30 m terrain's channel repaired, so water is not held by false dams or forced to zigzag between square cells.
4. Debris adding to the flow's volume, by a factor taken from the literature.

Every combination tried is listed in the result, including those that did not help. The version frozen is the first that,
on South Lhonak with its real 50 million m³, is never late and not uselessly early at the 7.12 km camp and at Chungthang
on both terrain models. If none does, the dynamic model is not run on Lugge as a candidate and stays out of all advice.

Pre-flood river flow may use measurements taken before a flood. Nothing observed *during* the Lugge flood is used.

## What is done with the result, decided now

* Dynamic model passes: its floods are added to the walk routes and the escape check as **extra cases, which can only
  remove routes or lower counts**. It is still not called validated: one unseen event, two times, arrival only.
* Dynamic model fails: not added. No further change is tested on Lugge.
* The old engine's result is published in the README whatever it is. If it is late, the app must say so on screen.
* Nothing is deployed without the owner's agreement.
