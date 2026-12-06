"""Load the real sample shipped with the repository: Greater New Haven, Connecticut.

Twelve towns of New Haven County (459,944 residents in the 2020 Census): 5,729 census
blocks, 350 block groups and 105 tracts, with building-footprint covariates and FEMA
flood zones on a 100 m grid in NAD83 / UTM zone 18N (EPSG:26918). See
``data/new_haven_ct/README.md`` for sources and licences, and
``scripts/build_new_haven_data.py`` for how the files were made.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pandas as pd

DATA_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "new_haven_ct"


def load_new_haven(path=None):
    """Return a dict with grids, tables and the path of the boundary GeoPackage.

    keys: covariates (dict of 2-D arrays), tract_idx, town_idx (2-D int, -1 off land),
    tract_ids, town_names, transform, crs, blocks (DataFrame), crosswalk (DataFrame with
    block_idx, cell, land_px), gpkg (path), shape.
    Requires rasterio (``pip install ".[gis]"``)."""
    import rasterio
    d = pathlib.Path(path) if path else DATA_DIR
    if not (d / "covariates_100m.tif").exists():
        raise FileNotFoundError(f"New Haven sample not found in {d}; run scripts/build_new_haven_data.py")
    with rasterio.open(d / "covariates_100m.tif") as s:
        cov = {n: s.read(i + 1).astype(float) for i, n in enumerate(s.descriptions)}
        transform, crs = s.transform, s.crs
    with rasterio.open(d / "zones_100m.tif") as s:
        tract_idx, town_idx = s.read(1), s.read(2)
        tags = s.tags()
    blocks = pd.read_csv(d / "blocks.csv", dtype={"GEOID20": str, "bg": str, "tract": str})
    xw = pd.read_csv(d / "block_cell_crosswalk.csv.gz")
    return {"covariates": cov, "tract_idx": tract_idx, "town_idx": town_idx,
            "tract_ids": tags["tract_ids"].split(","), "town_names": tags["town_names"].split(","),
            "transform": transform, "crs": crs, "blocks": blocks, "crosswalk": xw,
            "gpkg": d / "boundaries.gpkg", "shape": tract_idx.shape}


def block_reference_grid(data, column="POP20"):
    """Block counts spread over the 100 m grid by each block's land area (the finest
    official reference available; blocks are often smaller than a cell)."""
    from .zones import zones_to_grid
    xw = data["crosswalk"]
    return zones_to_grid(data["blocks"][column].to_numpy(), xw.cell, xw.block_idx, xw.land_px, data["shape"])


def to_blocks(grid, data):
    """Sum a 100 m grid into the 2020 census blocks (array in block_idx order)."""
    from .zones import grid_to_zones
    xw = data["crosswalk"]
    return grid_to_zones(grid, xw.cell, xw.block_idx, xw.land_px, n_zones=len(data["blocks"]))


def compare_by(grid, data, level, column="POP20"):
    """Estimate vs official count per block, block group, tract or town.

    level: "GEOID20" (blocks), "bg", "tract" or "town". Returns a DataFrame with
    columns official, estimate, error, pct_error."""
    b = data["blocks"]
    est = pd.Series(to_blocks(grid, data)).groupby(b[level].to_numpy()).sum()
    off = b[column].groupby(b[level].to_numpy()).sum()
    out = pd.DataFrame({"official": off, "estimate": est})
    out["error"] = out.estimate - out.official
    out["pct_error"] = np.where(out.official > 0, 100 * out.error / out.official.where(out.official > 0), np.nan)
    return out
