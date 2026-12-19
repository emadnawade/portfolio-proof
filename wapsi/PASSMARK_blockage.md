# Pass mark: spotting a newly blocked river from free satellite pictures (written 2026-12-08, before any image was read)

**The limit that decides it.** About 3 in 10 landslide dams with a recorded lifetime lasted under a day, and about 7 in 10
under a month (Shen et al. 2020, 352 dams, as quoted in later reviews). Sentinel-2 passes every 5 days and cannot see
through monsoon cloud. So this can never be a warning, and many dams will be gone before it sees them. The only question is
whether it finds the lakes that last.

**Method, fixed now** (`tools/river_check.js`): 10 m grid over a box around a place; only ground within 150 m of a drainage
line with more than 20 km² above it; water = (green − SWIR)/(green + SWIR) > 0.1 and near infrared < 0.25, in a pixel the
scene does not class as cloud, shadow, snow or bad; "usual water" = water in any clear look in the same weeks of earlier
years, widened by 2 pixels; **new water** = water on 2 or more different dates, not usual water, in a patch of 0.5 ha or more.
Up to 12 clearest scenes per period.

| Event | Place used (approximate) | Box half-width | Look | Earlier years | Control (no event) | Counts as found within |
|---|---|---|---|---|---|---|
| Harsil, Bhagirathi, lake from 5 Aug 2025 | 31.037, 78.737 | 0.03° | 6 Aug–15 Oct 2025 | 2023, 2024 | 2024 against 2022, 2023 | 1.5 km |
| Syana Chatti, Yamuna, 21 Aug 2025 (about 350 × 36 m) | 30.890, 78.400 | 0.03° | 22 Aug–30 Sep 2025 | 2023, 2024 | 2024 against 2022, 2023 | 1.5 km |
| Rishiganga, after 7 Feb 2021 (about 400 m) | 30.470, 79.730 | 0.05° | 9 Feb–15 Apr 2021 | 2019, 2020 | 2020 against 2019 | 3 km |
| Kuwari, Shambhu river (lake reported 2021-22, about 1 km) | 30.083, 79.800 | 0.03° | 1 Oct–30 Nov 2022 | 2019, 2020 | 2020 against 2019 | 1.5 km |

The places are from news, a paper (Kuwari) or my own approximate map knowledge, and may be off. Sources disagree on when the
Kuwari lake first formed.

* **B1 (finds).** New water within the stated distance in at least **3 of the 4** events.
* **B2 (quiet).** At most **1 of the 4** control runs reports any new water.

Both must pass for this to go into the relief brief. No setting above is changed after the first run. A crash may be fixed and
the run repeated; a bad result may not.
