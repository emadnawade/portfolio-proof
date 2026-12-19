# Pass mark: "Can a bed go here?" (written 2026-12-07, before any of it was computed)

## Where it came from

A debate between two research agents (one proposing, one attacking). Constraint: near a lake, water can arrive in 10 to 20
minutes, slow walkers at night often cannot get above it even leaving at once (model: 7 of 21 building groups in Lahaul,
40 of 66 at Kedarnath fail in at least one flood), equipment left unused dies, and in recent disasters many of the dead
were workers from elsewhere. So the one step that needs nothing on the night is **not putting a bed there**.

Old ideas it rests on: flood and tsunami stones ("build no home below here", Aneyoshi) and marked danger levels (Gohna
lake, 1893-94). **It is not new in kind**: phone apps that say whether you stand in a tsunami zone exist, and worker
housing guidance (IFC/EBRD) already says to avoid flood ground. In one search I found no such check for lake outbursts.

## The screen, fixed now

On each terrain model separately, a 34 m cell is **refused** if any of these holds, then refused overall if either terrain
model refuses it:

1. water covers it in any modelled flood (the 8 of the escape check; the dynamic model's floods too, only if it passes
   `PASSMARK_lugge.md`);
2. it is within 100 m of a flooded cell and its ground is no higher than that cell's water surface plus 5 m (the app's
   existing freeboard). This is also what stops ground below the water beside it from passing;
3. it touches a cell refused by 1 or 2.

Any other answer is worded **"not refused"**, never "safe".

## Marks

**A. Real flood (not blind, and an easy one).** Kedarnath, 16-17 June 2013: the OpenStreetMap points of **Rambara**,
**Gaurikund** and **Kedarnath** are each refused. These places are documented as washed away or heavily damaged. If any one
of them that lies on the map is not refused, the screen is **dropped**. A point outside the map is reported, not counted.
The inputs of this valley come from studies of this very flood.

**B. Not useless.** In each bundled valley, at least 80% of refused buildings have ground that is not refused within 500 m
of them in a straight line.

**C. Can one painted height replace the map?** H = the smallest height above the nearest point of the drainage line that
covers 95% of refused cells draining to that line in one valley. Apply H to the other valley. Pass, both directions: it
misses at most 10% of the refused cells there and marks at most 1.5 times as many cells as are refused. If it fails, no
single height is offered anywhere.

## What a pass would not show

Floods from other sources (rain, avalanche, landslide dams) can reach far higher. It cannot see walls or narrow gorges in
30 m terrain. It says nothing about daytime work in the river. Nobody who would use it has been asked.
