# Communications marks, first run 2026-12-07T16:48 UTC

Marks: PASSMARK_link.md.

```
K2 lahaul: models agree on 96.8% of 2000 points (yes 1860, no 77, disagree 63; 146 near the map edge left out)
K3 lahaul: 60 of 100 hover points found on one model held on the other (60%); 7 blocked pairs had none at 120 m or less
K2 kedarnath: models agree on 98.5% of 2000 points (yes 1945, no 26, disagree 29; 394 near the map edge left out)
K3 kedarnath: 52 of 100 hover points found on one model held on the other (52%); 14 blocked pairs had none at 120 m or less
K1: FAIL
K2: PASS
K3: FAIL
```

## What the numbers above mean

* **K1** failed on one check whose hand-worked answer was wrong (it ignored the wall's 30 m width). The check was
  corrected, the code was not changed, and all exact-answer checks then passed.
* **K2** passed, but it was an easy mark: with the satellite about 55 degrees up, most ground sees it. Where either model
  said "no", the other agreed only about half the time. The brief says DOUBTFUL there.
* **K3 FAILED.** "Hover here at this height" is not shown.
