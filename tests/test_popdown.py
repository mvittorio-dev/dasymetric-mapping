import numpy as np
from dasymap import (allocation_accuracy, areal_weighting, binary_dasymetric, degree_of_urbanisation, growth_by_class,
                     make_country, rf_dasymetric, weighted_centroid)


def test_mass_preserving_per_unit():
    C = make_country(60, n_units=20, seed=1)
    for est in (areal_weighting(C["units"], C["totals"]),
                binary_dasymetric(C["units"], C["totals"], C["built"]),
                rf_dasymetric(C["units"], C["totals"], C["covariates"], n_estimators=50)):
        for u, t in C["totals"].items():
            assert np.isclose(est[C["units"] == u].sum(), t)


def test_rf_beats_areal_weighting():
    C = make_country(80, n_units=40, seed=3)
    rf = rf_dasymetric(C["units"], C["totals"], C["covariates"], n_estimators=100)
    assert allocation_accuracy(rf, C["pop"]) > allocation_accuracy(areal_weighting(C["units"], C["totals"]), C["pop"]) + 0.03


def test_degree_of_urbanisation():
    g = np.full((20, 20), 10.0); g[5:10, 5:10] = 3000   # 25 cells × 3000 = 75k
    d = degree_of_urbanisation(g)
    assert (d[5:10, 5:10] == 2).all() and d[0, 0] == 0


def test_centroid_and_growth():
    g = np.zeros((5, 5)); g[1, 3] = 1
    assert weighted_centroid(g) == (1.0, 3.0)
    t = growth_by_class(np.ones(4), 2 * np.ones(4), np.array([0, 0, 1, 1]), years=1)
    assert np.allclose(t["annual_growth_%"], 100)


def test_redistribute_generic_quantity():
    from dasymap import redistribute
    u = np.array([[0, 0], [1, 1]]); w = np.array([[1, 3], [0, 0]])
    est = redistribute(w, u, {0: 100.0, 1: 10.0})
    assert np.allclose(est, [[25, 75], [5, 5]])


def test_intensity_dasymetric_recovers_coefficients():
    from dasymap import intensity_dasymetric
    rng = np.random.default_rng(0)
    units = np.repeat(np.arange(40), 50).reshape(40, 50)
    pop = rng.gamma(2, 50, units.shape); floor = rng.gamma(1, 200, units.shape)
    energy = 2500 * pop + 100 * floor
    totals = {u: energy[units == u].sum() for u in range(40)}
    est, coef = intensity_dasymetric(units, totals, {"pop": pop, "floor": floor}, return_coef=True)
    assert abs(coef["pop"] / 2500 - 1) < 0.01 and abs(coef["floor"] / 100 - 1) < 0.05
    assert np.allclose(est, energy)
