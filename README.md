# dasymetric-mapping

**Dasymetric mapping for any areal total: population from census tables, and also electricity, gas, water and other resource consumption from utility or service-area reports. Includes random-forest (WorldPop-style) and interpretable intensity models, plus population-dynamics indicators (Degree of Urbanisation, growth by settlement class, centroid drift).**

![CI](https://github.com/micvittorio-unh/dasymetric-mapping/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![demo](docs/figures/population_downscaling.png)

## Why this matters

Censuses report population by administrative unit. Disaster response, vaccination campaigns, flood-risk studies, energy access planning and humanitarian logistics need to know **where in the unit people actually live**. Global gridded products exist (WorldPop, GHS-POP, HRSL), but analysts often need to **rebuild them**. Common reasons are a newer census, finer local covariates, or a documented and reproducible method for a report.

## Methods

| Function | Approach |
|---|---|
| `areal_weighting` | Uniform density, the naive baseline |
| `binary_dasymetric` | People only in built-up cells (GHSL, WSF, building footprints) |
| `rf_dasymetric` | **Random forest** on unit-level log density → cell weights → redistribution (Stevens et al., 2015). Returns feature importance. |
| `intensity_dasymetric` | **Additive intensity model (NNLS)** for extensive quantities such as energy and water: interpretable coefficients (kWh per person, per m² built-up), linear extrapolation, exact totals |
| `redistribute` | Generic step that splits any total by any weight layer |
| `allocation_accuracy` | Share of people placed in the correct cell |
| `degree_of_urbanisation` | Simplified UN-endorsed **Degree of Urbanisation** grid classification (urban centre / cluster / rural) |
| `growth_by_class`, `weighted_centroid` | Annualised growth by class and **population-centroid drift** across epochs |

Every method is **mass-preserving**: the cells of each census unit sum exactly to its official count. The tests check this unit by unit.

The demo, with known ground truth:

```
Areal weighting            correctly allocated = 58.8%
Binary dasymetric          correctly allocated = 54.2%
Random-forest dasymetric   correctly allocated = 65.7%
```

The binary method's poor result is a useful lesson. A hard built-up mask misplaces people when the mask itself is noisy.

## Beyond population: energy and resource consumption

![energy](docs/figures/energy_dasymetric.png)

Utilities report electricity, gas and water use by service area, ZIP code or town. Decisions on heat-pump and EV-charging readiness, feeder upgrades, emissions inventories and drought planning need it at neighbourhood or grid-cell level. Residential use follows **people**, and commercial/industrial use follows **non-residential built space**, so the weights need both.

```bash
python examples/energy_consumption.py
```

```
Fitted intensities: {'population': 2538, 'built_up': 424105}   (true ≈ 2,500 and 400,000)
Areal weighting                        correctly allocated = 71.1%
Population-proportional                correctly allocated = 69.3%
RF dasymetric (covariates + pop)       correctly allocated = 75.8%
Intensity model (pop + built-up)       correctly allocated = 80.4%
```

Population-proportional allocation, the common default, is *worse than uniform* here because it ignores commercial and industrial load. Chaining the two models works well: first map population from the census, then use that population grid as a layer for energy.

The same code applies to water use, fuel sales, waste generation, emissions, or any additive quantity reported by areal unit.

## Quick start

```bash
pip install -e ".[dev]"
python examples/demo.py
```

```python
from dasymap import rf_dasymetric
pop_grid, model, importance = rf_dasymetric(unit_id_grid, census_totals_by_unit,
                                            {"night_lights": viirs, "built_up_fraction": ghsl,
                                             "dist_road": d_road, "slope": slope},
                                            return_model=True)
```

## Free covariates

GHSL built-up surface (JRC) · World Settlement Footprint (DLR) · VIIRS VNL night lights (EOG) · OpenStreetMap roads · Copernicus DEM · ESA WorldCover · Microsoft / Google Open Buildings. For admin boundaries, use geoBoundaries. For census tables, use national statistics offices or IPUMS International.

## Applications

Humanitarian and disaster response (people exposed to floods, cyclones and conflict), public-health micro-planning, electrification and SDG monitoring, urbanisation and migration studies, the population denominators used in crime-rate and risk analyses, and energy/water demand mapping for utilities and climate-action plans.

## Limitations

Unit-level models cannot fully extrapolate to cells denser than any unit's average (tree saturation). Finer census units and strong covariates such as building footprints help most. Always validate against a held-out finer census where one exists.

## References

- Stevens, F. R., Gaughan, A. E., Linard, C., & Tatem, A. J. (2015). Disaggregating census data for population mapping using random forests with remotely-sensed and ancillary data. *PLoS ONE*, 10(2), e0107042. https://doi.org/10.1371/journal.pone.0107042 — *Why here:* The WorldPop random-forest dasymetric method that `dasymetric.py` follows for population.
- Mennis, J. (2003). Generating surface models of population using dasymetric mapping. *The Professional Geographer*, 55(1), 31–42. https://doi.org/10.1111/0033-0124.10042 — *Why here:* Classic land-cover-weighted dasymetric mapping; the simple baseline the ML method is compared against.
- Lawson, C. L., & Hanson, R. J. (1974). *Solving Least Squares Problems*. Prentice-Hall. (NNLS algorithm, Ch. 23.) — *Why here:* The non-negative least squares algorithm used to fit per-class consumption intensities for energy and resource mapping.
- European Commission, FAO, ILO, OECD, UN-Habitat, & World Bank (2021). *Applying the Degree of Urbanisation: A Methodological Manual to Define Cities, Towns and Rural Areas for International Comparisons* (2021 ed.). Publications Office of the European Union. — *Why here:* The official Degree of Urbanisation rules (density and population thresholds, contiguity) implemented in `dynamics.py`.

## Citation and license

See [`CITATION.cff`](CITATION.cff). MIT-licensed.

---
Developed by **Michele Vittorio**, Center for Analytics, University of New Haven.
