"""Synthetic country with known fine-scale population, covariates and census units."""
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree


def make_country(n=150, n_units=60, n_cities=6, seed=0):
    rng = np.random.default_rng(seed)
    rr, cc = np.indices((n, n))
    cities = rng.uniform(0.1 * n, 0.9 * n, (n_cities, 2))
    sizes = rng.lognormal(0, 0.7, n_cities)
    urban = sum(s * np.exp(-((rr - y) ** 2 + (cc - x) ** 2) / (2 * (n / 25 * s) ** 2))
                for (y, x), s in zip(cities, sizes))
    roads = np.zeros((n, n), bool)
    for i in range(n_cities):
        for j in range(i + 1, n_cities):
            t = np.linspace(0, 1, 2 * n)
            ys = (cities[i, 0] + t * (cities[j, 0] - cities[i, 0])).astype(int)
            xs = (cities[i, 1] + t * (cities[j, 1] - cities[i, 1])).astype(int)
            roads[ys, xs] = True
    dist_road = ndimage.distance_transform_edt(~roads)
    elev = ndimage.gaussian_filter(rng.normal(size=(n, n)), n / 10)
    slope = np.hypot(*np.gradient(elev)) * 100
    water = elev < np.quantile(elev, 0.05)
    log_dens = (3.5 + 5.5 * urban / urban.max() - 0.04 * dist_road - 1.5 * slope / slope.max()
                + rng.normal(0, 0.25, (n, n)))
    pop = np.exp(log_dens); pop[water] = 0
    # GHSL-like built-up surface fraction (0–1): the strongest covariate in practice
    built_frac = 1 / (1 + np.exp(-(log_dens - np.quantile(log_dens, 0.7)) * 1.2
                                  + rng.normal(0, 0.5, (n, n))))
    built_frac[water] = 0
    built = built_frac > 0.5
    # VIIRS-like lights: blooming (spatial blur), sensor saturation and noise make them
    # an imperfect proxy for where people actually live.
    lights = ndimage.gaussian_filter(np.exp(0.8 * log_dens - 4), 2.0)
    lights = np.clip(np.minimum(lights, np.quantile(lights, 0.97)) + rng.normal(0, 0.3, (n, n)), 0, None)
    seeds = rng.uniform(0, n, (n_units, 2))
    units = cKDTree(seeds).query(np.column_stack([rr.ravel(), cc.ravel()]))[1].reshape(n, n)
    totals = {u: float(pop[units == u].sum()) for u in np.unique(units)}
    cov = {"night_lights": lights, "built_up_fraction": built_frac, "dist_road": dist_road,
           "slope": slope, "water": water.astype(float)}
    return {"pop": pop, "units": units, "totals": totals, "covariates": cov, "built": built}
