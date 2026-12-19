"""Seacradle v2 desk test. Marks: PASS_MARKS_V2.md (written first)."""
import json, math
g, rf, rs, SALT = 9.81, 1000.0, 1025.0, 35000.0
res = {}
V, L, W, D = 2400.0, 20.0, 20.0, 6.0
area = 2 * L * W + 2 * (L + W) * D
def cost(rs_m2): return area * 1.3 * rs_m2 / V
c1, c2 = cost(30 + 75), cost(30 + 165)
res["PMc1"] = dict(area_m2=area, rs_per_m3=c1, mark="<=100", passed=c1 <= 100)
res["PMc2"] = dict(rs_per_m3=c2, mark="<=150", passed=c2 <= 150)
res["PMc3"] = dict(seasons=c1 / 98, mark="<=1.0", passed=c1 / 98 <= 1.0)

h0 = D * (rs - rf) / rs
depths = [-h0 + i * D / 6000 for i in range(6001)]
inside = lambda d: rf * g * (d + h0)
T = 2.5
k = (2 * math.pi / T) ** 2 / g
def frac(a):
    def out(d):
        if d < 0: return rs * g * max(0.0, d + a)
        return rs * g * d + rs * g * a * math.exp(-k * d)
    return sum(1 for d in depths if inside(d) >= out(d) - 1e-9) / len(depths), out
f_d, out_d = frac(0.15); f_e, out_e = frac(0.105)
res["PM2d"] = dict(fraction_ok=f_d, mark=">=0.90", passed=f_d >= 0.90)
res["PM2e"] = dict(fraction_ok=f_e, mark=">=0.90", passed=f_e >= 0.90)
peak = max(max(abs(inside(d) - out_d(d)) for d in depths), max(abs(inside(d) - rs * g * max(0, d)) for d in depths))
land = rf * g * D
res["PM3b"] = dict(peak_Pa=peak, land_Pa=land, ratio=peak / land, mark="<=0.10", passed=peak / land <= 0.10)

holes, dia, Cd, a = 20, 0.001, 0.6, 0.15
A = math.pi * dia ** 2 / 4
db = D - h0
dp = rs * g * a * math.exp(-k * db)
q = Cd * A * math.sqrt(2 * dp / rs)
sea_in = holes * q * 0.7628 * T / 2 * (120 * 86400 / T)
tds, lost = sea_in * SALT / V, sea_in / V * 100
res["PM6b"] = dict(dp_Pa=dp, seawater_in_m3=sea_in, tds_rise=tds, lost_pct=lost, mark="TDS<=200 and lost<=2",
                   passed=tds <= 200 and lost <= 2)
res["context"] = dict(freeboard_m=h0, baseline_rs_per_m3=199.3)
print(json.dumps(res, indent=2))
json.dump(res, open("result_v2.json", "w"), indent=2)
