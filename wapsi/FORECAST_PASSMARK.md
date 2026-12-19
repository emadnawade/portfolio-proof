# Lake growth forecast: pass mark, written before the scan was run

**Question.** Can a lake's open-water area in later years be forecast better than by assuming it stays as it is?

**Data.** For each lake found by the scan: one area per year, 2017 to 2026, from the clearest late-summer Sentinel-2 scene.

**Model.** Theil-Sen line (median of all pairwise slopes) through the years used for fitting, forecast forward from there.

**Baseline.** Persistence: the area stays equal to the last fitted year's.

**Test.** Fit on 2017-2022 only. Forecast 2023, 2024, 2025, 2026. A lake enters the test only if it has at least 4 fitting
years and 2 test years.

**Pass.** Over all tested lake-years pooled, the model's mean absolute error is at least 10% lower than persistence's.
Reported also: the number of lakes where the model beats persistence, and the error for growing lakes alone.

**Amendment, made after seeing the first measured areas and before any forecast score:** a yearly reading below 0.6 or
above 1.6 times the lake's median area is treated as a bad reading and that year is dropped; a lake needs 7 good years.

Whatever the result, it is published here and the method is not changed to pass. This is not a forecast of outburst: it
says nothing about whether or when any lake will fail.
