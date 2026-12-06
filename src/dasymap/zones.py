"""Move values between a grid and irregular zones (blocks, block groups, tracts) with a
cell-zone crosswalk, and score estimates against official counts.

A crosswalk is three equal-length arrays: ``cell`` (flat index into the grid), ``zone``
(integer zone id) and ``weight`` (the land area of that zone inside that cell, in any
unit). The New Haven sample ships one at 10 m precision for 2020 census blocks.
"""
from __future__ import annotations

import numpy as np


def grid_to_zones(grid, cell, zone, weight, n_zones=None):
    """Sum a gridded count into zones.

    Each cell's value is split among the zones that overlap it in proportion to their
    land area inside the cell (uniform density inside a cell). Returns an array indexed
    by zone id."""
    g = np.asarray(grid, float).ravel()
    cell, zone, weight = np.asarray(cell), np.asarray(zone), np.asarray(weight, float)
    cell_land = np.bincount(cell, weights=weight, minlength=g.size)
    share = np.divide(weight, cell_land[cell], out=np.zeros_like(weight), where=cell_land[cell] > 0)
    return np.bincount(zone, weights=g[cell] * share, minlength=n_zones or zone.max() + 1)


def zones_to_grid(values, cell, zone, weight, shape):
    """Spread zone totals onto the grid in proportion to each zone's land area per cell.

    This is areal weighting from the zones; with small zones such as census blocks it is
    the usual way to build a fine reference grid for validation."""
    v = np.asarray(values, float)
    cell, zone, weight = np.asarray(cell), np.asarray(zone), np.asarray(weight, float)
    zone_land = np.bincount(zone, weights=weight, minlength=v.size)
    share = np.divide(weight, zone_land[zone], out=np.zeros_like(weight), where=zone_land[zone] > 0)
    out = np.bincount(cell, weights=v[zone] * share, minlength=int(np.prod(shape)))
    return out.reshape(shape)


def error_metrics(estimate, truth):
    """Accuracy of zone or cell estimates against official counts.

    allocation_accuracy  share of people placed in the right zone, 1 - ½·Σ|e-t| / Σt
    mae, rmse            mean absolute and root-mean-square error, in people per zone
    median_ape_%         median absolute percentage error over zones with t > 0
    r2                   1 - SSE / SST
    """
    e, t = np.asarray(estimate, float), np.asarray(truth, float)
    d = e - t
    pos = t > 0
    return {"allocation_accuracy": float(1 - 0.5 * np.abs(d).sum() / t.sum()),
            "mae": float(np.abs(d).mean()), "rmse": float(np.sqrt((d ** 2).mean())),
            "median_ape_%": float(np.median(np.abs(d[pos]) / t[pos]) * 100),
            "r2": float(1 - (d ** 2).sum() / ((t - t.mean()) ** 2).sum())}
