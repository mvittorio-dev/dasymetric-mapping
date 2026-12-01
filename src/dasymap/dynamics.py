"""Population-dynamics indicators on gridded population."""
import numpy as np
import pandas as pd
from scipy import ndimage


def degree_of_urbanisation(pop_grid, cell_km2=1.0):
    """Simplified UN/Eurostat Degree of Urbanisation (stage-1 grid classification):
    2 = urban centre (≥1500/km², contiguous clusters ≥50,000), 1 = urban cluster
    (≥300/km², clusters ≥5,000), 0 = rural."""
    dens = np.asarray(pop_grid) / cell_km2
    out = np.zeros(dens.shape, int)
    for level, d_min, p_min in ((1, 300, 5000), (2, 1500, 50000)):
        # GHSL/DoU manual: urban clusters use 8-connectivity (diagonals count),
        # urban centres use 4-connectivity (shared edges only).
        structure = np.ones((3, 3), int) if level == 1 else None
        lab, n = ndimage.label(dens >= d_min, structure=structure)
        if n:
            sums = ndimage.sum(pop_grid, lab, index=np.arange(1, n + 1))
            keep = np.isin(lab, np.flatnonzero(sums >= p_min) + 1)
            out[keep] = level
    return out


def weighted_centroid(pop_grid):
    """Population-weighted centroid (row, col) — track its drift across epochs."""
    r, c = np.indices(pop_grid.shape)
    w = np.asarray(pop_grid, float); s = w.sum()
    return float((r * w).sum() / s), float((c * w).sum() / s)


def growth_by_class(pop_t0, pop_t1, classes, years, labels=None):
    """Annualised growth rate by class (e.g. Degree of Urbanisation at t0)."""
    labels = labels or {0: "rural", 1: "urban cluster", 2: "urban centre"}
    rows = []
    for k in np.unique(classes):
        m = classes == k
        p0, p1 = pop_t0[m].sum(), pop_t1[m].sum()
        rows.append({"class": labels.get(k, k), "pop_t0": p0, "pop_t1": p1,
                     "annual_growth_%": 100 * ((p1 / p0) ** (1 / years) - 1) if p0 > 0 else np.nan})
    return pd.DataFrame(rows).set_index("class")
