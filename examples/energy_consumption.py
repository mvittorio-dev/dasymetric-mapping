"""Demo: dasymetric mapping of electricity consumption.

Utilities publish consumption by service area, ZIP code or municipality. Planners need it
by grid cell or neighbourhood (heat-pump readiness, EV charging, grid upgrades, emissions
inventories). Residential use follows people; commercial/industrial use follows built-up
non-residential space — so the best weights combine both.

    python examples/energy_consumption.py [--quick]
"""
import argparse
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dasymap import (allocation_accuracy, areal_weighting, intensity_dasymetric, make_country, redistribute,
                     rf_dasymetric)

ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
out = pathlib.Path("outputs"); out.mkdir(exist_ok=True)

C = make_country(80 if args.quick else 160, n_units=25 if args.quick else 50, seed=6)
rng = np.random.default_rng(0)
built = C["covariates"]["built_up_fraction"]
# true annual kWh: residential (≈2,500 kWh/person) + non-residential (∝ built-up area, clustered)
industrial = (rng.random(built.shape) < 0.02) * rng.lognormal(13, 0.6, built.shape)
energy = C["pop"] * 2500 * rng.lognormal(0, 0.2, built.shape) + built * 4e5 + industrial
totals = {u: float(energy[C["units"] == u].sum()) for u in np.unique(C["units"])}

# In practice the population layer is itself modelled: use the RF population grid from census totals
pop_hat = rf_dasymetric(C["units"], C["totals"], C["covariates"])
est_int, coef = intensity_dasymetric(C["units"], totals, {"population": pop_hat, "built_up": built},
                                     return_coef=True)
methods = {
    "Areal weighting": areal_weighting(C["units"], totals),
    "Population-proportional": redistribute(pop_hat, C["units"], totals),
    "RF dasymetric (covariates + pop)": rf_dasymetric(C["units"], totals, {**C["covariates"], "population": pop_hat}),
    "Intensity model (pop + built-up)": est_int,
}
print("Fitted intensities:", {k: round(v) for k, v in coef.items()}, "(true ≈ 2,500 kWh/person, 400,000 kWh/unit built-up)")
for name, est in methods.items():
    print(f"{name:38s} correctly allocated = {allocation_accuracy(est, energy):.1%}")

fig, ax = plt.subplots(1, 3, figsize=(15, 4.8))
vmax = np.quantile(energy, 0.99)
for a, (im, t) in zip(ax, [(energy, "True consumption"), (methods["Population-proportional"], "Population-proportional"),
                           (methods["Intensity model (pop + built-up)"], "Intensity model")]):
    a.imshow(im, cmap="inferno", vmax=vmax); a.set_title(t); a.axis("off")
fig.tight_layout(); fig.savefig(out / "energy_dasymetric.png", dpi=120)
print("saved", out / "energy_dasymetric.png")
