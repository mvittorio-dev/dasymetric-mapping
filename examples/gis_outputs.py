"""Write the dasymetric results as GIS files and draw a map.

    python examples/gis_outputs.py            # files in docs/sample_outputs, map in docs/figures
    python examples/gis_outputs.py --quick    # small run into a temp folder

Outputs (synthetic country on a 1 km grid, placed in ETRS89-LAEA, EPSG:3035):
  population.tif     bands: rf_dasymetric, areal_weighting, true_population (people per cell)
  urbanisation.tif   Degree of Urbanisation class (0 rural, 1 urban cluster, 2 urban centre)
  census_units.gpkg  census-unit polygons with the official total and the RF estimate per unit
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="small run into a temp folder (CI)")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
TAGS = {"synthetic": "true", "source": ROOT.name, "note": "synthetic demo data with a made-up location"}

import pandas as pd

from dasymap import areal_weighting, degree_of_urbanisation, make_country, rf_dasymetric
from dasymap.geoout import grid_transform, map_panel, polygons_from_labels, write_geotiff, write_vector

CRS, X0, Y0, CELL = "EPSG:3035", 4_300_000.0, 3_200_000.0, 1000.0
C = make_country(80 if args.quick else 160, n_units=30 if args.quick else 70, seed=2)
rf_pop, *_ = rf_dasymetric(C["units"], C["totals"], C["covariates"], return_model=True)
aw = areal_weighting(C["units"], C["totals"])
dou = degree_of_urbanisation(rf_pop)

T = grid_transform(X0, Y0, CELL)
write_geotiff(OUT / "population.tif", np.stack([rf_pop, aw, C["pop"]]).astype("float32"), T, CRS,
              band_names=["rf_dasymetric", "areal_weighting", "true_population"], tags=TAGS | {"units": "people per 1 km cell"})
write_geotiff(OUT / "urbanisation.tif", dou.astype("uint8"), T, CRS, band_names=["degree_of_urbanisation"],
              tags=TAGS | {"classes": "0 rural, 1 urban cluster, 2 urban centre"})
units = polygons_from_labels(C["units"] + 1, T, CRS).dissolve("class_id", as_index=False)
units["unit_id"] = units["class_id"] - 1
units["census_total"] = units["unit_id"].map(C["totals"]).astype(float)
units["rf_total"] = units["unit_id"].map(pd.Series(rf_pop.ravel()).groupby(C["units"].ravel()).sum())
units["area_km2"] = units.area / 1e6
units = units[["unit_id", "census_total", "rf_total", "area_km2", "geometry"]]
write_vector(units, OUT / "census_units.gpkg", "census_units")

km = units.affine_transform([1e-3, 0, 0, 1e-3, 0, 0])
fig, ax = plt.subplots(1, 3, figsize=(17, 5.4))
units_km = units.set_geometry(km)
units_km.assign(density=units.census_total / units.area_km2).plot(
    column="density", ax=ax[0], cmap="viridis", legend=True, edgecolor="white", lw=0.3,
    legend_kwds={"label": "people per km²", "shrink": 0.75})
ax[0].set_title("Input: census totals by unit (density)", fontsize=10)
vmax = np.quantile(C["pop"], 0.99)
map_panel(ax[1], rf_pop, T, "Output: random-forest dasymetric grid", "viridis", "people per km²", vmax=vmax)
units_km.boundary.plot(ax=ax[1], color="white", lw=0.25)
map_panel(ax[2], dou, T, "Degree of Urbanisation", "YlOrRd", "0 rural · 1 cluster · 2 centre")
for a in ax:
    a.set_xlabel("easting (km)"); a.set_ylabel("northing (km)")
fig.suptitle("Synthetic country, 1 km grid, ETRS89-LAEA (EPSG:3035)", fontsize=10)
fig.tight_layout(); fig.savefig(FIG / "dasymetric_map.png", dpi=120)
print("wrote", sorted(p.name for p in OUT.iterdir()))
