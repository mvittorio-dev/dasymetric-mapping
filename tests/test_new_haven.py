"""Tests for the zone crosswalk helpers and the shipped Greater New Haven sample."""
import numpy as np
import pytest

from dasymap import redistribute
from dasymap.zones import error_metrics, grid_to_zones, zones_to_grid


def test_grid_zone_roundtrip_conserves_totals():
    # 2x2 grid; zone 0 covers cell 0 and half of cell 1, zone 1 the rest
    cell = np.array([0, 1, 1, 2, 3]); zone = np.array([0, 0, 1, 1, 1]); w = np.array([4, 2, 2, 4, 4])
    g = zones_to_grid([60.0, 100.0], cell, zone, w, (2, 2))
    assert np.isclose(g.sum(), 160)
    assert np.allclose(g.ravel(), [40, 20 + 20, 40, 40])
    back = grid_to_zones(g, cell, zone, w)
    assert np.allclose(back, [60, 100])


def test_error_metrics_perfect_and_shifted():
    t = np.array([10.0, 20.0, 30.0])
    assert error_metrics(t, t)["allocation_accuracy"] == 1.0
    m = error_metrics(np.array([20.0, 10.0, 30.0]), t)
    assert np.isclose(m["allocation_accuracy"], 1 - 0.5 * 20 / 60)
    assert np.isclose(m["mae"], 20 / 3)


@pytest.fixture(scope="module")
def nh():
    pytest.importorskip("rasterio")
    from dasymap.datasets import load_new_haven
    return load_new_haven()


def test_new_haven_sample_is_consistent(nh):
    b = nh["blocks"]
    assert b.POP20.sum() == 459_944                       # 2020 Census, 12 towns
    assert b.tract.nunique() == 105 and b.bg.nunique() == 350 and len(b) == 5729
    assert b.groupby("tract").town.nunique().max() == 1   # tracts nest in towns
    xw = nh["crosswalk"]
    assert (xw.groupby("block_idx").land_px.sum() == b.set_index("block_idx").land_px[xw.block_idx.unique()]).all()
    assert (b.loc[b.POP20 > 0, "land_px"] > 0).all()      # every populated block is on the grid
    land = nh["covariates"]["land_frac"]
    assert land.min() >= 0 and land.max() <= 1
    assert str(nh["crs"]).endswith("26918")


def test_block_reference_grid_preserves_every_block(nh):
    from dasymap.datasets import block_reference_grid, to_blocks
    ref = block_reference_grid(nh)
    assert np.isclose(ref.sum(), 459_944)
    # going back to blocks is exact only for blocks that do not share cells; totals always match
    assert np.isclose(to_blocks(ref, nh).sum(), 459_944)


def test_footprint_dasymetric_beats_areal_weighting_on_real_data(nh):
    from dasymap.datasets import compare_by
    cov, tract = nh["covariates"], nh["tract_idx"]
    m = tract >= 0
    totals = nh["blocks"].groupby("tract_idx").POP20.sum().to_dict()
    out = {}
    for name, w in {"aw": cov["land_frac"], "house": cov["bld_area_house_m2"] + 1e-3 * cov["land_frac"]}.items():
        g = np.zeros(tract.shape); g[m] = redistribute(w[m], tract[m], totals); out[name] = g
        # mass preserved tract by tract
        got = np.bincount(tract[m], weights=g[m])
        assert np.allclose(got, [totals[i] for i in range(len(got))])
    acc = {k: error_metrics(*compare_by(g, nh, "bg")[["estimate", "official"]].T.to_numpy())["allocation_accuracy"]
           for k, g in out.items()}
    assert acc["house"] > acc["aw"] + 0.05


def test_map_helpers_draw(nh, tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from dasymap.geoout import add_north_arrow, add_scalebar, draw_basemap
    fig, ax = plt.subplots()
    draw_basemap(ax, nh["gpkg"])
    add_scalebar(ax, 5); add_north_arrow(ax)
    fig.savefig(tmp_path / "m.png"); plt.close(fig)
    assert (tmp_path / "m.png").stat().st_size > 1000
