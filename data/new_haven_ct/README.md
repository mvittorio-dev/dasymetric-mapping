# Greater New Haven, Connecticut: real sample data

Small, ready-to-use extract for the worked examples. It covers 12 towns of New Haven County (Milford, Orange, West Haven, Woodbridge, New Haven, Hamden, North Haven, East Haven, Branford, North Branford, Guilford, Madison): 459,944 residents in the 2020 Census, 105 tracts, 350 block groups and 5,729 blocks. Every tract lies inside one town.

All layers use NAD83 / UTM zone 18N (EPSG:26918), in metres. The grid has 100 m cells (1 hectare), 335 rows by 496 columns, north-up.

`scripts/build_new_haven_data.py` downloads the sources and rebuilds every file here (about 150 MB of downloads, under a minute of processing). The examples and tests only read these files and need no network.

## Files

| File | Contents |
|---|---|
| `covariates_100m.tif` | float32 bands: `land_frac` (share of the cell that is land inside a census block, from a 10 m rasterisation), `bld_count` (footprints whose centroid is in the cell), `bld_area_small_m2` (footprints under 40 m², mostly sheds and garages), `bld_area_house_m2` (40 to 400 m², mostly houses), `bld_area_large_m2` (over 400 m²: apartment blocks, shops, schools, factories), `dist_major_road_m` (distance to an interstate, US or state route), `sfha_frac` (share of the cell's land inside a FEMA Special Flood Hazard Area) |
| `zones_100m.tif` | int32 bands: `tract_idx` and `town_idx`, the tract and town holding most of the cell's land; -1 where the cell has no land in the study area. Tract GEOIDs and town names are in the file tags, in index order |
| `blocks.csv` | one row per 2020 census block: `GEOID20`, block group `bg`, `tract`, `town`, `POP20` (total population), `HOUSING20` (housing units), land and water area, and `land_px` (number of 10 m land pixels used in the crosswalk) |
| `block_cell_crosswalk.csv.gz` | `block_idx`, `cell` (row × 496 + column), `land_px`: how many 10 m land pixels of each block fall in each 100 m cell. Used to add grid estimates up to blocks, block groups and tracts, and to build the block reference grid |
| `boundaries.gpkg` | layers `towns`, `tracts`, `block_groups`, `study_area` (land parts dissolved from 2020 blocks, simplified by 15 m, with 2020 counts), and the basemap layers `basemap_land` (2020 cartographic boundary towns), `basemap_water` (TIGER area water), `major_roads`, `flood_sfha` (Special Flood Hazard Area dissolved by zone and simplified by 10 m) |

## Sources and licences

| Data | Source | Licence |
|---|---|---|
| 2020 census blocks with POP20 and HOUSING20, county subdivisions, area water, primary and secondary roads | US Census Bureau, 2020 TIGER/Line Shapefiles (https://www2.census.gov/geo/tiger/TIGER2020/) | Public domain (US Government work) |
| Basemap land outline | US Census Bureau, 2020 cartographic boundary file `cb_2020_09_cousub_500k` | Public domain |
| Building footprints (aggregated into the `bld_*` bands) | Microsoft US Building Footprints, release 2 (https://github.com/microsoft/USBuildingFootprints), file `Connecticut.geojson.zip`; 186,476 footprints in the study bounding box | Open Database License (ODbL) 1.0. The `bld_*` bands are a derived database and are shared under ODbL 1.0: "Contains Microsoft US Building Footprints data, © Microsoft, ODbL" |
| Special Flood Hazard Areas (`sfha_frac`, `flood_sfha`) | FEMA National Flood Hazard Layer (zones with SFHA_TF = 'T': A, AE, AH, AO, VE), queried from Esri's "USA Flood Hazard Areas" feature service (Living Atlas, source "FEMA, Esri") | FEMA data are public domain; the Esri service is provided under Esri's terms of use. For regulatory work download the effective NFHL from FEMA's Map Service Center |

The repository's MIT licence covers the code, not these data. If you redistribute the building bands, keep the ODbL notice.

## Limits worth knowing

* The census counts are the 2020 Decennial Census (P1 total population), which the Census Bureau protected with differential privacy. Block counts carry deliberate noise; block groups and tracts are much more accurate. That is why the examples treat block groups as the main check and blocks as a finer, noisier one.
* Footprint vintage: Microsoft says footprints in its 2019-2020 update area come from 2019-2020 imagery and the rest from older imagery averaging about 2012. Buildings built or demolished since then are missing or extra.
* Footprints are not classified by use. The size classes are a rough proxy: some large footprints are apartment buildings and some house-sized ones are shops.
* Flood zones are FEMA's 1%-annual-chance zones on the maps in force when the service was queried (December 2026). They are regulatory lines, not a flood model, and do not include future sea-level rise.
* The tract or town of a 100 m cell is the one holding most of its land. The grid still sums exactly to each official tract count, but a boundary cell's people are all credited to one tract. Adding the grid back up to tracts through the crosswalk recovers 99.4% of people in the right tract (median error 0.8% per tract), so this snapping costs well under one point of the accuracies reported in the examples.
