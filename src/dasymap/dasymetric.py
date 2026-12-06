"""Top-down disaggregation of any areal total (population, electricity, gas, water,
fuel sales, emissions) from reporting units to grid cells.

All methods are *pycnophylactic in total*: the population assigned to the cells
of each unit sums exactly to that unit's census count.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor


def _redistribute(weights, units, totals):
    w = np.asarray(weights, float).copy()
    w[~np.isfinite(w) | (w < 0)] = 0
    out = np.zeros_like(w)
    for u, tot in totals.items():
        m = units == u
        s = w[m].sum()
        out[m] = tot * (w[m] / s if s > 0 else 1 / m.sum())
    return out


def redistribute(weights, units, totals):
    """Generic dasymetric step: split each unit's total in proportion to cell ``weights``
    (any non-negative layer — population, floor area, building count, lights)."""
    return _redistribute(weights, units, totals)


def areal_weighting(units, totals):
    """Uniform density within each unit (the naive baseline)."""
    return _redistribute(np.ones(units.shape), units, totals)


def binary_dasymetric(units, totals, settled_mask):
    """Population only in settled/built-up cells (e.g. GHSL, WSF, Microsoft footprints)."""
    return _redistribute(np.asarray(settled_mask, float) + 1e-6, units, totals)


def rf_dasymetric(units, totals, covariates: dict, cell_area_km2=1.0, n_estimators=300,
                  random_state=0, return_model=False, min_samples_leaf=2):
    """Random-forest dasymetric mapping (Stevens et al., 2015, the WorldPop method).

    1. Aggregate covariates (mean) to census units.
    2. Fit RF: log(unit density) ~ unit-mean covariates.
    3. Predict log-density for every cell from cell covariates; weight = density x cell area.
    4. Redistribute census totals with those weights (exact mass preservation).

    ``cell_area_km2`` is a scalar or an array shaped like ``units``. Pass the land area of
    each cell when cells along coasts or lakes are only partly land: unit densities are then
    people per km² of land, and a half-water cell gets half the weight of a full cell with
    the same predicted density.
    """
    names = list(covariates)
    flat_u = np.asarray(units).ravel()
    area_c = np.broadcast_to(np.asarray(cell_area_km2, float), np.shape(units)).ravel()
    C = np.column_stack([np.asarray(covariates[k], float).ravel() for k in names])
    df = pd.DataFrame(C, columns=names); df["unit"] = flat_u; df["_area"] = area_c
    agg = df.groupby("unit")[names].mean()
    area = df.groupby("unit")["_area"].sum().reindex(agg.index)
    tot = pd.Series(totals).reindex(agg.index)
    y = np.log((tot / area.clip(lower=1e-9)).clip(lower=1e-3))
    rf = RandomForestRegressor(n_estimators=n_estimators, min_samples_leaf=min_samples_leaf, oob_score=True,
                               n_jobs=-1, random_state=random_state).fit(agg.to_numpy(), y.to_numpy())
    w = (np.exp(rf.predict(C)) * area_c).reshape(np.shape(units))
    pop = _redistribute(w, units, totals)
    return (pop, rf, dict(zip(names, rf.feature_importances_))) if return_model else pop


def allocation_accuracy(estimate, truth):
    """Share of the population placed in the correct cell: 1 − ½·Σ|est − true| / Σ true."""
    e, t = np.asarray(estimate, float), np.asarray(truth, float)
    return float(1 - 0.5 * np.abs(e - t).sum() / t.sum())


def intensity_dasymetric(units, totals, layers: dict, return_coef=False):
    """Additive intensity model for *extensive* quantities such as energy or water use.

    Fits unit totals as a non-negative combination of the unit sums of each layer
    (e.g. kWh = β₁·people + β₂·built-up m² + β₃·industrial floor area) with NNLS,
    predicts every cell with the same intensities, then redistributes so that each
    unit's total is preserved exactly. Unlike tree models it extrapolates linearly,
    and the coefficients are interpretable (kWh per person, kWh per m²)."""
    from scipy.optimize import nnls
    names = list(layers)
    U = np.unique(units)
    A = np.array([[np.asarray(layers[k])[units == u].sum() for k in names] for u in U], float)
    b = np.array([totals[u] for u in U], float)
    scale = A.max(0); scale[scale == 0] = 1
    coef, _ = nnls(A / scale, b)
    coef = coef / scale
    w = sum(c * np.asarray(layers[k], float) for c, k in zip(coef, names))
    est = _redistribute(w, units, totals)
    return (est, dict(zip(names, coef))) if return_coef else est
