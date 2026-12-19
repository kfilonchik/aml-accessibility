"""
05b_map_data_amsterdam.py

Prepares the Amsterdam Metropolitan Area (MRA) data of the ENHANCE atlas website
from the delivered analysis file output/geodata/TSI_ACCESS_index_MRA_NL.geojson
(one feature per four-digit postcode area, PC4, EPSG:28992).

The analysis is published as it was delivered: same fields, same values,
no recalculation. Only browser-delivery steps are applied:
  * text-typed numbers ("0.2037", "114") are cast to numbers, and the
    text "NA" becomes null;
  * geometry is reprojected to WGS84 and lightly simplified;
  * a representative point (lon/lat) is added for map labels.
Total_residence keeps its original values, including the -99997 code that
some postcode areas carry instead of a population count; the atlas shows
those as "not available" and leaves them out of population totals.

No municipality layer exists for this dataset, so none is produced.

Field descriptions (from the dataset's attribute description):
  postcode                              unique PC4 identifier
  Total_residence                       total residents in the postcode area
  MRA_access_to_population              population accessibility, before normalisation
  MRA_access_to_population_index_0_100  population accessibility index, rescaled 0-100
  number_of_participants                observed participants living in the area
  number_of_commuting_trips             observed commuting trips by those participants
  prop_car_trips / prop_PT_trips /
  prop_AT_trips / prop_others_trips     proportion of commuting trips by car / PT
                                        (bus, tram, metro, train) / active travel
                                        (walking, cycling) / other modes
  prop_household_without_car            proportion of households without a car
  TSI_index_0_100                       Travel Sustainability Index, rescaled 0-100

Output (output/website/data/amsterdam/):
  postcodes.geojson                 map layer
  MRA_TSI_access_postcodes.csv      DATA download (attributes, no geometry)
  TSI_ACCESS_index_MRA_NL.geojson   DATA download (original file, unchanged)
Page, assets and docs: 06_map_site.py.
"""

from __future__ import annotations

from shutil import copyfile

import geopandas as gpd
import pandas as pd

from config import OUTPUT, WEBSITE_DATA

SOURCE = OUTPUT / "geodata" / "TSI_ACCESS_index_MRA_NL.geojson"
OUT_DIR = WEBSITE_DATA / "amsterdam"

NUMERIC_FIELDS = [
    "postcode", "Total_residence",
    "MRA_access_to_population", "MRA_access_to_population_index_0_100",
    "number_of_participants", "number_of_commuting_trips",
    "prop_car_trips", "prop_PT_trips", "prop_AT_trips", "prop_others_trips",
    "prop_household_without_car", "TSI_index_0_100",
]
INTEGER_FIELDS = ["postcode", "Total_residence", "number_of_participants", "number_of_commuting_trips"]


def main() -> None:
    print("=" * 78)
    print("05b  Assemble website data: Amsterdam Metropolitan Area (PC4)")
    print("=" * 78)

    pc = gpd.read_file(SOURCE)
    print(f"  {SOURCE.name}: {len(pc)} postcode areas, CRS {pc.crs}")
    missing = set(NUMERIC_FIELDS) - set(pc.columns)
    if missing:
        raise ValueError(f"expected fields not found: {sorted(missing)}")
    if pc["postcode"].duplicated().any():
        raise ValueError("duplicated postcode")

    for col in NUMERIC_FIELDS:
        # Only "NA"/empty/null may become null; any other text raises.
        pc[col] = pd.to_numeric(pc[col].replace({"NA": None, "": None}), errors="raise")
        print(f"    {col:38s} nulls: {pc[col].isna().sum()}")
    for col in INTEGER_FIELDS:
        pc[col] = pc[col].astype("Int64")

    coded = (pc["Total_residence"] < 0).sum()
    print(f"    Total_residence negative codes kept as delivered: {coded} "
          f"{sorted(pc.loc[pc['Total_residence'] < 0, 'Total_residence'].unique().tolist())}")

    rep = pc.geometry.representative_point().to_crs("EPSG:4326")
    pc = pc.to_crs("EPSG:4326")
    pc["lon"] = rep.x.round(6)
    pc["lat"] = rep.y.round(6)
    pc["geometry"] = pc.geometry.simplify(0.0001, preserve_topology=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pc.drop(columns=["fid"], errors="ignore").to_file(
        OUT_DIR / "postcodes.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    pc.drop(columns=["geometry", "fid", "lon", "lat"], errors="ignore").to_csv(
        OUT_DIR / "MRA_TSI_access_postcodes.csv", index=False)
    copyfile(SOURCE, OUT_DIR / SOURCE.name)
    for name in ["postcodes.geojson", "MRA_TSI_access_postcodes.csv", SOURCE.name]:
        print(f"  Saved {OUT_DIR / name}")

    print("\n  Next: python 06_map_site.py (page, assets, docs)")
    print("\nDone.")


if __name__ == "__main__":
    main()
