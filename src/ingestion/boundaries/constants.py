"""Boundaries source constants: Census cartographic boundary files and their BigQuery tables."""
DATASET = "crime_boundaries"
BG_YEAR = 2025
PLACE_YEAR = 2024

# Raw files under INGEST_SOURCES["boundaries"].gcs_prefix. The BG file is a zip; the places
# shapefile was copied to GCS unzipped, as a folder of the same name.
BG_FILE = "cb_{year}_us_bg_500k.zip"
PLACE_DIR = "cb_{year}_us_place_500k"

BG_TABLE = "cb_bg_{year}"
PLACE_TABLE = "cb_place_{year}"

# Build dates of the Census files (their zip member and file dates), for table descriptions.
CENSUS_FILE_DATES = {"bg": "2026-04-10", "place": "2025-03-13"}

TABLES = (BG_TABLE.format(year=BG_YEAR), PLACE_TABLE.format(year=PLACE_YEAR))
BOUNDARIES_TABLES = tuple(f"{DATASET}.{t}" for t in TABLES)
