"""
config.py — shared constants for the r5py-based accessibility travel-time pipeline.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

BASE      = Path(__file__).parent.parent   # repo root (src/ lives directly under it)
DATA      = Path("/NVMESTORAGE/DATA/aml_project_buffer")    ############################
GTFS_ZIPS = DATA / "gtfs"
MATRICES  = DATA / "travel_matrix_aml_buffer"
MATRICES.mkdir(parents=True, exist_ok=True)

CRS_PT  = "EPSG:3763"   # PT-TM06, projected, metres — used for analysis/joins
CRS_WGS = "EPSG:4326"   # required by GTFS / r5py

# ── GTFS feeds — name -> zip filename under GTFS_ZIPS ──
FEEDS: dict[str, str] = {
    "metro":            "metro.zip",
    "train":            "train.zip",
    "fertagus":         "Fertagus_GTFS.zip",
    "boat_2":           "transtejo_soflusa_boat.zip",
    "cmet":             "cmet_carris.zip",
    "mts":              "mts.zip",
    "cascais":          "cascais.zip",
    "barreiro_bus":     "barreiro.zip",
    "carris_municipal": "carris_municip.zip",
#    "Transportes Alentejo Litoral" : "TranspAlentejoLitoral.zip",
#    "Rodoviária do Tejo" : "RMTejoII.zip",
#   "Barraqueiro Rodoeste" : "RDO_reconstructed_20261110.zip",
}

# ── Departure: representative weekday morning commute ──
DEPARTURE_DATE      = dt.date(2026, 11, 10)   # Tuesday, chosen for full GTFS calendar coverage; Easter week?
DEPARTURE_TIME      = dt.time(8, 0)
DEPARTURE_DATETIME  = dt.datetime.combine(DEPARTURE_DATE, DEPARTURE_TIME)

DEPARTURE_WINDOW = dt.timedelta(minutes=120)

MTS_PATCH_SERVICE = "DS_inverno"       # weekday "winter" schedule — matches early April
OUTPUT = BASE / "output"
STATS_DIR = OUTPUT / "statistics"

# ── Website (ENHANCE atlas) ──
# output/website/ is a self-contained static site: copy it into any repository
# and publish it (e.g. Cloudflare Pages). Built by 06a (Lisbon data), 06b
# (Amsterdam data) and 07 (page, assets, docs).
WEBSITE_DIR    = OUTPUT / "website"
WEBSITE_DATA   = WEBSITE_DIR / "data"
REPORT_PDF     = DATA / "webmap" / "AML_accessibility_methodological_report.pdf"   # linked by ABOUT

# Accessibility time decay: S(t) = 1 / (1 + (t / IMPEDANCE_X0) ** IMPEDANCE_K)
# Calibrated per mode by 03_impedance_calibration.py (INE 0012233, Census 2021);
# these are its "pt" row (bus + metro + train + ship), see IMPEDANCE_PARAMS_PATH.
IMPEDANCE_X0 = 37.72  # minutes; travel time at which the weight is 0.5
IMPEDANCE_K = 3.13    # controls how sharply the weight decreases

# ── Impedance calibration (03) ──
INE_DURATION_COUNTS_PATH = DATA / "ine_statistics" / "ine_0012233_aml_duration_by_mode.csv"
IMPEDANCE_CENSUS_PATH    = STATS_DIR / "impedance_census_bands.csv"
IMPEDANCE_PARAMS_PATH    = STATS_DIR / "impedance_parameters.csv"
IMPEDANCE_VALUES_PATH    = STATS_DIR / "impedance_values.csv"
IMPEDANCE_OBSERVED_PATH  = STATS_DIR / "impedance_observed.csv"
FIGS_DIR                 = OUTPUT / "figures"

# Batch size for TravelTimeMatrix origin batches (memory/runtime control)
ORIGIN_BATCH_SIZE = 2_000
# Cap origin x destination pairs per routing call to bound batch memory use.
# Script 04 reduces the origin batch size when destinations are numerous.
MAX_MATRIX_PAIRS_PER_BATCH = 1_000_000

# ── Input geometries ──
BGRI_PATH        = DATA / "BRGI_AML_with_Parishes_singlepolyg.geojson"
BGRI_BUFFER_PATH = DATA / "BGRI_BufferAML.geojson"
ORIGINS_PATH     = DATA / "origins_v2021_single_polygon.geojson"
PARISHES_PATH    = DATA / "AML_TSI_parishes.geojson"

LISBON_NAMES = {"Lisbon", "Lisboa"}

# ── OSM extract for r5py's TransportNetwork (created by 02_build_network.py) ──
OSM_PBF_URL_PT     = "https://download.geofabrik.de/europe/portugal-latest.osm.pbf"
OSM_PBF_FULL_PATH  = DATA / "portugal-latest.osm.pbf"
OSM_PBF_AML_PATH   = DATA / "aml_buffer_75km.osm.pbf"
OSM_BBOX_BUFFER_M  = 75000   # metres, applied in CRS_PT before clipping

MAX_TRAVEL_TIME = dt.timedelta(minutes=120)
MAX_WALKING_TIME = dt.timedelta(minutes=45)