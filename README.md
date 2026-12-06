# dasymetric-mapping

Spreads an areal total onto a grid using covariates: census population, but also electricity, gas or water use reported by utility area. It has random-forest and interpretable intensity models, plus a few population-dynamics indicators such as the Degree of Urbanisation.

![CI](https://github.com/mvittorio-dev/dasymetric-mapping/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![demo](docs/figures/population_downscaling.png)

## Background

Censuses report population by administrative unit. Disaster response, vaccination campaigns, flood-risk studies, energy access planning and humanitarian logistics need to know where in the unit people actually live. Global gridded products exist (WorldPop, GHS-POP, HRSL), but analysts often need to rebuild them. Common reasons are a newer census, finer local covariates, or a documented and reproducible method for a report.

## Methods

| Function | Approach |
|---|---|
| `areal_weighting` | Uniform density, the naive baseline |
| `binary_dasymetric` | People only in built-up cells (GHSL, WSF, building footprints) |
| `rf_dasymetric` | Random forest on unit-level log density → cell weights → redistribution (Stevens et al., 2015). Returns feature importance. |
| `intensity_dasymetric` | Additive intensity model (NNLS) for extensive quantities such as energy and water: interpretable coefficients (kWh per person, per m² built-up), linear extrapolation, exact totals |
| `redistribute` | Generic step that splits any total by any weight layer |
| `allocation_accuracy` | Share of people placed in the correct cell |
| `degree_of_urbanisation` | Simplified UN-endorsed Degree of Urbanisation grid classification (urban centre / cluster / rural) |
| `growth_by_class`, `weighted_centroid` | Annualised growth by class and population-centroid drift across epochs |

Every method is mass-preserving: the cells of each census unit sum exactly to its official count. The tests check this unit by unit.

The demo, with known ground truth:

```
Areal weighting            correctly allocated = 58.8%
Binary dasymetric          correctly allocated = 54.2%
Random-forest dasymetric   correctly allocated = 65.7%
```

The binary method does worst: a hard built-up mask puts people in the wrong cells whenever the mask itself is wrong.

## Beyond population: energy and resource consumption

![energy](docs/figures/energy_dasymetric.png)

Utilities report electricity, gas and water use by service area, ZIP code or town. Decisions on heat-pump and EV-charging readiness, feeder upgrades, emissions inventories and drought planning need it at neighbourhood or grid-cell level. Residential use follows people, and commercial/industrial use follows non-residential built space, so the weights need both.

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

GHSL built-up surface (JRC), World Settlement Footprint (DLR), VIIRS VNL night lights (EOG), OpenStreetMap roads, Copernicus DEM, ESA WorldCover, Microsoft / Google Open Buildings. For admin boundaries, use geoBoundaries. For census tables, use national statistics offices or IPUMS International.

## Applications

Humanitarian and disaster response (people exposed to floods, cyclones and conflict), public-health micro-planning, electrification and SDG monitoring, urbanisation and migration studies, the population denominators used in crime-rate and risk analyses, and energy/water demand mapping for utilities and climate-action plans.

## Limitations

Unit-level models cannot fully extrapolate to cells denser than any unit's average (tree saturation). Finer census units and strong covariates such as building footprints help most. Always validate against a held-out finer census where one exists.

## Maps and GIS files

`python examples/gis_outputs.py` writes the results as standard GIS files and draws the map below. Copies are in [`docs/sample_outputs/`](docs/sample_outputs/) (synthetic country on a 1 km grid, placed in ETRS89-LAEA, EPSG:3035).

![map](docs/figures/dasymetric_map.png)

| File | Contents |
|---|---|
| [`population.tif`](docs/sample_outputs/population.tif) | bands: rf_dasymetric, areal_weighting, true_population (people per cell) |
| [`urbanisation.tif`](docs/sample_outputs/urbanisation.tif) | Degree of Urbanisation class (0 rural, 1 urban cluster, 2 urban centre) |
| [`census_units.gpkg`](docs/sample_outputs/census_units.gpkg) | census-unit polygons with the official total and the RF estimate per unit |

GeoTIFFs are tiled and compressed with overviews, and every band is named. GeoPackages can hold several layers. Both open directly in ArcGIS Pro (drag into the map or Add Data), QGIS (Layer > Add Layer, or drag and drop) and GeoLibre, and in Python:

```python
import rasterio
with rasterio.open("docs/sample_outputs/population.tif") as src:
    print(src.crs, src.descriptions)
    band1 = src.read(1)
import geopandas as gpd
print(gpd.list_layers("docs/sample_outputs/census_units.gpkg"))
gdf = gpd.read_file("docs/sample_outputs/census_units.gpkg")
```

The writers are in `dasymap.geoout` (`write_geotiff`, `write_vector`, `polygons_from_labels`) if you want the same outputs from your own data. They need `pip install ".[gis]"` (rasterio, geopandas, pyarrow).

## References

- Stevens, F. R., Gaughan, A. E., Linard, C., & Tatem, A. J. (2015). Disaggregating census data for population mapping using random forests with remotely-sensed and ancillary data. *PLoS ONE*, 10(2), e0107042. https://doi.org/10.1371/journal.pone.0107042
  The WorldPop random-forest dasymetric method that `dasymetric.py` follows for population.
- Mennis, J. (2003). Generating surface models of population using dasymetric mapping. *The Professional Geographer*, 55(1), 31–42. https://doi.org/10.1111/0033-0124.10042
  Classic land-cover-weighted dasymetric mapping; the simple baseline the ML method is compared against.
- Lawson, C. L., & Hanson, R. J. (1974). *Solving Least Squares Problems*. Prentice-Hall. (NNLS algorithm, Ch. 23.)
  The non-negative least squares algorithm used to fit per-class consumption intensities for energy and resource mapping.
- European Commission, FAO, ILO, OECD, UN-Habitat, & World Bank (2021). *Applying the Degree of Urbanisation: A Methodological Manual to Define Cities, Towns and Rural Areas for International Comparisons* (2021 ed.). Publications Office of the European Union. https://doi.org/10.2785/706535
  The official Degree of Urbanisation rules (density and population thresholds, contiguity) implemented in `dynamics.py`.

## Citation and license

See [`CITATION.cff`](CITATION.cff). MIT-licensed.

---
Maintained by Michele Vittorio.
