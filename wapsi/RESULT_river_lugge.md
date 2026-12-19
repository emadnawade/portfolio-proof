# THE TEST: the unseen 1994 Lugge Tsho flood. Run once.

Run 2026-12-07T09:40 UTC, mark PASSMARK_lugge.md. Code: config.js 265612eab335e223, plan.js b040682829c97183, swe.js 2dbeb80e0b8635ee, river.js 961c1df7d4801a8d.

```
DYNAMIC MODEL
srtm 20 km above Punakha  modelled 252 to 397 min, observed 240 | reached true | never late false | not uselessly early true | bracketed false
srtm Punakha Dzong        modelled 352 to 542 min, observed 315 | reached true | never late false | not uselessly early true | bracketed false
cop 20 km above Punakha  modelled 276 to 430 min, observed 240 | reached true | never late false | not uselessly early true | bracketed false
cop Punakha Dzong        modelled 384 to 585 min, observed 315 | reached true | never late false | not uselessly early true | bracketed false
OVERALL: FAIL

srtm smaller n=0.05: 20 km above Punakha 302, Punakha Dzong 414 | simulated 582 min in 513 s | mass error 1.0e-11
srtm larger n=0.05: 20 km above Punakha 252, Punakha Dzong 352 | simulated 492 min in 556 s | mass error 2.5e-11
srtm smaller n=0.1: 20 km above Punakha 397, Punakha Dzong 542 | simulated 769 min in 571 s | mass error 3.8e-12
srtm larger n=0.1: 20 km above Punakha 328, Punakha Dzong 454 | simulated 640 min in 582 s | mass error 2.1e-12
cop smaller n=0.1: 20 km above Punakha 430, Punakha Dzong 585 | simulated 827 min in 551 s | mass error 9.3e-12
cop smaller n=0.05: 20 km above Punakha 325, Punakha Dzong 446 | simulated 627 min in 579 s | mass error 7.0e-13
cop larger n=0.05: 20 km above Punakha 276, Punakha Dzong 384 | simulated 539 min in 501 s | mass error 6.3e-12
cop larger n=0.1: 20 km above Punakha 360, Punakha Dzong 496 | simulated 699 min in 477 s | mass error 6.5e-12

OLD ENGINE (the live app's)
srtm 20 km above Punakha  modelled 106 to 304 min, observed 240 | reached true | never late true | not uselessly early true | bracketed true
srtm Punakha Dzong        modelled 135 to 384 min, observed 315 | reached false | never late true | not uselessly early true | bracketed true
cop 20 km above Punakha  modelled 111 to 313 min, observed 240 | reached true | never late true | not uselessly early true | bracketed true
cop Punakha Dzong        modelled 141 to 398 min, observed 315 | reached false | never late true | not uselessly early true | bracketed true
OVERALL: FAIL

srtm smaller n=0.05: 20 km above Punakha 196, Punakha Dzong 249
srtm smaller n=0.1: 20 km above Punakha 304, Punakha Dzong 384
srtm larger n=0.05: 20 km above Punakha 106, Punakha Dzong 135
srtm larger n=0.1: 20 km above Punakha 165, Punakha Dzong 209
cop smaller n=0.05: 20 km above Punakha 208, Punakha Dzong 263
cop smaller n=0.1: 20 km above Punakha 313, Punakha Dzong 398
cop larger n=0.05: 20 km above Punakha 111, Punakha Dzong 141
cop larger n=0.1: 20 km above Punakha 171, Punakha Dzong 218
srtm: 20 km above Punakha is 58.6 km down the line (line passes 12895 m from Punakha Dzong); Punakha Dzong is 78.6 km down the line (line passes 12895 m from Punakha Dzong)
cop: 20 km above Punakha is 58.3 km down the line (line passes 12895 m from Punakha Dzong); Punakha Dzong is 78.3 km down the line (line passes 12895 m from Punakha Dzong)
```
