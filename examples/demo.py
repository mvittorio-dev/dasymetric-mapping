"""Demo: compare areal weighting, binary dasymetric and random-forest dasymetric
disaggregation against known fine-scale population; then analyse urbanisation dynamics.

    python examples/demo.py [--quick]
"""
import argparse
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from dasymap import (allocation_accuracy, areal_weighting, binary_dasymetric, degree_of_urbanisation, growth_by_class,
                     make_country, rf_dasymetric, weighted_centroid)

ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
out = pathlib.Path("outputs"); out.mkdir(exist_ok=True)

C = make_country(80 if args.quick else 160, n_units=30 if args.quick else 70, seed=2)
truth = C["pop"]
methods = {
    "Areal weighting": areal_weighting(C["units"], C["totals"]),
    "Binary dasymetric": binary_dasymetric(C["units"], C["totals"], C["built"]),
}
rf_pop, rf, imp = rf_dasymetric(C["units"], C["totals"], C["covariates"], return_model=True)
methods["Random-forest dasymetric"] = rf_pop
for name, est in methods.items():
    rmse = np.sqrt(((est - truth) ** 2).mean())
    print(f"{name:26s} correctly allocated = {allocation_accuracy(est, truth):.1%}   cell RMSE = {rmse:6.1f}"
          f"   totals preserved: {np.isclose(est.sum(), truth.sum())}")
print("RF importance:", {k: round(v, 3) for k, v in imp.items()})

# Population dynamics: 10 years of growth concentrated in and around cities
dou0 = degree_of_urbanisation(rf_pop)
rate = np.where(dou0 == 2, 0.025, np.where(dou0 == 1, 0.035, -0.005))
pop10 = rf_pop * (1 + rate) ** 10
print(growth_by_class(rf_pop, pop10, dou0, years=10).round(2).to_string())
c0, c1 = weighted_centroid(rf_pop), weighted_centroid(pop10)
print(f"Population-weighted centroid moved {np.hypot(c1[0] - c0[0], c1[1] - c0[1]):.2f} cells")

fig, ax = plt.subplots(1, 4, figsize=(18, 4.5))
vmax = np.quantile(truth, 0.99)
for a, (im, t) in zip(ax, [(truth, "True population"), (methods["Areal weighting"], "Areal weighting"),
                           (rf_pop, "RF dasymetric"), (dou0, "Degree of Urbanisation")]):
    a.imshow(im, cmap="viridis" if t != "Degree of Urbanisation" else "YlOrRd",
             vmax=vmax if t != "Degree of Urbanisation" else None)
    a.set_title(t); a.axis("off")
ax[1].contour(C["units"], levels=np.arange(C["units"].max()), colors="w", linewidths=.3)
fig.tight_layout(); fig.savefig(out / "population_downscaling.png", dpi=120)
print("saved", out / "population_downscaling.png")
