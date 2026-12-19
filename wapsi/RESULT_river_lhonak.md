# Development flood (South Lhonak). Agreement here is not evidence.

Run 2026-12-07T09:12 UTC, mark PASSMARK_lugge.md. Code: config.js 265612eab335e223, plan.js b040682829c97183, swe.js 2dbeb80e0b8635ee, river.js 961c1df7d4801a8d.

```
DYNAMIC MODEL
srtm camp 7.12 km         modelled 9 to 20 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
srtm Chungthang           modelled 126 to 201 min, observed 143 | reached true | never late true | not uselessly early true | bracketed true
cop camp 7.12 km         modelled 10 to 22 min, observed 18 | reached true | never late true | not uselessly early true | bracketed true
cop Chungthang           modelled 130 to 208 min, observed 143 | reached true | never late true | not uselessly early true | bracketed true
OVERALL: PASS

srtm larger n=0.05: camp 7.12 km 9, Chungthang 126 | simulated 137 min in 269 s | mass error 5.7e-12
srtm smaller n=0.05: camp 7.12 km 14, Chungthang 149 | simulated 159 min in 283 s | mass error 3.5e-14
srtm smaller n=0.1: camp 7.12 km 20, Chungthang 201 | simulated 211 min in 301 s | mass error 5.4e-12
cop smaller n=0.05: camp 7.12 km 15, Chungthang 152 | simulated 163 min in 250 s | mass error 6.7e-12
srtm larger n=0.1: camp 7.12 km 13, Chungthang 177 | simulated 188 min in 278 s | mass error 2.8e-12
cop smaller n=0.1: camp 7.12 km 22, Chungthang 208 | simulated 219 min in 270 s | mass error 9.4e-13
cop larger n=0.05: camp 7.12 km 10, Chungthang 130 | simulated 141 min in 212 s | mass error 1.7e-12
cop larger n=0.1: camp 7.12 km 15, Chungthang 185 | simulated 195 min in 225 s | mass error 8.3e-12
```
