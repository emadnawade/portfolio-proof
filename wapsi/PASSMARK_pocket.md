# Pass marks: walk check ("pocket") and weak-network fixes

Written 2026-12-07, before any of this was built. Not to be edited afterwards.

## The constraint

* The full app saves about 10.6 MB (gzipped) for offline use. At 50 kbit/s, a poor 2G-class link, that is about 28 minutes.
* The old service worker saves it all-or-nothing: one failed file means nothing is saved.
* Nobody has walked any route in Wapsi, and the model failed its held-out test near the lake.

## What is being built

A very small offline page where a local person walks a route the model proposes and records what happened, plus a short
code that carries the result back by plain SMS, a voice call or paper.

## Marks

1. **Size.** Everything the walk-check page needs to work offline, for both bundled areas, is at most 60,000 bytes gzipped.
2. **Offline.** In a real browser, after one visit, with the network switched off: the page reloads, a route opens with
   its map, a report is entered and a code is produced.
3. **Code.** At most 20 characters per report, dashes included. 100,000 random reports decode to exactly what went in.
   On 1,000 random codes, EVERY single wrong character and EVERY swap of two neighbouring characters is rejected.
   A code made from a different version of the routes is rejected.
4. **Routes.** Checked by a test that does not call the route builder: every step goes to a neighbouring cell, no step
   enters river on either terrain model except on a mapped bridge, and every route ends on ground that stays dry in all
   12 model runs. Buildings with no such route are counted and shown on the page, not hidden.
5. **No countdown.** The pack and the page contain no water arrival time and no warning deadline.
6. **Gate.** A route is never shown as walked unless a valid code for it has been entered. A later "could not get
   through" replaces an earlier "walked it". Practice walks never mark a route.
7. **Weak network.** The main app's service worker installs even when large data files cannot be fetched; a saved data
   file is served without touching the network; saved code files are served if the network does not answer in 5 s;
   it never deletes the walk-check page's saved files.

## What these marks cannot show

That anyone in Lahaul or Kedarnath can use it, that the routes exist on the ground, that GPS is good enough in a deep
valley, or that anyone will send a report. Only a person on the ground can show that.
