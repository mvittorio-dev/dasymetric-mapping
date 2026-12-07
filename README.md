# dasymetric-mapping

Spreads a total reported by area (census population, or electricity, gas or water use reported by town or utility area) onto a grid, using covariates such as building footprints. Includes areal-weighting, binary, random-forest and interpretable intensity models, tools to validate the result against finer official counts, GIS outputs, and a few population-dynamics indicators such as the Degree of Urbanisation.

![CI](https://github.com/mvittorio-dev/dasymetric-mapping/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![Greater New Haven population grids](docs/figures/nh_population_maps.png)

*Greater New Haven, Connecticut, 2020 Census. Top left: each tract's count spread evenly over its land. Top right and bottom left: the same tract counts placed with building footprints. Bottom right: the official counts of 5,729 census blocks, which the models never saw.*

## Why

Censuses report population by administrative unit. Flood-risk studies, emergency planning, siting of clinics or shelters and energy planning need to know where inside the unit people live. Global gridded products exist (WorldPop, GHS-POP, Meta's HRSL), but analysts often need to rebuild them: a newer census, better local covariates, or a documented and reproducible method for a report.

The simplest approach, areal weighting, assumes people are spread evenly over each unit. That is rarely true. In a suburban tract most residents live along a few streets, while parks, marshes, reservoirs and industrial land hold almost nobody. Any count that depends on where people are inside the unit (people in a flood zone, people within reach of a service) inherits that error.

## Worked example: Greater New Haven, Connecticut (real data)

```bash
pip install -e ".[gis]"
python examples/new_haven_population.py          # about 20 s
```

**Area and data.** Twelve towns of New Haven County, from Milford to Madison: 459,944 residents in the 2020 Census, in 105 tracts, 350 block groups and 5,729 blocks. The covariates are 186,476 Microsoft building footprints, summarised on a 100 m grid (number of buildings and footprint area in three size classes), the share of each cell that is land, and distance to a major road. Flood zones are FEMA's Special Flood Hazard Areas, the areas with a 1% or greater chance of flooding in any year. Everything is in NAD83 / UTM zone 18N (EPSG:26918). The files are in [`data/new_haven_ct/`](data/new_haven_ct/) with sources and licences.

![Inputs](docs/figures/nh_inputs.png)

*Left: what the census gives at tract level. Centre: building footprint area per hectare, the main covariate; the dense grid of New Haven, West Haven and Milford and the much sparser pattern of Guilford, Madison and North Branford are visible. Right: the FEMA flood zone, which follows the shoreline, the salt marshes and the river valleys (West River, Mill River, Quinnipiac, Farm River).*

**Test design.** The methods receive only the 105 tract totals (or, in a harder test, only the 12 town totals). The results are then added up to block groups and blocks and compared with their official 2020 counts. The score is the share of residents placed in the correct zone, 1 − ½ Σ|estimate − official| / Σ official.

| Method (input: tract totals) | Correct block group | Correct block | Median error per block group |
|---|---|---|---|
| Areal weighting (even spread over land) | 81.8% | 63.9% | 29.7% |
| Built-up cells only (binary) | 89.3% | 75.8% | 16.4% |
| House-sized footprint area | 90.4% | **80.2%** | **12.3%** |
| Random forest (Stevens et al., 2015) | **90.7%** | 79.1% | 13.7% |

| Method (input: town totals only) | Correct tract | Correct block group | Correct block |
|---|---|---|---|
| Areal weighting | 77.5% | 70.4% | 57.0% |
| Built-up cells only | 84.9% | 81.4% | 71.0% |
| House-sized footprint area | **88.6%** | **85.2%** | **77.9%** |
| Random forest | 83.3% | 78.5% | 67.5% |

![Accuracy](docs/figures/nh_accuracy.png)

*Top: error per block group as a percentage of its official count (red: too many people placed there, blue: too few). With areal weighting, the large red block groups are the thinly settled parts of tracts (forest, reservoir, park and marsh land) that receive the tract's average density, and the blue ones are the dense streets that lose people to them. With the random forest 74% of block groups are within ±25% of their official count (areal weighting: 44%); the red ones left are mostly large, thinly populated block groups where a few hundred people make a big percentage. The scatter shows the same thing: grey points (areal weighting) spread far from the 1:1 line, blue points (random forest) cluster around it. Bottom: the accuracy table as bars.*

What the numbers say:

- Building footprints cut the error roughly in half. Median error per block group falls from 30% with areal weighting to 12-14%.
- The random forest and the simple house-footprint weight perform about the same with tract input. The forest learns from only 105 training examples (one per tract), and almost all of its signal comes from the building layers (importance: building count 0.70, large-building area 0.15, house area 0.10).
- With only 12 town totals the forest falls behind the plain footprint weight: 12 training examples are too few to learn a density model. A fixed, sensible weight is safer when the input units are few. This is a practical rule worth remembering, and it is why this package reports accuracy instead of assuming the more complex model wins.
- Accuracy at block level is lower for every method. That is partly real and partly the census: 2020 block counts carry deliberate noise from the Census Bureau's disclosure avoidance (differential privacy), so block groups are the fairer check.

### Implication 1: who lives in the flood zone

![Flood exposure](docs/figures/nh_flood_exposure.png)

*Top: the New Haven harbour shore (West Haven, New Haven, East Haven) with the FEMA flood zone outlined in red. With areal weighting (left) each tract's average density is spread evenly, including over the port, waterfront industrial land and marshes inside the flood line. With footprints (right) those areas are nearly empty and people sit where the houses are. Bottom: residents inside the flood zone by town.*

Counting residents inside the Special Flood Hazard Area with each grid:

| | Areal weighting | Random forest | Block reference |
|---|---|---|---|
| All 12 towns | 66,096 | 37,961 | 38,984 |
| New Haven | 15,962 | 7,752 | 5,335 |
| Milford | 11,857 | 7,477 | 8,362 |
| West Haven | 8,877 | 5,337 | 5,328 |

Areal weighting puts about 27,000 extra people (70% too many) in the flood zone, because flood zones are mostly marsh, river banks and waterfront industry, exactly the land where tract averages put people who are not there. An emergency manager sizing evacuation transport or shelters, or a planner estimating how many households a buyout or flood-insurance programme would reach, would be off by a large factor. The footprint-based grid gets within 3% of the block-based figure for the whole area. Town by town it still errs: in New Haven it overcounts by about 2,400. The largest overcounts are in cells with 2,000-5,000 m² of large-building footprint near the harbour and the Mill and Quinnipiac rivers, probably commercial and industrial buildings that look like housing to a model that only sees footprints.

The "block reference" is itself an estimate: each block's count spread evenly over the block. Blocks are small, so it is the best official yardstick, but coastal blocks that include marsh will still put some people in the flood zone who live on dry ground. The true figure is probably a little lower than all three columns.

This is the same reasoning behind published flood-exposure studies that use dasymetric population rather than raw census units (Maantay & Maroko, 2009; Wing et al., 2018; Smith et al., 2019).

### Implication 2: where services are needed, and where tract averages mislead

![Where areal weighting misplaces people, and Degree of Urbanisation](docs/figures/nh_where_and_urban.png)

*Left: areal weighting minus the block reference, per km². Red squares get people who are not there (parks, ridges, lake shores, industrial and waterfront land); blue squares lose people who are there (the dense streets next to them). The errors reach ±1,500 residents per km² in New Haven, Hamden and East Haven. Right: Degree of Urbanisation classes computed from the footprint-based grid.*

For a catchment question (how many people live within walking distance of a proposed clinic, bus line, cooling centre or polling place) the left map shows where a tract-average grid would mislead. The errors are largest exactly in the dense, mixed areas where such services go. A planner using tract averages would see demand in parks and on industrial waterfront and miss it in the blocks beside them.

The Degree of Urbanisation share by class changes less (urban centre 39% with areal weighting, 39% with the random forest, 40% with blocks). Classes based on 1 km cells and density thresholds are fairly robust; counts for small, irregular areas are not.

### GIS outputs from this example

In [`docs/sample_outputs/new_haven/`](docs/sample_outputs/new_haven/):

| File | Contents |
|---|---|
| `population_100m.tif` | bands `areal_weighting`, `built_up_cells`, `house_footprints`, `random_forest`, `block_reference`, `rf_minus_block_reference` (residents per 100 m cell), EPSG:26918 |
| `new_haven_results.gpkg` | layer `block_groups_accuracy` (official count, estimate and % error per method) and `towns_flood_exposure` (residents in the flood zone by method) |
| `accuracy.csv`, `flood_exposure_by_town.csv` | the tables above |

## Energy use: from town totals to the grid

```bash
python examples/energy_consumption.py
```

![Energy](docs/figures/energy_dasymetric.png)

Utilities and state programmes often publish electricity use by town or ZIP code. Grid upgrades, heat-pump and EV-charging plans and local emissions inventories need it by neighbourhood. Homes use electricity roughly in proportion to households; shops, offices, schools and factories in proportion to their floor space. So a map that spreads a town's total by population misses the commercial load.

This example runs on the same real layers, but the electricity use is **simulated**, because measured use by building or block is not public. Each cell gets 2020 housing units × 8,340 kWh a year (695 kWh per residential customer per month, the 2024 Connecticut average in EIA's *Average Monthly Bill, Residential* table) plus the floor area of its large buildings × 125 kWh per m² (11.6 kWh per square foot, the New England average in EIA's 2018 CBECS table C14), assuming 1.5 floors per large building, with random variation between cells. The methods only see the 12 town totals.

| Method (input: 12 town totals) | Correct 100 m cell | Correct block group | Median error per block group |
|---|---|---|---|
| Areal weighting | 44.7% | 68.0% | 45.8% |
| Population-proportional (random-forest population grid) | 51.8% | 76.4% | 40.7% |
| Intensity model: people + large-building footprint | **75.3%** | **93.6%** | **11.6%** |

The intensity model (`intensity_dasymetric`, non-negative least squares) fits one coefficient per layer from the town totals and recovers numbers that can be checked: 3,905 kWh per resident (the simulation averages 3,613) and 177 kWh per m² of large-building footprint (simulation: 187). The bottom-left map shows why the population-only map fails: it takes the load of downtown New Haven and of the commercial and industrial areas (blue, too little) and puts it on residential streets (red, too much). Chaining the two models works well: map population from the census first, then use that grid as one layer for energy. The same approach applies to water use, fuel sales, waste or emissions, any additive quantity reported by area.

Because the "truth" here is built from the same kind of layers the model uses, the 94% is an upper bound. With real meter data, building use, age, heating fuel and occupancy all add variation that footprints cannot see. Outputs: `docs/sample_outputs/new_haven/electricity_100m.tif` (MWh per year per cell, labelled as simulated) and `energy_accuracy.csv`.

## Methods

| Function | Approach |
|---|---|
| `areal_weighting` | Uniform density within each unit, the naive baseline (pass land fraction to `redistribute` to spread over land only) |
| `binary_dasymetric` | People only in built-up cells (GHSL, WSF, building footprints) |
| `rf_dasymetric` | Random forest on unit-level log density → cell weights → redistribution (Stevens et al., 2015). Accepts a land-area array so part-water cells get less weight. Returns feature importance. |
| `intensity_dasymetric` | Additive intensity model (NNLS) for extensive quantities such as energy and water: interpretable coefficients (kWh per person, per m² of floor), linear extrapolation, exact totals |
| `redistribute` | Generic step that splits any total by any weight layer |
| `dasymap.zones` | `grid_to_zones`, `zones_to_grid` (move values between the grid and irregular zones with a cell-zone crosswalk), `error_metrics` (allocation accuracy, MAE, RMSE, median % error, R²) |
| `dasymap.datasets` | `load_new_haven`, `block_reference_grid`, `compare_by` for the shipped Connecticut sample |
| `allocation_accuracy` | Share of people placed in the correct cell |
| `degree_of_urbanisation` | Simplified UN-endorsed Degree of Urbanisation grid classification (urban centre / cluster / rural) |
| `growth_by_class`, `weighted_centroid` | Annualised growth by class and population-centroid drift across epochs |

Every method is mass-preserving: the cells of each census unit sum exactly to its official count. The tests check this unit by unit.

## Synthetic test bed

`examples/demo.py` and `examples/gis_outputs.py` use a **synthetic** country (`make_country`) where the true population of every cell is known, which is useful for testing and teaching but says nothing about real accuracy.

```
Areal weighting            correctly allocated = 58.8%
Binary dasymetric          correctly allocated = 54.2%
Random-forest dasymetric   correctly allocated = 65.7%
```

Here the binary method does worst because the synthetic built-up mask is deliberately noisy: a hard mask puts people in the wrong cells whenever the mask itself is wrong. On real Connecticut footprints the binary method does much better (table above), which is a reminder that conclusions from synthetic data need checking on real data.

![Synthetic map](docs/figures/dasymetric_map.png)

`gis_outputs.py` writes the synthetic results to [`docs/sample_outputs/`](docs/sample_outputs/) (`population.tif`, `urbanisation.tif`, `census_units.gpkg`), placed at a made-up location in ETRS89-LAEA (EPSG:3035).

## Quick start

```bash
pip install -e ".[dev]"
pytest -q
python examples/new_haven_population.py
```

```python
from dasymap import rf_dasymetric
from dasymap.datasets import load_new_haven, compare_by

d = load_new_haven()
m = d["tract_idx"] >= 0
totals = d["blocks"].groupby("tract_idx").POP20.sum().to_dict()
covs = {k: d["covariates"][k][m] for k in ["bld_count", "bld_area_house_m2", "bld_area_large_m2", "land_frac"]}
grid = 0 * d["covariates"]["land_frac"]
grid[m] = rf_dasymetric(d["tract_idx"][m], totals, covs, cell_area_km2=0.01 * d["covariates"]["land_frac"][m])
print(compare_by(grid, d, "bg").head())        # estimate vs official 2020 count per block group
```

## Using the GIS files

GeoTIFFs are tiled and compressed with overviews, and every band is named. GeoPackages can hold several layers. Both open directly in ArcGIS Pro (Add Data or drag into the map), QGIS (Layer > Add Layer, or drag and drop) and GeoLibre, and in Python:

```python
import rasterio, geopandas as gpd
with rasterio.open("docs/sample_outputs/new_haven/population_100m.tif") as src:
    print(src.crs, src.descriptions)
print(gpd.list_layers("docs/sample_outputs/new_haven/new_haven_results.gpkg"))
```

The writers are in `dasymap.geoout` (`write_geotiff`, `write_vector`, `polygons_from_labels`), with map helpers (`draw_basemap`, `draw_overlay`, `add_scalebar`, `add_north_arrow`). They need `pip install ".[gis]"`.

## Using your own area

`scripts/build_new_haven_data.py` downloads 2020 TIGER/Line blocks, Microsoft footprints and FEMA flood zones and builds every file in `data/new_haven_ct/`. To use another US area, change the `TOWNS` list and county code. Elsewhere, the same pieces exist openly: national census tables and geoBoundaries for units; Microsoft or Google Open Buildings and OpenStreetMap for footprints; GHSL built-up surface, World Settlement Footprint, VIIRS night lights, ESA WorldCover and Copernicus DEM as further covariates.

## Limitations

- Unit-level models cannot fully extrapolate to cells denser than any unit's average (tree saturation), and they need enough units to learn from: with 12 towns the random forest was worse than a fixed footprint weight.
- Footprints do not say what a building is used for. Large waterfront offices, hospitals and warehouses get residents they do not have; this is the main error left in New Haven. A land-use or address layer would fix much of it.
- Footprint vintage (2012-2020 imagery) and the census date (April 2020) do not match exactly; new subdivisions or demolitions add error.
- 2020 block counts include differential-privacy noise. Block-level accuracy here is a lower bound on the real accuracy.
- Accuracy depends on the place. Twelve Connecticut towns with good footprints are not a guarantee for rural areas, informal settlements or places with many multi-storey buildings. Always validate against a held-out finer census where one exists, as done here.
- FEMA flood zones are regulatory 1% lines, not a hydraulic model, and ignore future sea-level rise and pluvial flooding.

## Data and licences

The code is MIT-licensed. The Connecticut sample combines public-domain US Census Bureau TIGER/Line 2020 data, Microsoft US Building Footprints (ODbL 1.0, so the derived building bands are ODbL too) and FEMA National Flood Hazard Layer data (public domain, retrieved through Esri's USA Flood Hazard Areas service under Esri's terms). Details, vintages and caveats are in [`data/new_haven_ct/README.md`](data/new_haven_ct/README.md).

## Learning with this repo

If you are studying population geography or spatial data science, this repo doubles as a course module: dasymetric methods and how to validate them, why simple weights can beat a random forest, and what the results mean for flood exposure and services. The questions and exercises are in [LEARNING.md](LEARNING.md), with answer sketches you can open after trying them. Corrections and better answers are welcome.

## References

- Stevens, F. R., Gaughan, A. E., Linard, C., & Tatem, A. J. (2015). Disaggregating census data for population mapping using random forests with remotely-sensed and ancillary data. *PLoS ONE*, 10(2), e0107042. https://doi.org/10.1371/journal.pone.0107042
  The WorldPop random-forest dasymetric method that `rf_dasymetric` follows.
- Mennis, J. (2003). Generating surface models of population using dasymetric mapping. *The Professional Geographer*, 55(1), 31–42. https://doi.org/10.1111/0033-0124.10042
  Classic land-cover-weighted dasymetric mapping; the simple baselines here follow its logic.
- Maantay, J., & Maroko, A. (2009). Mapping urban risk: Flood hazards, race, & environmental justice in New York. *Applied Geography*, 29(1), 111–124. https://doi.org/10.1016/j.apgeog.2008.08.002
  Shows, for New York City, that census-unit counts misstate who lives in flood zones and that dasymetric population changes the answer; the motivation for the flood-exposure analysis.
- Wing, O. E. J., Bates, P. D., Smith, A. M., Sampson, C. C., Johnson, K. A., Fargione, J., & Morefield, P. (2018). Estimates of present and future flood risk in the conterminous United States. *Environmental Research Letters*, 13(3), 034023. https://doi.org/10.1088/1748-9326/aaac65
  US-wide flood exposure computed with a dasymetric population grid, and compared with exposure inside FEMA's mapped zones.
- Smith, A., Bates, P. D., Wing, O., Sampson, C., Quinn, N., & Neal, J. (2019). New estimates of flood exposure in developing countries using high-resolution population data. *Nature Communications*, 10, 1814. https://doi.org/10.1038/s41467-019-09282-y
  Shows that flood-exposure totals change substantially with the resolution of the population grid, the effect seen in the New Haven example.
- Lawson, C. L., & Hanson, R. J. (1974). *Solving Least Squares Problems*. Prentice-Hall. (NNLS algorithm, Ch. 23.)
  The non-negative least squares algorithm used to fit consumption intensities.
- European Commission, FAO, ILO, OECD, UN-Habitat, & World Bank (2021). *Applying the Degree of Urbanisation: A Methodological Manual to Define Cities, Towns and Rural Areas for International Comparisons* (2021 ed.). Publications Office of the European Union. https://doi.org/10.2785/706535
  The official Degree of Urbanisation rules implemented in `dynamics.py`.
- U.S. Energy Information Administration. *2024 Average Monthly Bill – Residential* (Electric Sales, Revenue, and Average Price, table 5a). https://www.eia.gov/electricity/sales_revenue_price/pdf/table_5a.pdf
  Source of the 695 kWh per month Connecticut residential average used in the energy simulation.
- U.S. Energy Information Administration. *2018 Commercial Buildings Energy Consumption Survey*, Table C14: Electricity consumption and expenditure intensities, 2018. https://www.eia.gov/consumption/commercial/data/2018/ce/pdf/c14.pdf
  Source of the 11.6 kWh per square foot New England commercial intensity used in the energy simulation.

Data sources (US Census Bureau 2020 TIGER/Line, Microsoft US Building Footprints, FEMA NFHL) are cited in [`data/new_haven_ct/README.md`](data/new_haven_ct/README.md).

## Citation and license

See [`CITATION.cff`](CITATION.cff). MIT-licensed code; data licences as above.

---
Maintained by Michele Vittorio.
