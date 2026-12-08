"""Load the TIGER/Line and HPMS roadway files from GCS into BigQuery (`roadway` dataset).

Raw tables keep every attribute of every county file, plus `state_fips` and `county_fips`
(from the file name) and a `geometry` GEOGRAPHY column:

    tiger_roads_2024   TIGER/Line ROADS, 37 county zips
    tiger_edges_2024   TIGER/Line EDGES, 65 county zips (city counties + neighbours, for
                       node degree at county lines)
    hpms_2024          FHWA HPMS pulls, 37 county files (plus `state_usps`)

Rows are not deduplicated across files: an edge on a county line is in both counties' EDGES
files, and an HPMS ramp (pulled by a padded bbox) can be in several. Readers dedupe.

The analysis tables (`tiger_{roads,edges}_2024_analysis`) are then built from the raw tables
in SQL (sql/*.sql).

TIGER coordinates are NAD83 (EPSG:4269). They are written to GEOGRAPHY unchanged, re-tagged
as WGS84 rather than transformed (the two datums differ by about 1-2 m in CONUS). Readers
re-tag them as NAD83, so the feature build sees exactly the coordinates in the Census files.
"""
from __future__ import annotations

import re
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
from gcsfs import GCSFileSystem

from crime_blockgroup_mapping.constants import BQ_PROJECT, GCS_PROJECT
from ingestion.bigquery import client, load_dataframe
from ingestion.constants import INGEST_SOURCES
from ingestion.roadway.constants import (
    DATASET, HPMS_RAW, HPMS_YEAR, TIGER_ANALYSIS, TIGER_LAYERS, TIGER_RAW, TIGER_YEAR,
    USPS_STATE,
)

_SQL_DIR = Path(__file__).parent / "sql"
_TIGER_NAME = re.compile(r"tl_(\d{4})_(\d{2})(\d{3})_(roads|edges)\.zip$")
_HPMS_NAME = re.compile(r"([A-Z]{2})_(\d{3})_(\d{4})\.parquet$")


def parse_tiger_name(name: str) -> tuple[int, str, str, str]:
    """`tl_2024_06001_roads.zip` -> (2024, "06", "001", "roads")."""
    m = _TIGER_NAME.search(name)
    if m is None:
        raise ValueError(f"not a TIGER county file name: {name}")
    return int(m[1]), m[2], m[3], m[4]


def parse_hpms_name(name: str) -> tuple[str, str, int]:
    """`CA_001_2024.parquet` -> ("CA", "001", 2024)."""
    m = _HPMS_NAME.search(name)
    if m is None:
        raise ValueError(f"not an HPMS county file name: {name}")
    return m[1], m[2], int(m[3])


def read_tiger(data: bytes, state_fips: str, county_fips: str) -> gpd.GeoDataFrame:
    """One TIGER county zip -> lower-case attributes + state/county FIPS + geometry."""
    gdf = pyogrio.read_dataframe(data)
    if gdf.crs is None or gdf.crs.to_epsg() != 4269:
        raise ValueError(f"expected TIGER in EPSG:4269, got {gdf.crs}")
    gdf.columns = [c if c == "geometry" else c.lower() for c in gdf.columns]
    attrs = [c for c in gdf.columns if c != "geometry"]
    gdf = gdf.assign(state_fips=state_fips, county_fips=county_fips)
    gdf = gdf[["state_fips", "county_fips", *attrs, "geometry"]]
    return gdf.set_crs("EPSG:4326", allow_override=True)


def read_hpms(gdf: gpd.GeoDataFrame, state_usps: str, county_fips: str) -> gpd.GeoDataFrame:
    """One HPMS county pull (EPSG:4326, as received) + state/county FIPS."""
    if gdf.crs is None or gdf.crs.to_epsg() != 4326:
        raise ValueError(f"expected HPMS in EPSG:4326, got {gdf.crs}")
    attrs = [c for c in gdf.columns if c != "geometry"]
    gdf = gdf.assign(state_fips=USPS_STATE[state_usps], state_usps=state_usps,
                     county_fips=county_fips)
    return gdf[["state_fips", "state_usps", "county_fips", *attrs, "geometry"]]


def _fs() -> GCSFileSystem:
    return GCSFileSystem(project=GCS_PROJECT, token="google_default")


def _concat(frames: list[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)


def load_tiger(layer: str, year: int = TIGER_YEAR, fs: GCSFileSystem | None = None) -> int:
    fs = fs or _fs()
    prefix = INGEST_SOURCES["roadway"].gcs_prefix
    paths = sorted(fs.glob(f"{prefix}/tiger/tl_{year}_*_{layer}.zip"))
    if not paths:
        raise FileNotFoundError(f"no TIGER {layer} zips for {year} under {prefix}/tiger/")
    frames = []
    for path in paths:
        _, state_fips, county_fips, _ = parse_tiger_name(path)
        frames.append(read_tiger(fs.cat(path), state_fips, county_fips))
    gdf = _concat(frames)
    table = TIGER_RAW.format(layer=layer, year=year)
    load_dataframe(gdf, DATASET, table, description=(
        f"TIGER/Line {year} {layer.upper()}, every attribute, {len(paths)} county files from "
        f"{prefix}/tiger/. Coordinates are the Census NAD83 values, unchanged."))
    print(f"roadway[load]: {table} <- {len(gdf):,} rows from {len(paths)} files")
    return len(gdf)


def load_hpms(year: int = HPMS_YEAR, fs: GCSFileSystem | None = None) -> int:
    fs = fs or _fs()
    prefix = INGEST_SOURCES["roadway"].gcs_prefix
    paths = sorted(fs.glob(f"{prefix}/hpms/*_{year}.parquet"))
    if not paths:
        raise FileNotFoundError(f"no HPMS files for {year} under {prefix}/hpms/")
    frames = []
    for path in paths:
        state_usps, county_fips, _ = parse_hpms_name(path)
        with fs.open(path, "rb") as f:
            frames.append(read_hpms(gpd.read_parquet(f), state_usps, county_fips))
    gdf = _concat(frames)
    table = HPMS_RAW.format(year=year)
    load_dataframe(gdf, DATASET, table, description=(
        f"FHWA HPMS {year}: f_system 1-4 mainline + ramp sections, {len(paths)} county pulls "
        f"from {prefix}/hpms/ (pinned snapshot of the live service)."))
    print(f"roadway[load]: {table} <- {len(gdf):,} rows from {len(paths)} files")
    return len(gdf)


def build_analysis_table(layer: str, year: int = TIGER_YEAR) -> None:
    sql = (_SQL_DIR / f"tiger_{layer}_analysis.sql").read_text().format(
        project=BQ_PROJECT, dataset=DATASET, year=year,
        raw_table=TIGER_RAW.format(layer=layer, year=year),
        analysis_table=TIGER_ANALYSIS.format(layer=layer, year=year))
    client().query(sql).result()
    tid = f"{BQ_PROJECT}.{DATASET}.{TIGER_ANALYSIS.format(layer=layer, year=year)}"
    print(f"roadway[load]: {tid} <- {client().get_table(tid).num_rows:,} rows")


def main() -> None:
    fs = _fs()
    for layer in TIGER_LAYERS:
        load_tiger(layer, fs=fs)
    load_hpms(fs=fs)
    for layer in TIGER_LAYERS:
        build_analysis_table(layer)


if __name__ == "__main__":
    main()
