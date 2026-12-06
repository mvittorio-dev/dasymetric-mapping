"""Worked example on real data: Greater New Haven, Connecticut, 2020 Census.

Question: census tracts tell us how many people live in each tract, but not where inside
the tract. How well can building footprints place them on a 100 m grid, and does it
change practical answers such as "how many people live in the FEMA 1%-annual-chance
flood zone"?

Design
  * Input totals: the 105 tracts (or, in a harder test, only the 12 town totals).
  * Covariates: Microsoft building footprints (count and footprint area by size class),
    land fraction, distance to a major road.
  * Methods: areal weighting by land area, built-up cells only (binary), house-sized
    footprint area, random forest (Stevens et al., 2015).
  * Validation: the 2020 counts of the 350 block groups and 5,729 blocks, which the
    methods never see. They are official counts, not modelled values.

    python examples/new_haven_population.py           # figures in docs/figures, files in docs/sample_outputs/new_haven
    python examples/new_haven_population.py --quick   # fewer trees, outputs to a temp folder (CI)
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm, TwoSlopeNorm

from dasymap import degree_of_urbanisation, redistribute, rf_dasymetric
from dasymap.datasets import block_reference_grid, compare_by, load_new_haven
from dasymap.geoout import (add_north_arrow, add_scalebar, draw_basemap, draw_overlay, extent, write_geotiff,
                            write_vector)
from dasymap.zones import error_metrics

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="fewer trees, outputs to a temp folder")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs" / "new_haven"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
N_TREES = 60 if args.quick else 500

D = load_new_haven()
cov, T, CRS, shape = D["covariates"], D["transform"], D["crs"], D["shape"]
blocks = D["blocks"]
land = cov["land_frac"]
ref = block_reference_grid(D)                    # 2020 block counts spread over each block's land
RF_COVS = ["land_frac", "bld_count", "bld_area_small_m2", "bld_area_house_m2", "bld_area_large_m2",
           "dist_major_road_m"]
METHODS = ["Areal weighting", "Built-up cells", "House footprints", "Random forest"]
COLORS = {"Areal weighting": "#9a9a9a", "Built-up cells": "#f47230", "House footprints": "#00b894",
          "Random forest": "#257de0", "Block reference": "#191919"}


def disaggregate(zone_grid, zone_col):
    """Run the four methods from the totals of one zone level (tract or town)."""
    m = zone_grid >= 0
    u = zone_grid[m]
    totals = blocks.groupby(zone_col).POP20.sum().to_dict()
    built = cov["bld_count"][m] > 0
    weights = {
        "Areal weighting": land[m],
        "Built-up cells": land[m] * (built + 1e-3),          # tiny weight so unbuilt tracts still get people
        "House footprints": cov["bld_area_house_m2"][m] + 1e-3 * land[m],
    }
    out = {}
    for k, w in weights.items():
        g = np.zeros(shape); g[m] = redistribute(w, u, totals); out[k] = g
    pop, rf, imp = rf_dasymetric(u, totals, {k: cov[k][m] for k in RF_COVS}, cell_area_km2=0.01 * land[m],
                                 n_estimators=N_TREES, return_model=True, random_state=0)
    g = np.zeros(shape); g[m] = pop; out["Random forest"] = g
    return out, imp


# ---- 1. disaggregate and validate -----------------------------------------------------------
rows, grids = [], {}
for level, zone_grid, col, checks in [("tracts (105)", D["tract_idx"], "tract_idx", ["bg", "GEOID20"]),
                                      ("towns (12)", D["town_idx"], "town_idx", ["tract", "bg", "GEOID20"])]:
    est, imp = disaggregate(zone_grid, col)
    grids[level] = est
    if level.startswith("tracts"):
        importance = imp
    for name, g in est.items():
        for chk in checks:
            c = compare_by(g, D, chk)
            rows.append({"input": level, "method": name,
                         "validated_on": {"bg": "block groups (350)", "GEOID20": "blocks (5,729)",
                                          "tract": "tracts (105)"}[chk],
                         **error_metrics(c.estimate, c.official)})
acc = pd.DataFrame(rows)
acc.round(4).to_csv(OUT / "accuracy.csv", index=False)
pd.set_option("display.width", 140)
print("Accuracy against official 2020 counts the methods did not see")
print(acc.pivot_table(index=["input", "method"], columns="validated_on", values="allocation_accuracy",
                      sort=False).map(lambda v: "" if np.isnan(v) else f"{v:.1%}").to_string())
print("\nMedian absolute % error per block group (input = tracts):")
print(acc[(acc.input == "tracts (105)") & (acc.validated_on.str.startswith("block groups"))]
      .set_index("method")["median_ape_%"].round(1).to_string())
print("\nRandom-forest importance:", {k: round(float(v), 2) for k, v in sorted(importance.items(), key=lambda kv: -kv[1])})
est = grids["tracts (105)"]

# ---- 2. flood exposure -----------------------------------------------------------------------
sfha = cov["sfha_frac"]
town = D["town_idx"]
names = D["town_names"]
fl = {name: np.bincount(town[town >= 0], weights=(g * sfha)[town >= 0], minlength=len(names))
      for name, g in {**est, "Block reference": ref}.items()}
flood = pd.DataFrame(fl, index=names).round(0)
flood.loc["Total"] = flood.sum()
flood.to_csv(OUT / "flood_exposure_by_town.csv")
print("\nResidents in FEMA Special Flood Hazard Areas (1% annual chance), by town:")
print(flood[["Areal weighting", "House footprints", "Random forest", "Block reference"]].astype(int).to_string())

# ---- 3. Degree of Urbanisation on a 1 km grid -----------------------------------------------
def to_km(g):
    r, c = -(-shape[0] // 10) * 10, -(-shape[1] // 10) * 10
    p = np.zeros((r, c)); p[:shape[0], :shape[1]] = g
    return p.reshape(r // 10, 10, c // 10, 10).sum(axis=(1, 3))


dou = {}
for name, g in {"Areal weighting": est["Areal weighting"], "Random forest": est["Random forest"],
                "Block reference": ref}.items():
    k = to_km(g); cls = degree_of_urbanisation(k)
    dou[name] = {lab: k[cls == i].sum() / k.sum() for i, lab in enumerate(["rural", "urban cluster", "urban centre"])}
dou = pd.DataFrame(dou).T
print("\nShare of residents by Degree of Urbanisation class (1 km grid):")
print(dou.map(lambda v: f"{v:.1%}").to_string())

# ---- 4. GIS outputs ---------------------------------------------------------------------------
tags = {"units": "residents per 100 m cell (= per hectare)", "census": "2020 Decennial Census (P1 total population)",
        "input_totals": "105 census tracts", "crs": "EPSG:26918"}
bands = [est[m] for m in METHODS] + [ref, est["Random forest"] - ref]
write_geotiff(OUT / "population_100m.tif", np.stack(bands).astype("float32"), T, CRS,
              band_names=["areal_weighting", "built_up_cells", "house_footprints", "random_forest",
                          "block_reference", "rf_minus_block_reference"], tags=tags)
bg = gpd.read_file(D["gpkg"], layer="block_groups")
for name in METHODS:
    c = compare_by(est[name], D, "bg")
    key = name.lower().replace(" ", "_").replace("-", "_")
    bg[f"est_{key}"] = bg.bg.map(c.estimate).round(1)
    bg[f"pcterr_{key}"] = bg.bg.map(c.pct_error).round(1)
write_vector(bg, OUT / "new_haven_results.gpkg", "block_groups_accuracy")
towns = gpd.read_file(D["gpkg"], layer="towns")
for name in ["Areal weighting", "Random forest", "Block reference"]:
    towns[f"sfha_pop_{name.lower().replace(' ', '_')}"] = towns.town.map(flood[name])
write_vector(towns, OUT / "new_haven_results.gpkg", "towns_flood_exposure")

# ---- 5. figures ------------------------------------------------------------------------------
gp = D["gpkg"]
tracts = gpd.read_file(gp, layer="tracts")
sfha_poly = gpd.read_file(gp, layer="flood_sfha")
ext = tuple(v / 1000 for v in extent(T, shape))
xlim, ylim = (ext[0] + 1, ext[1] - 1), (ext[2] + 1, ext[3] - 1)
DENS = LogNorm(0.5, 150)
plt.rcParams.update({"font.size": 8, "axes.titlesize": 9})


def frame(ax, title, scalebar=5, lims=(xlim, ylim)):
    ax.set_xlim(*lims[0]); ax.set_ylim(*lims[1]); ax.set_aspect("equal")
    ax.set_title(title, loc="left")
    ax.set_xlabel("UTM 18N easting (km)"); ax.set_ylabel("northing (km)")
    add_scalebar(ax, scalebar); add_north_arrow(ax)


def show_grid(ax, g, norm=DENS, cmap="viridis", lims=None):
    a = np.ma.masked_where(g < norm.vmin if isinstance(norm, LogNorm) else np.zeros_like(g, bool), g)
    return ax.imshow(a, extent=ext, cmap=cmap, norm=norm, interpolation="nearest", zorder=2)


# Figure 1: inputs
fig, ax = plt.subplots(1, 3, figsize=(17, 4.3), constrained_layout=True)
for a in ax:
    draw_basemap(a, gp)
t = tracts.set_geometry(tracts.geometry.affine_transform([1e-3, 0, 0, 1e-3, 0, 0]))
t.assign(d=t.POP20 / t.area_km2).plot(column="d", ax=ax[0], cmap="viridis", norm=LogNorm(50, 15000), zorder=2,
                                      edgecolor="white", lw=0.3, legend=True,
                                      legend_kwds={"label": "residents per km² of land", "shrink": 0.7})
frame(ax[0], "Input: 2020 census tracts (105), density")
bld = cov["bld_area_house_m2"] + cov["bld_area_large_m2"] + cov["bld_area_small_m2"]
im = show_grid(ax[1], bld, LogNorm(20, 5000), "cividis")
fig.colorbar(im, ax=ax[1], shrink=0.7, label="building footprint area per hectare (m²)")
frame(ax[1], "Covariate: Microsoft building footprints, 100 m")
sfha_poly.set_geometry(sfha_poly.geometry.affine_transform([1e-3, 0, 0, 1e-3, 0, 0])).plot(
    ax=ax[2], color="#2b6cb0", alpha=0.75, zorder=2)
draw_overlay(ax[2], towns, label_col="town", lw=0.6)
frame(ax[2], "FEMA Special Flood Hazard Area (blue) and towns")
fig.savefig(FIG / "nh_inputs.png", dpi=130)
plt.close(fig)

# Figure 2: the four estimates and the block reference
fig, axs = plt.subplots(2, 2, figsize=(13.5, 9.2), constrained_layout=True)
panels = [("Areal weighting (tract totals spread evenly over land)", est["Areal weighting"]),
          ("House-footprint dasymetric", est["House footprints"]),
          ("Random-forest dasymetric", est["Random forest"]),
          ("Reference: 2020 block counts (5,729 blocks)", ref)]
for a, (title, g) in zip(axs.ravel(), panels):
    draw_basemap(a, gp, roads=False)
    im = show_grid(a, g)
    draw_overlay(a, towns, lw=0.4, color="#555555")
    frame(a, title)
fig.colorbar(im, ax=axs, shrink=0.6, label="residents per hectare (100 m cell), log scale")
fig.savefig(FIG / "nh_population_maps.png", dpi=120)
plt.close(fig)

# Figure 3: accuracy
fig = plt.figure(figsize=(16, 9.6), constrained_layout=True)
gs = fig.add_gridspec(2, 3, height_ratios=[1.25, 1])
err_norm = TwoSlopeNorm(0, -100, 100)
bgk = bg.set_geometry(bg.geometry.affine_transform([1e-3, 0, 0, 1e-3, 0, 0]))
for i, (name, key) in enumerate([("Areal weighting", "areal_weighting"), ("Random forest", "random_forest")]):
    a = fig.add_subplot(gs[0, i])
    draw_basemap(a, gp, roads=False)
    bgk.plot(column=f"pcterr_{key}", ax=a, cmap="RdBu_r", norm=err_norm, edgecolor="#ffffff", lw=0.15, zorder=2,
             missing_kwds={"color": "#dddddd"})
    draw_overlay(a, towns, lw=0.5, color="#333333")
    frame(a, f"{name}: error per block group (% of official count)")
sm = plt.cm.ScalarMappable(norm=err_norm, cmap="RdBu_r")
fig.colorbar(sm, ax=fig.axes[:2], shrink=0.7, label="estimate − official, % (red = too many people)", extend="both")
a = fig.add_subplot(gs[0, 2])
c_aw, c_rf = compare_by(est["Areal weighting"], D, "bg"), compare_by(est["Random forest"], D, "bg")
lim = max(c_aw.official.max(), c_rf.estimate.max(), c_aw.estimate.max()) * 1.05
a.plot([0, lim], [0, lim], color="#191919", lw=1)
a.scatter(c_aw.official, c_aw.estimate, s=9, color=COLORS["Areal weighting"], label="Areal weighting", alpha=0.8)
a.scatter(c_rf.official, c_rf.estimate, s=9, color=COLORS["Random forest"], label="Random forest", alpha=0.8)
a.set_xlim(0, lim); a.set_ylim(0, lim); a.set_aspect("equal")
a.set_xlabel("official 2020 count per block group"); a.set_ylabel("estimate from tract totals")
a.set_title("Block groups: estimate vs official (line = perfect)", loc="left"); a.legend(frameon=False)
for j, (lvl, valid) in enumerate([("tracts (105)", ["block groups (350)", "blocks (5,729)"]),
                                  ("towns (12)", ["tracts (105)", "block groups (350)", "blocks (5,729)"])]):
    a = fig.add_subplot(gs[1, j * 1:(j * 1 + 1)] if j == 0 else gs[1, 1:])
    sub = acc[acc.input == lvl]
    w = 0.8 / len(METHODS)
    for k, mname in enumerate(METHODS):
        v = [sub[(sub.method == mname) & (sub.validated_on == vv)].allocation_accuracy.iloc[0] for vv in valid]
        bars = a.bar(np.arange(len(valid)) + (k - 1.5) * w, np.array(v) * 100, w * 0.92, color=COLORS[mname],
                     label=mname)
        a.bar_label(bars, fmt="%.0f", fontsize=7, padding=1)
    a.set_xticks(range(len(valid)), [f"checked on {vv}" for vv in valid])
    a.set_ylim(40, 100); a.set_ylabel("people placed in the right zone (%)")
    a.set_title(f"Input totals: {lvl}", loc="left")
    a.spines[["top", "right"]].set_visible(False)
    if j == 0:
        a.legend(frameon=False, fontsize=7, loc="upper right", ncol=2)
    a.set_ylim(40, 105)
fig.savefig(FIG / "nh_accuracy.png", dpi=120)
plt.close(fig)

# Figure 4: flood exposure, zoom on the New Haven harbour shore
core = towns[towns.town.isin(["West Haven", "New Haven", "East Haven"])].total_bounds / 1000
zx, zy = (core[0] - 0.5, core[2] + 0.5), (core[1] - 0.5, core[1] + 0.8 * (core[3] - core[1]))
fig = plt.figure(figsize=(15, 11), constrained_layout=True)
gs = fig.add_gridspec(2, 2, height_ratios=[1.6, 1])
skm = sfha_poly.set_geometry(sfha_poly.geometry.affine_transform([1e-3, 0, 0, 1e-3, 0, 0]))
for i, (title, g) in enumerate([("Areal weighting", est["Areal weighting"]),
                                ("Random-forest dasymetric", est["Random forest"])]):
    a = fig.add_subplot(gs[0, i])
    draw_basemap(a, gp)
    im = show_grid(a, g)
    skm.boundary.plot(ax=a, color="#d62728", lw=0.7, zorder=4)
    draw_overlay(a, towns, lw=0.8, label_col="town", fontsize=8)
    frame(a, f"{title}; red outline = FEMA flood zone", scalebar=2, lims=(zx, zy))
fig.colorbar(im, ax=fig.axes[:2], shrink=0.8, label="residents per hectare, log scale")
a = fig.add_subplot(gs[1, :])
f = flood.drop("Total").sort_values("Block reference", ascending=False)
xpos = np.arange(len(f))
for k, mname in enumerate(["Areal weighting", "Random forest", "Block reference"]):
    bars = a.bar(xpos + (k - 1) * 0.27, f[mname], 0.25, color=COLORS[mname], label=mname)
a.set_xticks(xpos, f.index)
a.set_ylabel("residents inside the Special Flood Hazard Area")
tot = flood.loc["Total"]
a.set_title(f"Residents in the 1%-annual-chance flood zone. Totals: areal weighting {tot['Areal weighting']:,.0f}; "
            f"random forest {tot['Random forest']:,.0f}; block reference {tot['Block reference']:,.0f}", loc="left")
a.legend(frameon=False, loc="upper right")
a.spines[["top", "right"]].set_visible(False)
fig.savefig(FIG / "nh_flood_exposure.png", dpi=120)
plt.close(fig)

# Figure 5: where tract averages misplace people (1 km), and the urban classes
fig, ax = plt.subplots(1, 2, figsize=(15, 5.4), constrained_layout=True)
dk = to_km(est["Areal weighting"] - ref)
ext_km = (ext[0], ext[0] + dk.shape[1], ext[3] - dk.shape[0], ext[3])
draw_basemap(ax[0], gp, roads=False)
lim = np.quantile(np.abs(dk), 0.995)
im = ax[0].imshow(np.ma.masked_where(to_km(land) == 0, dk), extent=ext_km, cmap="RdBu_r",
                  norm=TwoSlopeNorm(0, -lim, lim), interpolation="nearest", zorder=2)
draw_overlay(ax[0], towns, lw=0.5, label_col="town", fontsize=7)
fig.colorbar(im, ax=ax[0], shrink=0.75, label="areal weighting − block reference (residents per km²)")
frame(ax[0], "Where tract averages put people that are not there (red) or miss them (blue)")
draw_basemap(ax[1], gp, roads=False)
cls = degree_of_urbanisation(to_km(est["Random forest"]))
from matplotlib.colors import ListedColormap
cm = ListedColormap(["#f2e6c9", "#f2a600", "#b2412c"])
ax[1].imshow(np.ma.masked_where(to_km(land) == 0, cls), extent=ext_km, cmap=cm, vmin=-0.5, vmax=2.5,
             interpolation="nearest", zorder=2, alpha=0.9)
draw_overlay(ax[1], towns, lw=0.5, label_col="town", fontsize=7)
from matplotlib.patches import Patch
ax[1].legend(handles=[Patch(color=c, label=l) for c, l in zip(cm.colors, ["rural grid cell", "urban cluster",
                                                                           "urban centre"])],
             loc="upper left", frameon=True, fontsize=7)
frame(ax[1], "Degree of Urbanisation from the random-forest grid (1 km)")
fig.savefig(FIG / "nh_where_and_urban.png", dpi=120)
plt.close(fig)
print("\nwrote", sorted(p.name for p in OUT.iterdir()), "and figures in", FIG)
