"""Download the roadway raw files from their publishers (how the GCS snapshot was made).

Moved from `regression_modelling.data_wrangling.roadway` when the readers switched to
BigQuery (#28). Nothing in the pipeline calls this: the files it writes were copied to GCS
(`INGEST_SOURCES["roadway"].gcs_prefix`, 2026-10-02) and `load.py` loads them from there.

TIGER/Line: one zip per (state, county) FIPS per layer from the Census Bureau, saved as
`data/raw/roadway/tiger/tl_{year}_{state}{county}_{roads,edges}.zip`.

HPMS: FHWA's public ArcGIS FeatureServer (`HPMS_FULL_{ST}_{year}`), queried per county and
filtered server-side so only the sections we use cross the wire:
  f_system 1-4      1 Interstate, 2 Other freeway/expressway, 3 Other principal arterial,
                    4 Minor arterial (collectors 5-6 and locals 7 are not pulled)
  facility_type 1-2 one-way / two-way mainline. Type 6 ("non-inventory direction") is the
                    mirrored opposite carriageway of a divided road; keeping it would
                    double-count length. 5/7 (non-mainline, planned) aren't roads we measure.
  facility_type 4   ramps (any f_system; in practice 1-3, the class of the road served).
                    Several states (IL, TX, OH, MO, WA) leave county_id null on ramps, so
                    ramps are pulled spatially: the county's mainline bbox + ~2 km.
Pages through the 2000-record server limit. Saved as received (EPSG:4326) to
`data/raw/roadway/hpms/{ST}_{county}_{year}.parquet`. The service is live, so a new pull
can differ from the snapshot.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import pandas as pd

from crime_blockgroup_mapping.config import RAW_DIR
from ingestion.roadway.constants import (
    F_SYSTEM_PULL, FACILITY_MAINLINE, FACILITY_RAMP, HPMS_FIELDS, HPMS_YEAR, STATE_USPS,
    TIGER_YEAR,
)

TIGER_URL = "https://www2.census.gov/geo/tiger/TIGER{year}/{layer}/tl_{year}_{fips}_{suffix}.zip"
HPMS_URL = "https://geo.dot.gov/server/rest/services/Hosted/HPMS_FULL_{st}_{year}/FeatureServer/0/query"
_PAGE = 2000
_RAMP_BBOX_PAD_DEG = 0.02


def tiger_zip_path(layer: str, state_fips: str, county_fips: str, year: int = TIGER_YEAR) -> Path:
    """`layer` is "roads" or "edges"."""
    return RAW_DIR / "roadway" / "tiger" / f"tl_{year}_{state_fips}{county_fips}_{layer}.zip"


def hpms_parquet_path(state_usps: str, county_fips: str, year: int = HPMS_YEAR) -> Path:
    return RAW_DIR / "roadway" / "hpms" / f"{state_usps}_{county_fips}_{year}.parquet"


def download_tiger(layer: str, state_fips: str, county_fips: str, year: int = TIGER_YEAR) -> Path:
    """Download one TIGER county zip (`layer` "roads" or "edges") unless already present."""
    dest = tiger_zip_path(layer, state_fips, county_fips, year)
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = TIGER_URL.format(year=year, layer=layer.upper(), fips=f"{state_fips}{county_fips}",
                           suffix=layer)
    print(f"roadway[download]: {url}")
    urllib.request.urlretrieve(url, dest)
    return dest


def _query_page(url: str, where: str, offset: int, bbox: tuple | None = None,
                retries: int = 3) -> dict:
    q = {"where": where, "outFields": ",".join(HPMS_FIELDS), "outSR": 4326, "f": "geojson",
         "orderByFields": "objectid", "resultOffset": offset, "resultRecordCount": _PAGE}
    if bbox is not None:
        q.update(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope",
                 inSR=4326, spatialRel="esriSpatialRelIntersects")
    params = urllib.parse.urlencode(q)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(f"{url}?{params}", timeout=120) as resp:
                return json.load(resp)
        except Exception:  # noqa: BLE001 - transient server/network errors; retry then raise
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def _query_all(url: str, where: str, bbox: tuple | None = None) -> gpd.GeoDataFrame:
    features, offset = [], 0
    while True:
        page = _query_page(url, where, offset, bbox)
        if "error" in page:
            raise RuntimeError(f"HPMS query failed ({url}, {where}): {page['error']}")
        batch = page.get("features", [])
        features.extend(batch)
        if len(batch) < _PAGE:
            break
        offset += _PAGE
    if not features:
        return gpd.GeoDataFrame(columns=[*HPMS_FIELDS, "geometry"], geometry="geometry",
                                crs="EPSG:4326")
    return gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")[[*HPMS_FIELDS, "geometry"]]


def _pull_county(state_usps: str, county_fips: str, year: int) -> gpd.GeoDataFrame:
    url = HPMS_URL.format(st=state_usps, year=year)
    mainline = _query_all(url, (
        f"county_id={int(county_fips)} AND f_system IN ({','.join(map(str, F_SYSTEM_PULL))})"
        f" AND facility_type IN ({','.join(map(str, FACILITY_MAINLINE))})"))
    if mainline.empty:
        return mainline
    x0, y0, x1, y1 = mainline.total_bounds
    pad = _RAMP_BBOX_PAD_DEG
    ramps = _query_all(url, f"facility_type={FACILITY_RAMP}", (x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    return gpd.GeoDataFrame(pd.concat([mainline, ramps], ignore_index=True), crs="EPSG:4326")


def download_hpms(state_fips: str, county_fips: str, year: int = HPMS_YEAR,
                  refresh: bool = False) -> Path:
    """Pull one county's HPMS sections (mainline f_system 1-4 + ramps) unless present."""
    st = STATE_USPS[state_fips]
    dest = hpms_parquet_path(st, county_fips, year)
    if dest.exists() and not refresh:
        return dest
    print(f"roadway[download]: querying HPMS_FULL_{st}_{year} county {county_fips}")
    raw = _pull_county(st, county_fips, year)
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw.to_parquet(dest)
    print(f"roadway[download]: {st} {county_fips} -> {len(raw):,} sections -> {dest}")
    return dest
