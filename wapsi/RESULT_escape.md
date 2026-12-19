# Result: escape check, help message and review fixes (2026-12-07)

Marks are in `PASSMARK_escape.md`, written before building and not changed.

| Mark | Result |
|---|---|
| 1 Numbers | Pass. A separate agent re-computed from the specification before reading the builder: 1,440 comparisons, largest difference 0.72 s, none later than its own. |
| 2 Order | Pass. |
| 3 Reports only tighten | Pass (3,000 random piles per valley; the separate agent also tried to break it and could not). |
| 4 Wording | Pass. No percentage or probability. |
| 5 Weak network | Pass. About 12 KB; reloaded and worked in desktop Chromium with the server stopped. |
| 6 Help message | Pass in desktop Chromium with a simulated position. **No SMS was actually sent.** |

## What it showed (model only)

Slow walkers in the dark, buildings out in all 8 floods, by minutes from the lake breaking to setting off:

| | 0 | 5 | 10 | 15 | all flood-ground buildings |
|---|---|---|---|---|---|
| Lahaul | 14 | 12 | 4 | 3 | 21 |
| Kedarnath | 26 | 14 | 8 | 5 | 66 (27 have no route) |

* Minutes of delay decide most of it. Making all steep ground walkable changed no count in either valley, so a ranking
  of new steps or paths was not built.
* Some buildings do not get out in every flood even walking 2 minutes after the break (Lahaul 9, Kedarnath 16, slow).

## Faults found by the two reviews, and fixed

Walk check: GPS could say "followed the route" for someone standing at the start; a mangled second code vanished
without a word; a wrong phone date could hide "blocked"; a paper entry was pre-filled "walked"; a reset clock stopped
reporting; an old position looked current; bad stored data blanked the page; an update could mix old and new files.
Main app: an update deleted the large files already saved. Escape page: five wording or counting faults.

**Not fixed:** the main app's code files are still refreshed one by one, so a weak link could in principle pair a new
file with an old one. The engine's safe-ground fault (`RESULT_pocket.md`) is still in the main app and its Act tab.

The fixes made after the reviews have their own tests but were **not** reviewed again.

## Not shown

Anything on a real phone, in a valley or on a real slow link. That 112 accepts the message where these people are: the
112 site says it takes SMS, seen only through a search result. The warning signs are paraphrased from general official
guidance (Maharashtra SDMA; USGS for a sudden drop in water level), not from a Himalayan authority, and read by no
expert. Hindi unreviewed.

## Not new

Loss of life against warning time is done by HEC-LifeSim and the Life Safety Model, and evacuation works have been
ranked by lives saved in tsunami studies.
