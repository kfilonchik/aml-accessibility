"""
08_paper_maps.py

Publication maps of the Lisbon Metropolitan Area (AML) in the style of the
ENHANCE atlas (src/website): Positron-like base map in the atlas colours
(land #f4f5f3, water #dfe6ec), units filled at 88 % opacity with white
outlines, dark municipality lines, bold upper-case municipality names with a
white halo, the atlas colour classes (indicators.js) and a white legend box
inside the map. The base map is drawn from OSM vectors, so the PDF stays sharp.

Figures (output/figures/, PDF + 600 dpi PNG):
    map_aml_networks        (a) road network, (b) public transport network: AML
    map_aml_transit         public transport network of the AML, (b) above as a single map
    map_extended_networks   (a)-(b) as above, (c)-(d) across the AML and its
                            75 km buffer (the routing extent)
    map_accessibility       PT accessibility index: (a) parishes, (b) BGRI
    map_tsi_accessibility   (a) TSI, (b) PT accessibility index, by parish (AML);
                            (c) TSI, (d) accessibility index, by PC4 postcode
                            (Amsterdam Metropolitan Area, MRA)
    map_tsi_accessibility_by_index  the same four maps by index: (a) TSI Lisbon, (b) TSI
                            Amsterdam, (c) accessibility Lisbon, (d) accessibility Amsterdam
    map_tsi_components      TSI inputs by parish: (a) active, (b) PT,
                            (c) car share, (d) zero-car ownership

Inputs: municipality boundaries and labels from 06a (output/website/data/
lisbon/), parish and BGRI results from 05, BGRI polygons (AML + buffer), the
OSM extracts from 02 (roads, rail, water; Portugal land from the districts,
cached in output/cache/) and the GTFS feeds of config.FEEDS (bus, metro, light
rail, ferry). Rail is drawn from OSM alignments (railway=rail, no yards or
sidings), since the CP feed has no shapes.txt.

MRA panels: postcode results from output/geodata/TSI_ACCESS_index_MRA_NL.geojson
(as delivered, see 06b); municipality boundaries and the Dutch land area from
PDOK / Kadaster "Bestuurlijke gebieden" (WFS), water and major roads from the
Geofabrik OSM extracts of Noord-Holland and Flevoland. They are downloaded
once and cached in output/cache/nl/ (mra_base.gpkg holds the clipped layers).
"""

from __future__ import annotations

import urllib.request
import zipfile

import geopandas as gpd
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio
from matplotlib.gridspec import GridSpec
from shapely.geometry import LineString

from config import (
    BGRI_BUFFER_PATH, BGRI_PATH, CRS_PT, DATA, FEEDS, FIGS_DIR, GTFS_ZIPS, OSM_PBF_AML_PATH,
    OSM_PBF_FULL_PATH, OUTPUT, WEBSITE_DATA,
)

LISBON_DATA = WEBSITE_DATA / "lisbon"
PARISH_RESULTS = DATA / "AML_accessibility_parishes.geojson"
BGRI_RESULTS = DATA / "AML_accessibility_bgri.geojson"
CACHE = OUTPUT / "cache"
PORTUGAL_LAND = CACHE / "portugal_land.gpkg"

# Amsterdam Metropolitan Area (MRA)
CRS_NL = "EPSG:28992"
MRA_RESULTS = OUTPUT / "geodata" / "TSI_ACCESS_index_MRA_NL.geojson"
NL_CACHE = CACHE / "nl"
MRA_BASE = NL_CACHE / "mra_base.gpkg"
PDOK_WFS = ("https://service.pdok.nl/kadaster/bestuurlijkegebieden/wfs/v1_0?service=WFS&version=2.0.0"
            "&request=GetFeature&typeNames=bestuurlijkegebieden:{}&outputFormat=application/json"
            "&srsName=EPSG:28992")
GEOFABRIK = "https://download.geofabrik.de/europe/netherlands/{0}/{0}-latest.osm.pbf"
NL_PROVINCES = ["noord-holland", "flevoland"]

BUS_FEEDS = ["cmet", "carris_municipal", "cascais", "barreiro_bus"]

# ── style: ENHANCE atlas (src/website: app.js layer paint, atlas.css, indicators.js) ──
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 5.5, "legend.fontsize": 4.8,
    "pdf.fonttype": 42, "ps.fonttype": 42,
})

LAND = "#f4f5f3"           # atlas background (tuned Positron)
WATER = "#dfe6ec"          # atlas water
CONTEXT_ROAD = "#ffffff"   # Positron roads: white on the land colour
CONTEXT_CASING = "#dcdcd8"
UNIT_ALPHA = 0.88          # atlas units-fill opacity
MUNI_EDGE = "#27303a"      # atlas munis-line, opacity 0.6
LABEL_INK = "#1f2933"      # atlas muni-labels
INK, INK2, INK3 = "#1f2328", "#4b535c", "#7b838c"
RULE2 = "#d2d4d0"          # atlas legend border
MISSING = "#c4c8ce"        # atlas MISSING_COLOR
HALO = [pe.withStroke(linewidth=1.2, foreground="white")]

# Roads: importance shown by darkness and width.  (label, OSM classes, colour, lw AML, lw buffer)
ROADS = [
    ("Tertiary",  ["tertiary"],                   "#c9c9c9", 0.18, 0.10),
    ("Secondary", ["secondary"],                  "#969696", 0.28, 0.16),
    ("Primary",   ["primary"],                    "#f4a582", 0.45, 0.28),
    ("Trunk",     ["trunk", "trunk_link"],        "#d6604d", 0.70, 0.45),
    ("Motorway",  ["motorway", "motorway_link"],  "#7b1d1d", 0.95, 0.60),
]
BUS, METRO, RAIL, LRT, FERRY = "#d9a441", "#b0306e", "#1b6e4f", "#6a51a3", "#2f6fb0"
FERRY_DASH = (0, (3, 1.5))

# Atlas classes (indicators.js): breaks and ColorBrewer palettes, low -> high.
PAL = {
    "RdBu8":   ["#b2182b", "#d6604d", "#f4a582", "#fddbc7", "#d1e5f0", "#92c5de", "#4393c3", "#2166ac"],
    "BuPu9":   ["#f7fcfd", "#e0ecf4", "#bfd3e6", "#9ebcda", "#8c96c6", "#8c6bb1", "#88419d", "#810f7c", "#4d004b"],
    "Blues8":  ["#f7fbff", "#deebf7", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#084594"],
    "OrRd8":   ["#fff7ec", "#fee8c8", "#fdd49e", "#fdbb84", "#fc8d59", "#ef6548", "#d7301f", "#990000"],
    "Greens8": ["#f7fcf5", "#e5f5e0", "#c7e9c0", "#a1d99b", "#74c476", "#41ab5d", "#238b45", "#005a32"],
    "BuGn8":   ["#f7fcfd", "#e5f5f9", "#ccece6", "#99d8c9", "#66c2a4", "#41ae76", "#238b45", "#005824"],
}
METRICS = {   # field -> (legend title, as in the atlas legends; breaks; palette)
    "access_raw_normalized": ("Accessibility index (0–100)", [10, 20, 30, 40, 50, 60, 70, 80], PAL["BuPu9"]),
    "TSI":          ("Travel Sustainability Index",  [12.5, 25, 37.5, 50, 62.5, 75, 87.5], PAL["RdBu8"]),
    "pct_active":   ("Active travel share (%)",      [5, 10, 15, 20, 30, 40, 50], PAL["Greens8"]),
    "pct_pt":       ("Public transport share (%)",   [5, 10, 15, 20, 25, 30, 40], PAL["Blues8"]),
    "pct_car":      ("Car share (%)",                [20, 30, 40, 50, 60, 70, 80], PAL["OrRd8"]),
    "pct_zero_car": ("Zero-car ownership (%)",       [10, 20, 30, 40, 50, 60, 70], PAL["BuGn8"]),
}
# MRA fields share the AML legends and classes.
METRICS["TSI_index_0_100"] = METRICS["TSI"]
METRICS["MRA_access_to_population_index_0_100"] = METRICS["access_raw_normalized"]
# Municipality label nudges (km) where names collide in the dense core.
LABEL_NUDGE_KM = {"Amadora": (-3.0, 0.6), "Moita": (1.2, 1.0), "Barreiro": (-0.6, -1.0),
                  # MRA
                  "Purmerend": (-2.5, 0.0), "Edam-Volendam": (2.5, 2.0), "Oostzaan": (-2.0, 0.6),
                  "Landsmeer": (1.0, -0.8), "Waterland": (2.5, 1.8), "Wijdemeren": (-3.0, 0.8),
                  "Hilversum": (1.5, -1.0), "Gooise Meren": (-0.5, 1.2), "Huizen": (0.8, 0.0),
                  "Blaricum": (1.2, -0.8), "Diemen": (-0.5, 0.4), "Bloemendaal": (-1.2, 2.2),
                  "Haarlem": (0.8, -0.4), "Heemstede": (0.0, -0.4), "Ouder-Amstel": (1.8, 0.6),
                  "Amstelveen": (-0.8, -0.3)}


# ── data ────────────────────────────────────────────────────────────────────

def dissolve(path) -> gpd.GeoSeries:
    cells = gpd.read_file(path, columns=["BGRI2021"]).to_crs(CRS_PT)
    return gpd.GeoSeries([cells.buffer(0).union_all().simplify(25)], crs=CRS_PT)


def portugal_land() -> gpd.GeoSeries:
    """Mainland Portugal: union of the 18 OSM districts (they follow the coast)."""
    if not PORTUGAL_LAND.exists():
        print("    Building Portugal land from OSM districts (cached afterwards) …")
        districts = pyogrio.read_dataframe(OSM_PBF_FULL_PATH, layer="multipolygons", columns=["name"],
                                           where="boundary='administrative' AND admin_level='6'")
        land = gpd.GeoSeries([districts.to_crs(CRS_PT).buffer(0).union_all().simplify(25)], crs=CRS_PT)
        CACHE.mkdir(parents=True, exist_ok=True)
        land.to_file(PORTUGAL_LAND)
    return gpd.read_file(PORTUGAL_LAND).geometry


def padded(bounds, left=0.0, right=0.0, bottom=0.0, top=0.0):
    xmin, ymin, xmax, ymax = bounds
    w, h = xmax - xmin, ymax - ymin
    return xmin - left * w, ymin - bottom * h, xmax + right * w, ymax + top * h


def load_base() -> dict:
    print("  Boundaries, land and water …")
    munis = gpd.read_file(LISBON_DATA / "municipalities.geojson").to_crs(CRS_PT)
    labels = gpd.read_file(LISBON_DATA / "municipality_labels.geojson").to_crs(CRS_PT)
    aml, buffer = dissolve(BGRI_PATH), dissolve(BGRI_BUFFER_PATH)
    water = pyogrio.read_dataframe(OSM_PBF_AML_PATH, layer="multipolygons", columns=["natural"],
                                   where="natural IN ('water','bay')").to_crs(CRS_PT)
    water = water[water.area > 2e5]
    study = gpd.GeoSeries([aml.union_all().union(buffer.union_all())], crs=CRS_PT)

    def region(land: gpd.GeoSeries) -> gpd.GeoSeries:
        """Land plus the water inside its convex hull (keeps bridges and ferries)."""
        hull = land.union_all().convex_hull
        return gpd.GeoSeries([land.union_all().union(water.clip(hull).union_all())], crs=CRS_PT)

    return {"munis": munis, "labels": labels, "aml": aml, "study": study, "water": water,
            "land": portugal_land(), "aml_region": region(aml), "study_region": region(study),
            # extra sea on the left of the AML maps holds the legend
            "aml_extent": padded(aml.total_bounds, left=0.28, right=0.02, bottom=0.03, top=0.03),
            "units_clip": aml,
            "study_extent": padded(study.total_bounds, left=0.03, right=0.03, bottom=0.015, top=0.015)}


def aspect(extent) -> float:
    return (extent[2] - extent[0]) / (extent[3] - extent[1])


def download(url: str, out) -> None:
    if not out.exists():
        print(f"    Downloading {url} …")
        out.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, out)


def build_mra_base(units: gpd.GeoDataFrame) -> None:
    """Clip PDOK boundaries and OSM water/roads to the MRA surroundings; cache as one GeoPackage."""
    print("    Building the MRA base map (cached afterwards) …")
    for layer in ("Gemeentegebied", "Landgebied"):
        download(PDOK_WFS.format(layer), NL_CACHE / f"{layer}.json")
    for prov in NL_PROVINCES:
        download(GEOFABRIK.format(prov), NL_CACHE / f"{prov}.osm.pbf")
    frame = gpd.GeoSeries([units.union_all().envelope.buffer(25_000, join_style="mitre")], crs=CRS_NL)

    gm = gpd.read_file(NL_CACHE / "Gemeentegebied.json").to_crs(CRS_NL)
    munis = gm[gm.intersects(frame.iloc[0])][["naam", "geometry"]].rename(columns={"naam": "Municipality"})
    land = gpd.read_file(NL_CACHE / "Landgebied.json").to_crs(CRS_NL).clip(frame)

    def osm(layer, columns, where):
        parts = [pyogrio.read_dataframe(NL_CACHE / f"{p}.osm.pbf", layer=layer, columns=columns, where=where,
                                        mask=frame.to_crs(4326).iloc[0]) for p in NL_PROVINCES]
        return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326).to_crs(CRS_NL)

    water = osm("multipolygons", ["natural"], "natural IN ('water','bay')")
    water = water[water.area > 2e5]
    water = gpd.GeoDataFrame(geometry=[water.buffer(0).union_all().intersection(frame.iloc[0])], crs=CRS_NL)
    classes = [c for _, cs, *_ in ROADS for c in cs]
    roads = osm("lines", ["highway"], "highway IN ({})".format(",".join(f"'{c}'" for c in classes)))
    roads = clip_lines(roads, frame)

    for name, gdf in [("munis", munis), ("land", land[["geometry"]]), ("water", water),
                      ("roads", roads[["highway", "geometry"]])]:
        gdf.to_file(MRA_BASE, layer=name, driver="GPKG")


def load_mra() -> tuple[dict, gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """MRA base layers, postcode results and roads."""
    print("  MRA: postcodes, municipalities, land and water …")
    units = gpd.read_file(MRA_RESULTS).to_crs(CRS_NL)
    for col in METRICS:
        if col in units and not pd.api.types.is_numeric_dtype(units[col]):   # delivered as text, "NA" for missing (see 06b)
            units[col] = pd.to_numeric(units[col].replace({"NA": None, "": None}), errors="raise")
    if not MRA_BASE.exists():
        build_mra_base(units)
    layer = lambda name: gpd.read_file(MRA_BASE, layer=name)
    water = layer("water")
    # Units on land only: the large lakes (IJsselmeer, Markermeer, Gooimeer) show as water, as in the AML.
    lakes = water.explode(index_parts=False)
    lakes = lakes[lakes.area > 5e6]
    land_only = gpd.GeoSeries([units.union_all().difference(lakes.union_all())], crs=CRS_NL)
    # MRA municipalities: most of their land is covered by postcode areas; drawn on that land only.
    munis = layer("munis")
    munis["geometry"] = munis.buffer(0)
    on_land = munis.difference(lakes.union_all())
    munis = munis[on_land.intersection(land_only.iloc[0]).area > 0.5 * on_land.area].copy()
    # Labels on the largest land piece, boundaries only where they cross postcode land (not over lakes).
    labels = munis.copy()
    labels["geometry"] = munis.intersection(land_only.iloc[0]).apply(
        lambda g: max(getattr(g, "geoms", [g]), key=lambda p: p.area)).representative_point()
    munis = gpd.GeoDataFrame(geometry=munis.boundary.intersection(land_only.buffer(100).iloc[0]), crs=CRS_NL)
    munis = munis.explode(index_parts=False)
    munis = munis[munis.geom_type == "LineString"]
    # Tight extent around the postcode land (an opening drops the thin dike strips in the IJsselmeer);
    core = land_only.buffer(-300).buffer(300)
    extent = padded(core.total_bounds, left=0.015, right=0.015, top=0.02, bottom=0.02)
    base = {"munis": munis, "labels": labels, "water": water, "land": layer("land").geometry,
            "aml_extent": extent, "units_clip": land_only, "label_size": 3.6}
    return base, units, layer("roads")


def load_roads() -> gpd.GeoDataFrame:
    classes = [c for _, cs, *_ in ROADS for c in cs]
    where = "highway IN ({})".format(",".join(f"'{c}'" for c in classes))
    return pyogrio.read_dataframe(OSM_PBF_AML_PATH, layer="lines", columns=["highway"],
                                  where=where).to_crs(CRS_PT)


def load_rail() -> gpd.GeoDataFrame:
    """Running lines only: no yards, sidings or crossovers, no industrial branches."""
    rail = pyogrio.read_dataframe(OSM_PBF_AML_PATH, layer="lines", columns=["other_tags"],
                                  where="railway = 'rail'").to_crs(CRS_PT)
    tags = rail["other_tags"].fillna("")
    keep = ~tags.str.contains('"service"=>') & ~tags.str.contains('"usage"=>"industrial"')
    return rail[keep]


def gtfs_table(feed: str, name: str, **kw) -> pd.DataFrame:
    with zipfile.ZipFile(GTFS_ZIPS / FEEDS[feed]) as z:
        with z.open(name) as f:
            return pd.read_csv(f, **kw)


def gtfs_shapes(feed: str) -> gpd.GeoDataFrame:
    df = gtfs_table(feed, "shapes.txt", dtype={"shape_id": str}).sort_values(["shape_id", "shape_pt_sequence"])
    lines = [LineString(zip(g["shape_pt_lon"], g["shape_pt_lat"]))
             for _, g in df.groupby("shape_id", sort=False) if len(g) >= 2]
    return gpd.GeoDataFrame(geometry=lines, crs="EPSG:4326").to_crs(CRS_PT)


def gtfs_stations(feed: str) -> gpd.GeoDataFrame:
    df = gtfs_table(feed, "stops.txt").dropna(subset=["stop_lat", "stop_lon"])
    if "location_type" in df and (df["location_type"] == 1).any():
        df = df[df["location_type"] == 1]
    df = df.drop_duplicates(subset=["stop_lat", "stop_lon"])
    return gpd.GeoDataFrame(geometry=gpd.points_from_xy(df["stop_lon"], df["stop_lat"]),
                            crs="EPSG:4326").to_crs(CRS_PT)


def load_transit() -> dict:
    print("  Public transport (GTFS + OSM rail) …")
    rail = load_rail()
    stations = pd.concat([gtfs_stations("train"), gtfs_stations("fertagus")], ignore_index=True)
    stations = stations[stations.distance(rail.union_all()) < 150]
    return {
        "bus": pd.concat([gtfs_shapes(f) for f in BUS_FEEDS], ignore_index=True),
        "metro": gtfs_shapes("metro"), "lrt": gtfs_shapes("mts"), "ferry": gtfs_shapes("boat_2"),
        "rail": rail, "stations": stations, "metro_stations": gtfs_stations("metro"),
    }


# ── map furniture (atlas look) ──────────────────────────────────────────────

def draw_basemap(ax, base, roads=None):
    """Positron in the atlas colours: sea, land, inland water, faint major roads."""
    ax.set_facecolor(WATER)
    base["land"].plot(ax=ax, color=LAND, edgecolor="none", zorder=0)
    base["water"].plot(ax=ax, color=WATER, edgecolor="none", zorder=0.5)
    if roads is not None:
        major = roads[roads["highway"].isin(["motorway", "trunk", "primary"])]
        major.plot(ax=ax, color=CONTEXT_CASING, linewidth=0.55, zorder=0.6)
        major.plot(ax=ax, color=CONTEXT_ROAD, linewidth=0.3, zorder=0.7)


def draw_munis(ax, base, *, labels=True, lw=0.55):
    lines = base["munis"].boundary if base["munis"].geom_type.str.contains("Polygon").all() else base["munis"]
    lines.plot(ax=ax, color=MUNI_EDGE, linewidth=lw, alpha=0.6, zorder=8)
    if labels:
        for _, row in base["labels"].iterrows():
            dx, dy = LABEL_NUDGE_KM.get(row["Municipality"], (0, 0))
            ax.text(row.geometry.x + dx * 1000, row.geometry.y + dy * 1000, row["Municipality"].upper(),
                    ha="center", va="center", fontsize=base.get("label_size", 3.5), fontweight="bold", color=LABEL_INK, zorder=12,
                    path_effects=HALO)


def add_scale_bar(ax, extent, length_km: float):
    """Lower-right: a thin ink bar with end ticks, and the OSM attribution below."""
    xmin, ymin, xmax, ymax = extent
    w, h = xmax - xmin, ymax - ymin
    x1, y0 = xmax - 0.03 * w, ymin + 0.045 * h
    x0 = x1 - length_km * 1000
    tick = 0.008 * h
    ax.plot([x0, x0, x1, x1], [y0 + tick, y0, y0, y0 + tick], color=INK2, lw=0.6, zorder=20,
            solid_capstyle="butt", solid_joinstyle="miter")
    ax.text((x0 + x1) / 2, y0 + 0.006 * h, f"{length_km:g} km", ha="center", va="bottom",
            fontsize=4.3, color=INK2, zorder=20, path_effects=HALO)
    ax.text(xmax - 0.01 * w, ymin + 0.01 * h, "© OpenStreetMap contributors", ha="right", va="bottom",
            fontsize=3.3, color=INK3, zorder=20)


def add_north_arrow(ax, x=0.04, y=0.96, size=0.05):
    ax.annotate("", xy=(x, y), xytext=(x, y - size), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>,head_width=0.18,head_length=0.35", color=INK2, lw=0.6))
    ax.text(x, y - size - 0.008, "N", transform=ax.transAxes, ha="center", va="top", fontsize=4.8,
            fontweight="bold", color=INK2)


def finish(ax, extent, letter: str, scale_km: float, *, north=False):
    ax.set_xlim(extent[0], extent[2])
    ax.set_ylim(extent[1], extent[3])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color(RULE2)
        spine.set_linewidth(0.5)
    ax.text(0.5, 1.012, letter, transform=ax.transAxes, ha="center", va="bottom", fontsize=7, fontweight="bold")
    add_scale_bar(ax, extent, scale_km)
    if north:
        add_north_arrow(ax)


def boxed_legend(ax, handles, title, loc, bbox=None):
    leg = ax.legend(handles=handles, loc=loc, bbox_to_anchor=bbox, title=title, frameon=True, fancybox=True, framealpha=0.95,
                    facecolor="white", edgecolor=RULE2, handlelength=1.6, handleheight=0.8, handletextpad=0.5,
                    labelspacing=0.28, borderpad=0.5, borderaxespad=0.5, labelcolor=INK,
                    title_fontproperties={"size": 5, "weight": "bold"})
    leg.get_frame().set_linewidth(0.5)
    leg.get_title().set_color(INK)
    leg._legend_box.align = "left"
    leg.set_zorder(30)


def line_handle(color, lw, label, **kw):
    return mlines.Line2D([], [], color=color, linewidth=lw, label=label, **kw)


LEGEND_PAD, LEGEND_BLOCK_W, LEGEND_BLOCK_H = 0.07, 0.16, 0.08   # inches
LEGEND_MISS_GAP, LEGEND_MISS_W = 0.17, 0.11   # leaves room between the "100" and "No data" labels
LEGEND_H = 0.39


def legend_width(field: str, has_missing: bool) -> float:
    bar_w = LEGEND_BLOCK_W * len(METRICS[field][2])
    return 2 * LEGEND_PAD + bar_w + (LEGEND_MISS_GAP + LEGEND_MISS_W + 0.06 if has_missing else 0.04)


def bar_legend(ax, field: str, has_missing: bool, x0=0.0, y0=0.0, *, boxed=True):
    """Atlas legend (website): title, a row of class blocks, break values below.

    Laid out in inches from (x0, y0), given in axes fraction; a white box behind it when boxed."""
    title, breaks, colors = METRICS[field]
    bounds = [0, *breaks, 100]
    ax.apply_aspect()
    pos = ax.get_position()
    fw, fh = ax.figure.get_size_inches()
    sx, sy = 1 / (pos.width * fw), 1 / (pos.height * fh)
    pad, bw, bh = LEGEND_PAD, LEGEND_BLOCK_W, LEGEND_BLOCK_H
    T = ax.transAxes
    if boxed:
        ax.add_patch(mpatches.FancyBboxPatch((x0, y0), legend_width(field, has_missing) * sx, LEGEND_H * sy,
                                             transform=T, zorder=30, boxstyle="round,pad=0,rounding_size=0.006",
                                             facecolor="white", edgecolor=RULE2, linewidth=0.5, alpha=0.95))
    ax.text(x0 + pad * sx, y0 + (LEGEND_H - pad) * sy, title, transform=T, ha="left", va="top", fontsize=5.8,
            fontweight="bold", color=INK, zorder=31)
    bar_y = y0 + 0.16 * sy
    for i, c in enumerate(colors):
        ax.add_patch(mpatches.Rectangle((x0 + (pad + i * bw) * sx, bar_y), bw * sx, bh * sy, transform=T,
                                        facecolor=c, edgecolor="none", alpha=UNIT_ALPHA, zorder=31))
    for i, b in enumerate(bounds):
        ax.text(x0 + (pad + i * bw) * sx, bar_y - 0.03 * sy, f"{b:g}", transform=T, ha="center", va="top",
                fontsize=4.6, color=INK2, zorder=31)
    if has_missing:
        mx = x0 + (pad + bw * len(colors) + LEGEND_MISS_GAP) * sx
        ax.add_patch(mpatches.Rectangle((mx, bar_y), LEGEND_MISS_W * sx, bh * sy, transform=T,
                                        facecolor=MISSING, edgecolor="none", zorder=31))
        ax.text(mx + LEGEND_MISS_W / 2 * sx, bar_y - 0.03 * sy, "No data", transform=T, ha="center", va="top",
                fontsize=4.6, color=INK2, zorder=31)


def class_legend(ax, field: str, has_missing: bool):
    """Legend inside the map, lower-left corner, same margin both ways."""
    ax.apply_aspect()
    pos = ax.get_position()
    fw, fh = ax.figure.get_size_inches()
    bar_legend(ax, field, has_missing, 0.012, 0.012 * pos.width * fw / (pos.height * fh))


def legend_below(fig, ax_map, field: str, has_missing: bool, y_in: float):
    """Legend outside the maps, centred under a map column; y_in: its bottom, inches from the figure bottom."""
    fw, fh = fig.get_size_inches()
    pos = ax_map.get_position()
    w = legend_width(field, has_missing)
    x = pos.x0 + pos.width / 2 - w / 2 / fw
    leg = fig.add_axes((x, y_in / fh, w / fw, LEGEND_H / fh))
    leg.set_axis_off()
    bar_legend(leg, field, has_missing, boxed=False)


def classify(values: pd.Series, field: str) -> list[str]:
    _, breaks, colors = METRICS[field]
    idx = np.digitize(values.fillna(-1), breaks)
    return [MISSING if np.isnan(v) else colors[i] for v, i in zip(values, idx)]


# ── panels ──────────────────────────────────────────────────────────────────

def clip_lines(gdf: gpd.GeoDataFrame, region) -> gpd.GeoDataFrame:
    """Clip, dropping the points clipping leaves where a line touches the edge."""
    out = gpd.clip(gdf, region)
    return out[out.geom_type.isin(["LineString", "MultiLineString"])]


def study_outlines(ax, base):
    base["study"].boundary.plot(ax=ax, color=INK2, linewidth=0.6, linestyle=(0, (4, 2)), zorder=9)
    base["aml"].boundary.plot(ax=ax, color=INK, linewidth=0.8, zorder=9)


OUTLINE_HANDLES = [line_handle(INK, 0.8, "AML boundary"),
                   line_handle(INK2, 0.6, "75 km buffer", linestyle=(0, (4, 2)))]


def panel_roads(ax, base, roads, *, extended: bool, letter: str, north=False):
    region = base["study_region" if extended else "aml_region"]
    extent = base["study_extent" if extended else "aml_extent"]
    draw_basemap(ax, base)
    clipped = clip_lines(roads, region)
    for _, classes, color, lw_aml, lw_buf in ROADS:
        clipped[clipped["highway"].isin(classes)].plot(ax=ax, color=color, linewidth=lw_buf if extended else lw_aml,
                                                       zorder=3)
    handles = [line_handle(c, max(lw, 0.6), label) for label, _, c, lw, _ in reversed(ROADS)]
    if extended:
        study_outlines(ax, base)
        handles += OUTLINE_HANDLES
    else:
        draw_munis(ax, base, lw=0.4)
    finish(ax, extent, letter, 25 if extended else 10, north=north)
    boxed_legend(ax, handles, "Road network", "lower left" if not extended else "upper left")


def panel_transit(ax, base, pt, *, extended: bool, letter: str, north=False):
    region = base["study_region" if extended else "aml_region"]
    extent = base["study_extent" if extended else "aml_extent"]
    k = 0.65 if extended else 1.0
    draw_basemap(ax, base)
    clip_lines(pt["bus"], region).plot(ax=ax, color=BUS, linewidth=0.16 * k, alpha=0.85, zorder=2)
    clip_lines(pt["ferry"], region).plot(ax=ax, color=FERRY, linewidth=0.8 * k, linestyle=FERRY_DASH, zorder=3)
    clip_lines(pt["rail"], region).plot(ax=ax, color=RAIL, linewidth=0.9 * k, zorder=4)
    pt["lrt"].plot(ax=ax, color=LRT, linewidth=0.9 * k, zorder=4)
    pt["metro"].plot(ax=ax, color=METRO, linewidth=0.9 * k, zorder=5)
    handles = [line_handle(METRO, 1.0, "Metro"), line_handle(LRT, 1.0, "Light rail"),
               line_handle(RAIL, 1.0, "Train"), line_handle(FERRY, 0.9, "Ferry", linestyle=FERRY_DASH),
               line_handle(BUS, 0.8, "Bus")]
    if extended:
        study_outlines(ax, base)
        handles += OUTLINE_HANDLES
    else:
        stations = pt["stations"][pt["stations"].within(region.union_all())]
        stations.plot(ax=ax, color=RAIL, edgecolor="white", markersize=1.6, linewidth=0.15, zorder=6)
        pt["metro_stations"].plot(ax=ax, color=METRO, edgecolor="white", markersize=1.3, linewidth=0.15, zorder=7)
        handles.append(mlines.Line2D([], [], color=RAIL, marker="o", markersize=2.8, linestyle="None",
                                     markeredgecolor="white", markeredgewidth=0.3, label="Station"))
        draw_munis(ax, base, lw=0.4)
    finish(ax, extent, letter, 25 if extended else 10, north=north)
    boxed_legend(ax, handles, "Public transport", "lower left" if not extended else "upper left")


def panel_choropleth(ax, base, roads, units: gpd.GeoDataFrame, field: str, letter: str, *, north=False,
                     unit_edges=True, legend=True):
    extent = base["aml_extent"]
    draw_basemap(ax, base, roads)
    if unit_edges:   # official polygons reach into estuaries and lakes; keep land only
        units = gpd.clip(units, base["units_clip"])
    units.plot(ax=ax, color=classify(units[field], field), alpha=UNIT_ALPHA, zorder=2, edgecolor="none")
    if unit_edges:
        units.boundary.plot(ax=ax, color="white", linewidth=0.25, alpha=0.7, zorder=2.2)
    draw_munis(ax, base)
    finish(ax, extent, letter, 10, north=north)
    if legend:
        class_legend(ax, field, units[field].isna().any())


# ── figures ─────────────────────────────────────────────────────────────────

def save(fig, name: str):
    for ext in ("pdf", "png"):
        out = FIGS_DIR / f"{name}.{ext}"
        fig.savefig(out, dpi=600, bbox_inches="tight", pad_inches=0.03, facecolor="white")
        print(f"  Saved -> {out}")
    plt.close(fig)


def two_panels(height=2.65):
    fig = plt.figure(figsize=(7.2, height), facecolor="white")
    gs = GridSpec(1, 2, figure=fig, wspace=0.03, left=0.005, right=0.995, bottom=0.01, top=0.93)
    return fig, fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])


def map_rows(rows, width=7.2, gap=0.06, letter_h=0.17, legend_h=0.0):
    """Rows of map panels of equal height; within a row each panel is as wide as its extent needs, and
    the row fills the width. rows: one list of extents per row. legend_h: room kept below every row.
    Returns the figure, the axes (row by row) and, per row, the bottom of its legend room in inches."""
    heights = [(width - (len(r) + 1) * gap) / sum(aspect(e) for e in r) for r in rows]
    fig_h = sum(heights) + len(rows) * (letter_h + legend_h) + gap
    fig = plt.figure(figsize=(width, fig_h), facecolor="white")
    axes, legend_y, y = [], [], fig_h
    for row, h in zip(rows, heights):
        y -= letter_h + h
        x = gap
        for e in row:
            w = h * aspect(e)
            axes.append(fig.add_axes((x / width, y / fig_h, w / width, h / fig_h)))
            x += w + gap
        y -= legend_h
        legend_y.append(y)
    return fig, axes, legend_y


def legend_centered(fig, field: str, has_missing: bool, y_in: float):
    """Legend outside the maps, centred on the figure; y_in: its bottom, inches from the figure bottom."""
    fw, fh = fig.get_size_inches()
    w = legend_width(field, has_missing)
    leg = fig.add_axes((0.5 - w / 2 / fw, y_in / fh, w / fw, LEGEND_H / fh))
    leg.set_axis_off()
    bar_legend(leg, field, has_missing, boxed=False)


def map_grid(row_extents, ncols=2, width=7.2, gap=0.06, letter_h=0.17, legend_h=0.0):
    """Map panels, ncols per row; each row is as tall as its extent needs, so the maps fill their panels.
    legend_h: room (inches) kept below the maps for legends placed outside them."""
    panel_w = (width - (ncols + 1) * gap) / ncols
    heights = [panel_w / aspect(e) for e in row_extents]
    fig_h = sum(heights) + len(heights) * letter_h + gap + legend_h
    fig = plt.figure(figsize=(width, fig_h), facecolor="white")
    axes, y = [], fig_h
    for h in heights:
        y -= letter_h + h
        for k in range(ncols):
            x = gap + k * (panel_w + gap)
            axes.append(fig.add_axes((x / width, y / fig_h, panel_w / width, h / fig_h)))
    return fig, axes


def four_panels(height=7.4, height_ratios=(1, 1)):
    fig = plt.figure(figsize=(7.2, height), facecolor="white")
    gs = GridSpec(2, 2, figure=fig, wspace=0.03, hspace=0.07, height_ratios=height_ratios,
                  left=0.005, right=0.995, bottom=0.005, top=0.97)
    return fig, [fig.add_subplot(gs[i, j]) for i in range(2) for j in range(2)]


def main() -> None:
    print("=" * 78)
    print("08  Paper maps: networks, accessibility, TSI")
    print("=" * 78)
    FIGS_DIR.mkdir(parents=True, exist_ok=True)
    base = load_base()
    roads = load_roads()
    pt = load_transit()
    parishes = gpd.read_file(PARISH_RESULTS).to_crs(CRS_PT)
    bgri = gpd.read_file(BGRI_RESULTS, columns=["access_raw_normalized"]).to_crs(CRS_PT)

    print("\n[1] Networks, AML")
    fig, ax_a, ax_b = two_panels()
    panel_roads(ax_a, base, roads, extended=False, letter="(a)", north=True)
    panel_transit(ax_b, base, pt, extended=False, letter="(b)")
    save(fig, "map_aml_networks")

    print("\n[1b] Public transport network, AML (single map)")
    fig, (ax,) = map_grid([base["aml_extent"]], ncols=1, width=6.0, letter_h=0.03)
    panel_transit(ax, base, pt, extended=False, letter="", north=True)
    save(fig, "map_aml_transit")

    print("\n[2] Networks, AML and 75 km buffer")
    fig, axes = four_panels(7.6, height_ratios=(2.4, 4.6))
    panel_roads(axes[0], base, roads, extended=False, letter="(a)", north=True)
    panel_transit(axes[1], base, pt, extended=False, letter="(b)")
    panel_roads(axes[2], base, roads, extended=True, letter="(c)")
    panel_transit(axes[3], base, pt, extended=True, letter="(d)")
    save(fig, "map_extended_networks")

    # Choropleths: a tight AML extent, with a strip of sea below Sesimbra for the legend bar; larger labels.
    lis = {**base, "aml_extent": padded(base["aml"].total_bounds, left=0.015, right=0.015, bottom=0.15,
                                        top=0.015), "label_size": 4.2}

    print("\n[3] Accessibility, parishes and BGRI")
    fig, (ax_a, ax_b) = map_grid([lis["aml_extent"]])
    panel_choropleth(ax_a, lis, roads, parishes, "access_raw_normalized", "(a)", north=True)
    panel_choropleth(ax_b, lis, roads, bgri, "access_raw_normalized", "(b)", unit_edges=False)
    save(fig, "map_accessibility")

    print("\n[4] TSI and accessibility: AML parishes, MRA postcodes")
    # Legends outside the maps (shared by the panels above them), so both regions can be cropped tight.
    mra, mra_units, mra_roads = load_mra()
    lis_tight = {**lis, "aml_extent": padded(base["aml"].total_bounds, left=0.015, right=0.015,
                                             bottom=0.015, top=0.015)}
    tsi = [(lis_tight, roads, parishes, "TSI"), (mra, mra_roads, mra_units, "TSI_index_0_100")]
    acc = [(lis_tight, roads, parishes, "access_raw_normalized"),
           (mra, mra_roads, mra_units, "MRA_access_to_population_index_0_100")]
    legend_room = LEGEND_H + 0.06
    fig, axes = map_grid([lis_tight["aml_extent"], mra["aml_extent"]], legend_h=legend_room)
    for ax, (b, r, u, field), letter in zip(axes, [tsi[0], acc[0], tsi[1], acc[1]], "abcd"):
        panel_choropleth(ax, b, r, u, field, f"({letter})", north=letter in "ac", legend=False)
    legend_below(fig, axes[2], "TSI", True, 0.03)
    legend_below(fig, axes[3], "access_raw_normalized", True, 0.03)
    save(fig, "map_tsi_accessibility")

    print("\n[4b] Same maps by index: TSI (a Lisbon, b Amsterdam), accessibility (c Lisbon, d Amsterdam)")
    extents = [lis_tight["aml_extent"], mra["aml_extent"]]
    fig, axes, legend_y = map_rows([extents, extents], legend_h=legend_room)
    for ax, (b, r, u, field), letter in zip(axes, [*tsi, *acc], "abcd"):
        panel_choropleth(ax, b, r, u, field, f"({letter})", north=letter in "ab", legend=False)
    legend_centered(fig, "TSI", True, legend_y[0] + 0.02)
    legend_centered(fig, "access_raw_normalized", True, legend_y[1] + 0.02)
    save(fig, "map_tsi_accessibility_by_index")

    print("\n[5] TSI components, parishes")
    fig, axes = map_grid([lis["aml_extent"]] * 2)
    for ax, field, letter in zip(axes, ["pct_active", "pct_pt", "pct_car", "pct_zero_car"], "abcd"):
        panel_choropleth(ax, lis, roads, parishes, field, f"({letter})", north=letter == "a")
    save(fig, "map_tsi_components")
    print("\nDone.")


if __name__ == "__main__":
    main()
