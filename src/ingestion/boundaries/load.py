"""Load the Census cartographic boundary files from GCS into BigQuery (`crime_boundaries`).

    cb_bg_2025      national 1:500k block groups (`cb_2025_us_bg_500k.zip`), 242,298 rows
    cb_place_2024   national 1:500k places (`cb_2024_us_place_500k`), 32,612 rows

Every attribute is kept, lower-cased; `geoid` is the 12-char block-group key in `cb_bg_*`
and the 7-char state+place key in `cb_place_*`. The national BG file is the one the
per-state zips (`CityConfig.bg_zip`) are cut from: their geometries are identical
(`scripts/check_boundaries_bq.py`).

The files are NAD83 (EPSG:4269). Coordinates are written to GEOGRAPHY unchanged, re-tagged
as WGS84 rather than transformed (decision 0016's datum convention): today's Python does
the same, since pyproj's 4269->4326 is a null shift.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import geopandas as gpd
import pyogrio
import shapely
from gcsfs import GCSFileSystem

from crime_blockgroup_mapping.constants import GCS_PROJECT
from ingestion.bigquery import load_dataframe
from ingestion.boundaries.constants import (
    BG_FILE, BG_TABLE, BG_YEAR, CENSUS_FILE_DATES, DATASET, PLACE_DIR, PLACE_TABLE, PLACE_YEAR,
)
from ingestion.constants import INGEST_SOURCES


def read_boundary(source) -> gpd.GeoDataFrame:
    """A Census cartographic boundary file (zip bytes or a path) -> lower-case attributes +
    geometry, NAD83 coordinates re-tagged as EPSG:4326.

    Rings are re-ordered counter-clockwise (exterior) and clockwise (holes), BigQuery's
    orientation. Shapefiles store the opposite, which a BigQuery load job rejects for some
    multipolygons. Only the vertex order changes, never a coordinate.
    """
    gdf = pyogrio.read_dataframe(source)
    if gdf.crs is None or gdf.crs.to_epsg() != 4269:
        raise ValueError(f"expected a Census file in EPSG:4269, got {gdf.crs}")
    gdf.columns = [c if c == "geometry" else c.lower() for c in gdf.columns]
    gdf["geometry"] = shapely.orient_polygons(gdf.geometry.values, exterior_cw=False)
    return gdf.set_crs("EPSG:4326", allow_override=True)


def _fs() -> GCSFileSystem:
    return GCSFileSystem(project=GCS_PROJECT, token="google_default")


def _prefix() -> str:
    return INGEST_SOURCES["boundaries"].gcs_prefix


def _load(gdf: gpd.GeoDataFrame, table: str, description: str) -> int:
    load_dataframe(gdf, DATASET, table, description=description, clustering_fields=["geometry"])
    print(f"boundaries[load]: {table} <- {len(gdf):,} rows")
    return len(gdf)


def load_block_groups(year: int = BG_YEAR, fs: GCSFileSystem | None = None) -> int:
    fs = fs or _fs()
    path = f"{_prefix()}/{BG_FILE.format(year=year)}"
    gdf = read_boundary(fs.cat(path))
    if not gdf["geoid"].str.len().eq(12).all() or gdf["geoid"].duplicated().any():
        raise ValueError(f"{path}: geoid is not a unique 12-char block-group key")
    return _load(gdf, BG_TABLE.format(year=year), (
        f"Census cartographic boundary block groups {year} (1:500k, national), every "
        f"attribute, from {path} (Census build {CENSUS_FILE_DATES['bg']}). `geoid` is the "
        "12-char BG key. Coordinates are the Census NAD83 values, unchanged."))


def load_places(year: int = PLACE_YEAR, fs: GCSFileSystem | None = None) -> int:
    fs = fs or _fs()
    name = PLACE_DIR.format(year=year)
    folder = f"{_prefix()}/{name}"
    # Only the Census shapefile's own components; the folder holds other files too.
    paths = fs.glob(f"{folder}/{name}.*")
    if not any(p.endswith(".shp") for p in paths):
        raise FileNotFoundError(f"no {name}.shp under {folder}/")
    with tempfile.TemporaryDirectory() as tmp:
        for p in paths:
            fs.get(p, f"{tmp}/{Path(p).name}")
        gdf = read_boundary(f"{tmp}/{name}.shp")
    return _load(gdf, PLACE_TABLE.format(year=year), (
        f"Census cartographic boundary places {year} (1:500k, national), every attribute, "
        f"from {folder}/{name}.shp (Census build {CENSUS_FILE_DATES['place']}). `geoid` is "
        "state + place FIPS. Coordinates are the Census NAD83 values, unchanged."))


def main() -> None:
    fs = _fs()
    load_block_groups(fs=fs)
    load_places(fs=fs)


if __name__ == "__main__":
    main()
