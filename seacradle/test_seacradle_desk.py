"""Seacradle desk test. Marks are in PASS_MARKS.md (written first). Textbook physics only."""
import json, math

g, rf, rs = 9.81, 1000.0, 1025.0          # gravity, fresh and sea density
SALT = 35000.0                            # seawater TDS mg/L
res = {}

# ---------- PM1 district water balance ----------
area_km2 = 8208          # Ratnagiri district area (commonly cited; not re-sourced here)
pop = 1_615_069          # Census 2011
rain_m = 3.038           # ratnagiri.gov.in average annual rainfall
rain_vol = area_km2 * 1e6 * rain_m
demand = pop * 0.020 * 120                # 20 L/p/d, 120 days, m3
pm1 = demand / rain_vol * 100
res["PM1"] = dict(rain_m3=rain_vol, demand_m3=demand, pct=pm1, mark="<1%", passed=pm1 < 1)

# ---------- bag geometry ----------
L, W, D = 30.0, 20.0, 4.0
V = L * W * D
h0 = D * (rs - rf) / rs                   # freeboard of a freely floating fresh bag
depths = [(-h0 + i * D / 4000) for i in range(4001)]  # wall from top (-h0) to bottom (D-h0)

def inside(d):  # gauge pressure inside, d = depth below still sea surface (negative = above)
    return rf * g * (d + h0)

def frac_ok(outside):
    ok = sum(1 for d in depths if inside(d) >= outside(d) - 1e-9)
    return ok / len(depths)

a = 0.15
# PM2a: crest, no decay
out_a = lambda d: rs * g * max(0.0, d + a)
# PM2b: crest, linear deep-water decay, T = 2.5 s
T = 2.5
k = (2 * math.pi / T) ** 2 / g
def out_b(d):
    if d < 0:
        return rs * g * max(0.0, d + a)
    return rs * g * d + rs * g * a * math.exp(-k * d)
f2a, f2b = frac_ok(out_a), frac_ok(out_b)
res["PM2a"] = dict(fraction_ok=f2a, mark=">=0.90", passed=f2a >= 0.90)
res["PM2b"] = dict(fraction_ok=f2b, wavelength_m=2 * math.pi / k, mark=">=0.90", passed=f2b >= 0.90)
static_ok = frac_ok(lambda d: rs * g * max(0.0, d))
res["static_fraction_ok"] = static_ok

# ---------- PM3 wall load ----------
peak = max(max(abs(inside(d) - out_a(d)) for d in depths),
           max(abs(inside(d) - rs * g * max(0.0, d)) for d in depths))
land = rf * g * D
res["PM3"] = dict(peak_bag_Pa=peak, land_tank_Pa=land, ratio=peak / land, mark="<=0.10", passed=peak / land <= 0.10)

# ---------- PM4 membrane cost ----------
area = 2 * L * W + 2 * (L + W) * D
mem_rs = area * 2 * 1.3 * 115
per_m3 = mem_rs / V
res["PM4"] = dict(bag_area_m2=area, membrane_rs=mem_rs, rs_per_m3=per_m3,
                  tanker_one_season_rs=V * 98, mark="<=100 Rs/m3", passed=per_m3 <= 100)

# ---------- PM5 deep-sea RO ----------
shelf_break_m, shelf_width_km = 120, 80   # Vengurla-Mangalore study, upper bound
depth_at_30km = shelf_break_m * 30 / shelf_width_km
res["PM5"] = dict(approx_depth_at_30km_m=depth_at_30km, needed_m=400, passed=depth_at_30km >= 400)

# ---------- PM6 pinholes at the bottom ----------
holes, dia, Cd = 10, 0.001, 0.6
A = math.pi * dia ** 2 / 4
db = D - h0
dp_amp = rs * g * a * math.exp(-k * db)
q_peak = Cd * A * math.sqrt(2 * dp_amp / rs)
mean_sqrt_sin = 0.7628                    # mean of sqrt(|sin|) over a half cycle
per_cycle = q_peak * mean_sqrt_sin * T / 2
cycles = 120 * 86400 / T
sea_in = holes * per_cycle * cycles       # pessimistic: all of it stays and mixes
tds_rise = sea_in * SALT / V
fresh_lost = sea_in / V * 100             # outflow half-cycles, same volume
res["PM6"] = dict(dp_bottom_Pa=dp_amp, seawater_in_m3=sea_in, tds_rise_mgL=tds_rise,
                  fresh_lost_pct=fresh_lost, mark="TDS<=200 and lost<=2%",
                  passed=tds_rise <= 200 and fresh_lost <= 2)

# ---------- context (not marks) ----------
res["context"] = dict(
    freeboard_m=h0,
    seawater_min_energy_kWh_m3_50pct_recovery=1.06,   # textbook value, unsourced here
    solar_still_latent_kWh_m3=2.26e9 / 3.6e6,          # latent heat only
)
print(json.dumps(res, indent=2))
json.dump(res, open("result.json", "w"), indent=2)
