"""Build the Greater New Haven (Connecticut) sample shipped in data/new_haven_ct/.

This script needs the network and about 150 MB of downloads; the examples and tests do
not run it, they read the small files it writes. Run it again to rebuild or to change
the study area:

    python scripts/build_new_haven_data.py --raw /tmp/dasymap_raw

Sources (all fetched by this script):
  * US Census Bureau, 2020 TIGER/Line shapefiles for Connecticut: blocks with the 2020
    Census counts (POP20, HOUSING20), county subdivisions (towns), area water for New
    Haven County, primary and secondary roads; 2020 cartographic boundary towns (500k)
    for the basemap. Public domain (US Government work).
  * Microsoft US Building Footprints (v2, Connecticut). ODbL 1.0.
  * FEMA National Flood Hazard Layer, Special Flood Hazard Area polygons (SFHA_TF = 'T'),
    queried from Esri's "USA Flood Hazard Areas" feature service. FEMA data are public
    domain; the Esri service is used under Esri's terms of use.

Outputs (EPSG:26918, NAD83 / UTM zone 18N, metres; 100 m grid):
  covariates_100m.tif   float32 bands: land_frac, bld_count, bld_area_small_m2 (<40 m2),
                        bld_area_house_m2 (40-400 m2), bld_area_large_m2 (>400 m2),
                        dist_major_road_m, sfha_frac
  zones_100m.tif        int32 bands: tract_idx, town_idx (majority of the cell's land; -1 off-land)
  blocks.csv            one row per 2020 block in the study area with POP20, HOUSING20, ids
  block_cell_crosswalk.csv.gz   land area (in 10 m pixels) of each block inside each 100 m cell
  boundaries.gpkg       layers: towns, tracts, block_groups, study_area, basemap_land,
                        basemap_water, major_roads, flood_sfha
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

TOWNS = ["Milford", "Orange", "West Haven", "Woodbridge", "New Haven", "Hamden", "North Haven",
         "East Haven", "Branford", "North Branford", "Guilford", "Madison"]
CRS = "EPSG:26918"
CELL, SUB = 100.0, 10            # 100 m cells, each split into 10 x 10 pixels of 10 m
TIGER = "https://www2.census.gov/geo/tiger/"
FILES = {
    "blocks": TIGER + "TIGER2020/TABBLOCK20/tl_2020_09_tabblock20.zip",
    "cousub": TIGER + "TIGER2020/COUSUB/tl_2020_09_cousub.zip",
    "cousub_cb": TIGER + "GENZ2020/shp/cb_2020_09_cousub_500k.zip",
    "water": TIGER + "TIGER2020/AREAWATER/tl_2020_09009_areawater.zip",
    "roads": TIGER + "TIGER2020/PRISECROADS/tl_2020_09_prisecroads.zip",
    "buildings": "https://minedbuildings.z5.web.core.windows.net/legacy/usbuildings-v2/Connecticut.geojson.zip",
}
FLOOD = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/"
         "USA_Flood_Hazard_Reduced_Set_gdb/FeatureServer/0/query")


def fetch(url, raw: pathlib.Path) -> pathlib.Path:
    path = raw / url.rsplit("/", 1)[1]
    if not path.exists():
        print("downloading", url)
        urllib.request.urlretrieve(url, path)
    return path


def fetch_flood(bounds_ll, raw: pathlib.Path):
    import geopandas as gpd
    path = raw / "fema_sfha_study_area.geojson"
    if not path.exists():
        feats, offset = [], 0
        while True:
            q = dict(where="SFHA_TF='T'", geometry=json.dumps(dict(zip(["xmin", "ymin", "xmax", "ymax"], bounds_ll),
                                                                spatialReference={"wkid": 4326})),
                     geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects",
                     outFields="FLD_ZONE,ZONE_SUBTY,DFIRM_ID", outSR=4326, f="geojson",
                     resultOffset=offset, resultRecordCount=200, orderByFields="OBJECTID",
                     maxAllowableOffset=0.00002, geometryPrecision=6)
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(FLOOD + "?" + urllib.parse.urlencode(q), timeout=300) as r:
                        page = json.load(r)
                    break
                except urllib.error.HTTPError as e:      # the service times out now and then
                    print("  retrying after", e); time.sleep(5 * (attempt + 1))
            else:
                raise RuntimeError("flood service did not answer")
            feats += page["features"]
            print(f"  flood polygons: {len(feats)}")
            if len(page["features"]) < 200:
                break
            offset += 200
        path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    return gpd.read_file(path)


def main():
    import geopandas as gpd
    import rasterio
    from rasterio import features
    from rasterio.transform import from_origin
    from scipy import ndimage

    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/tmp/dasymap_raw", help="download cache folder")
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parents[1] / "data" / "new_haven_ct"))
    a = ap.parse_args()
    raw, out = pathlib.Path(a.raw), pathlib.Path(a.out)
    raw.mkdir(parents=True, exist_ok=True); out.mkdir(parents=True, exist_ok=True)
    src = {k: fetch(u, raw) for k, u in FILES.items()}

    # ---- towns, blocks, tracts ------------------------------------------------------------
    cs = gpd.read_file(src["cousub"]).to_crs(CRS)
    towns = cs[(cs.COUNTYFP == "009") & cs.NAME.isin(TOWNS)][["NAME", "GEOID", "geometry"]]
    towns = towns.rename(columns={"NAME": "town", "GEOID": "town_geoid"}).reset_index(drop=True)
    b = gpd.read_file(src["blocks"], where="COUNTYFP20='009'").to_crs(CRS)
    pts = gpd.GeoDataFrame(b[["GEOID20"]], crs=4326, geometry=gpd.points_from_xy(
        b.INTPTLON20.astype(float), b.INTPTLAT20.astype(float))).to_crs(CRS)
    j = gpd.sjoin(pts, towns[["town", "geometry"]], how="left", predicate="within")
    b["town"] = j["town"].groupby(level=0).first()
    b["tract"] = b.GEOID20.str[:11]
    keep_tracts = b.loc[b.town.notna(), "tract"].unique()
    b = b[b.tract.isin(keep_tracts)].copy()
    b["town"] = b.groupby("tract")["town"].transform(lambda s: s.dropna().iloc[0])   # tracts nest in towns here
    b["bg"] = b.GEOID20.str[:12]
    b = b.sort_values("GEOID20").reset_index(drop=True)
    b["block_idx"] = np.arange(len(b))
    tract_ids = np.sort(b.tract.unique()); town_ids = TOWNS
    b["tract_idx"] = np.searchsorted(tract_ids, b.tract)
    b["town_idx"] = b.town.map({t: i for i, t in enumerate(town_ids)})
    print(f"{len(b)} blocks, {len(tract_ids)} tracts, {b.bg.nunique()} block groups, pop {b.POP20.sum():,}")

    # ---- grid -------------------------------------------------------------------------------
    x0, y0, x1, y1 = b.total_bounds
    x0, y0 = np.floor(x0 / CELL) * CELL - CELL, np.floor(y0 / CELL) * CELL - CELL
    x1, y1 = np.ceil(x1 / CELL) * CELL + CELL, np.ceil(y1 / CELL) * CELL + CELL
    nr, nc = int((y1 - y0) / CELL), int((x1 - x0) / CELL)
    T = from_origin(x0, y1, CELL, CELL)
    Tf = from_origin(x0, y1, CELL / SUB, CELL / SUB)
    fine = (nr * SUB, nc * SUB)
    print("grid", nr, "x", nc)

    water = gpd.read_file(src["water"]).to_crs(CRS)
    land_blocks = b[b.ALAND20 > 0]
    blk = features.rasterize(zip(land_blocks.geometry, land_blocks.block_idx), out_shape=fine, transform=Tf,
                             fill=-1, dtype="int32")
    wmask = features.rasterize(((g, 1) for g in water.geometry), out_shape=fine, transform=Tf, fill=0, dtype="uint8")
    blk[wmask == 1] = -1
    # populated blocks that vanished at 10 m (very small or all water) keep their interior point
    present = np.zeros(len(b), bool); present[np.unique(blk[blk >= 0])] = True
    for i in np.flatnonzero(~present & (b.POP20.to_numpy() > 0)):
        x, y = pts.set_index("GEOID20").geometry[b.GEOID20[i]].coords[0]
        r, c = rasterio.transform.rowcol(Tf, x, y)
        blk[r, c] = i
    print("populated blocks restored from interior point:", int((~present & (b.POP20 > 0)).sum()))

    rr, cc = np.nonzero(blk >= 0)
    bi = blk[rr, cc]
    cell = (rr // SUB) * nc + (cc // SUB)
    xw = pd.DataFrame({"block_idx": bi, "cell": cell}).value_counts().rename("land_px").reset_index()
    xw = xw.sort_values(["block_idx", "cell"]).reset_index(drop=True)
    b["land_px"] = b.block_idx.map(xw.groupby("block_idx").land_px.sum()).fillna(0).astype(int)

    def coarse_sum(a):
        return a.reshape(nr, SUB, nc, SUB).sum(axis=(1, 3))

    land_frac = coarse_sum((blk >= 0).astype("float32")) / SUB**2

    def majority(idx_of_block):
        lab = np.where(blk >= 0, idx_of_block[np.clip(blk, 0, None)], -1)
        t = pd.DataFrame({"cell": cell, "lab": lab[rr, cc]}).value_counts().reset_index()
        t = t.sort_values(["cell", "count"], ascending=[True, False]).drop_duplicates("cell")
        z = np.full(nr * nc, -1, "int32"); z[t.cell.to_numpy()] = t.lab.to_numpy()
        return z.reshape(nr, nc)

    tract_idx = majority(b.tract_idx.to_numpy())
    town_idx = majority(b.town_idx.to_numpy())

    # ---- buildings ----------------------------------------------------------------------------
    ll = gpd.GeoSeries([gpd.GeoSeries(b.geometry, crs=CRS).union_all().envelope], crs=CRS).to_crs(4326).total_bounds
    bld = gpd.read_file(f"/vsizip/{src['buildings']}/Connecticut.geojson", bbox=tuple(ll)).to_crs(CRS)
    bld["area"] = bld.area
    print(f"{len(bld):,} building footprints in the bounding box")
    cent = bld.geometry.centroid
    r, c = rasterio.transform.rowcol(T, cent.x.to_numpy(), cent.y.to_numpy())
    r, c = np.asarray(r), np.asarray(c)
    ok = (r >= 0) & (r < nr) & (c >= 0) & (c < nc)
    count = np.zeros((nr, nc), "float32"); np.add.at(count, (r[ok], c[ok]), 1)
    cls = np.digitize(bld.area.to_numpy(), [40, 400])        # 0 small, 1 house-sized, 2 large
    bands = {}
    for k, name in enumerate(["bld_area_small_m2", "bld_area_house_m2", "bld_area_large_m2"]):
        sel = cls == k
        fp = features.rasterize(((g, 1) for g in bld.geometry[sel]), out_shape=fine, transform=Tf, fill=0,
                                dtype="uint8", all_touched=False)
        bands[name] = coarse_sum(fp.astype("float32")) * (CELL / SUB) ** 2

    roads = gpd.read_file(src["roads"]).to_crs(CRS)
    roads = roads[roads.MTFCC.isin(["S1100", "S1200"])].clip(gpd.GeoSeries(b.geometry, crs=CRS).union_all().envelope.buffer(5000))
    rmask = features.rasterize(((g, 1) for g in roads.geometry), out_shape=(nr, nc), transform=T, fill=0,
                               dtype="uint8", all_touched=True)
    dist_road = ndimage.distance_transform_edt(rmask == 0) * CELL

    flood = fetch_flood(ll, raw).to_crs(CRS)
    flood["geometry"] = flood.geometry.make_valid()
    flood = flood[flood.geom_type.isin(["Polygon", "MultiPolygon", "GeometryCollection"])]
    fz = features.rasterize(((g, 1) for g in flood.geometry), out_shape=fine, transform=Tf, fill=0, dtype="uint8")
    sfha_frac = coarse_sum(((fz == 1) & (blk >= 0)).astype("float32")) / SUB**2

    cov = {"land_frac": land_frac, "bld_count": count, **bands, "dist_major_road_m": dist_road, "sfha_frac": sfha_frac}
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
    from dasymap.geoout import write_geotiff, write_vector
    tags = {"source": "US Census 2020 TIGER/Line; Microsoft US Building Footprints (ODbL); FEMA NFHL via Esri",
            "crs_note": "NAD83 / UTM 18N, metres", "cell_size_m": CELL}
    write_geotiff(out / "covariates_100m.tif", np.stack([cov[k] for k in cov]).astype("float32"), T, CRS,
                  band_names=list(cov), tags=tags)
    write_geotiff(out / "zones_100m.tif", np.stack([tract_idx, town_idx]).astype("int32"), T, CRS, nodata=-1,
                  band_names=["tract_idx", "town_idx"], tags={**tags, "tract_ids": ",".join(tract_ids),
                                                               "town_names": ",".join(town_ids)})
    cols = ["block_idx", "GEOID20", "bg", "tract", "tract_idx", "town", "town_idx", "POP20", "HOUSING20",
            "ALAND20", "AWATER20", "land_px"]
    b[cols].to_csv(out / "blocks.csv", index=False)
    xw.to_csv(out / "block_cell_crosswalk.csv.gz", index=False)

    # ---- vector layers -----------------------------------------------------------------------
    gpkg = out / "boundaries.gpkg"
    gpkg.unlink(missing_ok=True)
    lb = b[b.ALAND20 > 0]
    tol = 15
    tracts = lb.dissolve("tract", aggfunc={"POP20": "sum", "HOUSING20": "sum", "town": "first"}).reset_index()
    tracts["POP20"] = tracts.tract.map(b.groupby("tract").POP20.sum())
    tracts["tract_idx"] = np.searchsorted(tract_ids, tracts.tract)
    bgs = lb.dissolve("bg", aggfunc={"tract": "first"}).reset_index()
    bgs["POP20"] = bgs.bg.map(b.groupby("bg").POP20.sum()); bgs["HOUSING20"] = bgs.bg.map(b.groupby("bg").HOUSING20.sum())
    tw = lb.dissolve("town").reset_index()[["town", "geometry"]]
    tw["POP20"] = tw.town.map(b.groupby("town").POP20.sum())
    tw["town_idx"] = tw.town.map({t: i for i, t in enumerate(town_ids)})
    study = gpd.GeoDataFrame({"name": ["Greater New Haven study area"]}, geometry=[lb.union_all()], crs=CRS)
    for name, g in [("towns", tw), ("tracts", tracts), ("block_groups", bgs), ("study_area", study)]:
        g = g.copy(); g["geometry"] = g.geometry.simplify(tol).buffer(0)
        g["area_km2"] = g.area / 1e6
        write_vector(g, gpkg, name)
    view = gpd.GeoSeries([study.geometry.iloc[0].envelope.buffer(4000)], crs=CRS)
    cb = gpd.read_file(src["cousub_cb"]).to_crs(CRS).clip(view)
    land = gpd.GeoDataFrame({"name": ["Connecticut (land)"]}, geometry=[cb.union_all().simplify(25)], crs=CRS)
    write_vector(land, gpkg, "basemap_land")
    wv = water.clip(view)
    wv = wv[wv.area > 20000][["FULLNAME", "MTFCC", "geometry"]]
    wv["geometry"] = wv.geometry.simplify(15)
    write_vector(wv, gpkg, "basemap_water")
    roads = roads.clip(view)[["FULLNAME", "RTTYP", "MTFCC", "geometry"]]
    roads["geometry"] = roads.geometry.simplify(20)
    write_vector(roads, gpkg, "major_roads")
    fl = flood.clip(study.geometry.iloc[0].buffer(0), keep_geom_type=True).dissolve("FLD_ZONE").reset_index()[["FLD_ZONE", "geometry"]]
    fl["geometry"] = fl.geometry.simplify(10).buffer(0)
    write_vector(fl, gpkg, "flood_sfha")
    for p in sorted(out.iterdir()):
        print(f"{p.name:32s} {p.stat().st_size / 1e6:6.2f} MB")


if __name__ == "__main__":
    main()
