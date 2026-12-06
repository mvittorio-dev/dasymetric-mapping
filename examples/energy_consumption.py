"""Electricity use by town -> 100 m grid, on the real Greater New Haven layers.

Why: utilities and state programmes often publish electricity use by town or ZIP code.
Grid upgrades, heat-pump and EV-charging plans and emissions inventories need it by
neighbourhood. Homes use electricity in proportion to households; shops, offices,
schools, hospitals and factories use it in proportion to floor space. A map that spreads
the town total by population alone therefore misses the commercial and industrial load.

What is real and what is simulated:
  real       2020 housing units and population (Census blocks), building footprints
             (Microsoft), town boundaries, grid.
  simulated  the electricity use of each cell. Measured use by cell is not public, so the
             "true" field is built from published averages: 695 kWh per residential
             customer per month in Connecticut (EIA, 2024 Average Monthly Bill,
             Residential, table 5a) and 11.6 kWh per square foot of floor space per year
             for New England commercial buildings (EIA CBECS 2018, table C14), with an
             assumed 1.5 floors per large building and random variation between cells.
  The methods only see the 12 town totals of that simulated field, then we check them
  cell by cell and block group by block group against the full field.

    python examples/energy_consumption.py [--quick]
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm, TwoSlopeNorm

from dasymap import intensity_dasymetric, redistribute, rf_dasymetric
from dasymap.datasets import block_reference_grid, compare_by, load_new_haven
from dasymap.geoout import add_north_arrow, add_scalebar, draw_basemap, draw_overlay, extent, write_geotiff
from dasymap.zones import error_metrics

ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs" / "new_haven"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

D = load_new_haven()
cov, shape, T = D["covariates"], D["shape"], D["transform"]
town, tract = D["town_idx"], D["tract_idx"]
m = town >= 0

# ---- simulated "true" annual electricity use (kWh) per 100 m cell --------------------------
KWH_PER_HOUSEHOLD = 695 * 12                       # EIA 2024, Connecticut residential average
KWH_PER_M2_FLOOR = 11.6 / 0.092903                 # EIA CBECS 2018, New England, 11.6 kWh/ft²
FLOORS = 1.5                                        # assumption: footprint -> floor area
rng = np.random.default_rng(42)
housing = block_reference_grid(D, "HOUSING20")
large = cov["bld_area_large_m2"]
residential = housing * KWH_PER_HOUSEHOLD * rng.lognormal(-0.3 ** 2 / 2, 0.3, shape)
nonres = large * FLOORS * KWH_PER_M2_FLOOR * rng.lognormal(-0.6 ** 2 / 2, 0.6, shape)
energy = np.where(m, residential + nonres, 0)
print(f"Simulated annual use: residential {residential[m].sum() / 1e9:.2f} TWh, "
      f"non-residential {nonres[m].sum() / 1e9:.2f} TWh")

# what a utility would publish: one number per town
totals = {i: float(energy[town == i].sum()) for i in range(len(D["town_names"]))}

# population grid from census tracts (as in examples/new_haven_population.py)
pop_tot = D["blocks"].groupby("tract_idx").POP20.sum().to_dict()
mt = tract >= 0
pop = np.zeros(shape)
pop[mt] = rf_dasymetric(tract[mt], pop_tot, {k: cov[k][mt] for k in ["land_frac", "bld_count", "bld_area_small_m2",
                        "bld_area_house_m2", "bld_area_large_m2", "dist_major_road_m"]},
                        cell_area_km2=0.01 * cov["land_frac"][mt], n_estimators=60 if args.quick else 300)

u = town[m]
est = {}
for name, w in {"Areal weighting": cov["land_frac"], "Population-proportional": pop}.items():
    g = np.zeros(shape); g[m] = redistribute(w[m], u, totals); est[name] = g
g = np.zeros(shape)
g[m], coef = intensity_dasymetric(u, totals, {"population": pop[m], "large_bld_m2": large[m]}, return_coef=True)
est["Intensity model (people + large buildings)"] = g

true_per_person = residential[m].sum() / pop[m].sum()
true_per_m2 = FLOORS * KWH_PER_M2_FLOOR
print(f"Fitted from 12 town totals: {coef['population']:,.0f} kWh per resident "
      f"(simulation average {true_per_person:,.0f}); {coef['large_bld_m2']:,.0f} kWh per m² of large-building "
      f"footprint (simulation {true_per_m2:,.0f})")

rows = []
for name, g in est.items():
    cell = error_metrics(g[m], energy[m])
    by_bg = compare_by(g, D, "bg").estimate
    truth_bg = compare_by(energy, D, "bg").estimate
    bg = error_metrics(by_bg, truth_bg)
    rows.append({"method": name, "cells_correct_%": 100 * cell["allocation_accuracy"],
                 "block_groups_correct_%": 100 * bg["allocation_accuracy"],
                 "block_group_median_abs_error_%": bg["median_ape_%"]})
tab = pd.DataFrame(rows).set_index("method").round(1)
tab.to_csv(OUT / "energy_accuracy.csv")
print("\nShare of electricity use placed in the right place (simulated truth known everywhere):")
print(tab.to_string())

write_geotiff(OUT / "electricity_100m.tif",
              np.stack([energy, est["Population-proportional"], est["Intensity model (people + large buildings)"]])
              .astype("float32") / 1000, T, D["crs"],
              band_names=["simulated_truth_MWh", "population_proportional_MWh", "intensity_model_MWh"],
              tags={"units": "MWh per year per 100 m cell", "note": "SIMULATED electricity use on real layers"})

# ---- figure -------------------------------------------------------------------------------
def to_km(a):
    r, c = -(-shape[0] // 10) * 10, -(-shape[1] // 10) * 10
    p = np.zeros((r, c)); p[:shape[0], :shape[1]] = a
    return p.reshape(r // 10, 10, c // 10, 10).sum(axis=(1, 3))


gp = D["gpkg"]
import geopandas as gpd
towns = gpd.read_file(gp, layer="towns")
ext = tuple(v / 1000 for v in extent(T, shape))
ext_km = (ext[0], ext[0] + to_km(energy).shape[1], ext[3] - to_km(energy).shape[0], ext[3])
land_km = to_km(cov["land_frac"]) > 0
plt.rcParams.update({"font.size": 8, "axes.titlesize": 9})
fig, axs = plt.subplots(2, 2, figsize=(14, 9.4), constrained_layout=True)
norm = LogNorm(100, 3e5)
diff_lim = 4e4
panels = [("Simulated electricity use (MWh/yr per km²)", to_km(energy) / 1000, "inferno", norm),
          ("Intensity model from 12 town totals (MWh/yr per km²)",
           to_km(est["Intensity model (people + large buildings)"]) / 1000, "inferno", norm),
          ("Error of population-proportional (estimate − simulated, MWh/yr)",
           to_km(est["Population-proportional"] - energy) / 1000, "RdBu_r", TwoSlopeNorm(0, -diff_lim, diff_lim)),
          ("Error of intensity model (estimate − simulated, MWh/yr)",
           to_km(est["Intensity model (people + large buildings)"] - energy) / 1000, "RdBu_r",
           TwoSlopeNorm(0, -diff_lim, diff_lim))]
for a, (title, img, cmap, nrm) in zip(axs.ravel(), panels):
    draw_basemap(a, gp, roads=False)
    im = a.imshow(np.ma.masked_where(~land_km, img), extent=ext_km, cmap=cmap, norm=nrm, interpolation="nearest",
                  zorder=2)
    draw_overlay(a, towns, lw=0.5, label_col="town", fontsize=7)
    a.set_xlim(ext[0] + 1, ext[1] - 1); a.set_ylim(ext[2] + 1, ext[3] - 1)
    a.set_title(title, loc="left"); a.set_xlabel("UTM 18N easting (km)"); a.set_ylabel("northing (km)")
    add_scalebar(a, 5); add_north_arrow(a)
    fig.colorbar(im, ax=a, shrink=0.8, extend="both" if cmap == "RdBu_r" else "neither")
fig.suptitle("Greater New Haven, 1 km cells. SIMULATED electricity use built on real housing and building layers",
             fontsize=10)
fig.savefig(FIG / "energy_dasymetric.png", dpi=120)
print("saved", FIG / "energy_dasymetric.png")
