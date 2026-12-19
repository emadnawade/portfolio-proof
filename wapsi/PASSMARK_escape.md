# Pass marks: escape check and help message (written 2026-12-07, before building)

## What is being built

**Escape check** (`/app/escape/`), for a planner or village committee. For each building on model flood ground, along the
ONE route printed on its walk card, and for each of 8 flood cases (2 terrain models x 2 roughness x smaller / larger
flood): the latest moment after the breach at which a walker can set off and still pass every point 2 minutes before the
water. A building "gets out" in a case if that moment is at least (minutes until people hear) + (minutes until they
start). Walk reports sent back as codes can then tighten the numbers.

Seen before writing these marks (so they are not predictions): with zero delay many buildings already fail in some case,
and making steep ground walkable changes nothing. So no "what to build" ranking is attempted.

## Marks

1. **Numbers.** An independent re-computation, written from the paragraph above plus the engine's flood output, by
   someone who has not read the builder, agrees with every building and case to within 1 second.
2. **Order.** More delay never raises any count. A slow walker at night never does better than a fit walker by day.
3. **Reports only tighten.** No set of codes, true or forged, raises any building's count. A "blocked" report withdraws
   that route's buildings (shown as not known, not as getting out). Practice codes and other-valley codes change nothing.
4. **Honest wording.** Counts are "N of 8 flood cases". No percentage, no "probability", no "chance of survival".
   Buildings with no route are counted on screen, never dropped.
5. **Weak network.** Page plus both valleys at most 40,000 bytes gzipped; reloads and works with the network off.
6. **Help message** (walk page). Plain readable text with the position when GPS has one and without it when not;
   the app itself sends nothing over the network; the screen says it is not sent until the phone's SMS app sends it.
