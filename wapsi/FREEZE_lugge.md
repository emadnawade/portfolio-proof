# Frozen for the Lugge test, written 2026-12-07T09:13Z, before any run of that flood

Development on South Lhonak (earliest case, Chungthang, observed 143 min; srtm / cop):
1. dry bed, as before: 172 / 169. 2. channel repair: 149 / 156. 3. + river flowing: 147 / 154.
4. + debris factor 1/(1-0.30): 126 / 130. First version to meet the stop rule, so it is the one frozen.
Slope-based roughness was not run: on these slopes Jarrett's relation gives a rougher bed than 0.05, so a later flood.

265612eab335e223d6a85c3c23f626054615cec95371c5c9b9f49062cde323db *public/app/engine/config.js
b040682829c97183ea277d88e297339082c4c162a4860c5e6bacddd33762602e *public/app/engine/plan.js
2dbeb80e0b8635eed34f6ea8032ce1056a128027091ddcaea526fc699d3279b8 *public/app/engine/swe.js
961c1df7d4801a8d8b372ff5bef65000f411e32fe923d148d4811849fca91cc7 *public/app/engine/river.js
0ee271074b9ad809744765b4c8dac7d704b582ce93510b511de824ecbc93ffb9 *test/heldout_lugge.js
cb2e89634242297456e2c28845f247e235a37ab0c9844f88c4ead5e25af88c49 *test/PASSMARK_lugge.md
