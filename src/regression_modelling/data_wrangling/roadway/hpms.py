"""Load FHWA HPMS road sections (functional class + AADT) for one county.

FROZEN (ADR 0021): being ported to SQL in `src/features/roadway/` (#48).
Don't edit this module; change the SQL. Kept until the final model-level check (#51).

HPMS is the federal Highway Performance Monitoring System: state DOTs report every
Federal-aid road section with its FHWA functional classification (`f_system`) and traffic
counts (`aadt`). It's the authoritative definition of "arterial" — TIGER's S1200 only covers
numbered highways, so most big-city arterials sit unlabeled inside S1400. US federal
publication, no licence restrictions stated (see docs/features/roadway_plan.md §5).

The sections pulled from FHWA's ArcGIS service (`ingestion.roadway.download`: f_system 1-4
mainline + ramps) are loaded to BigQuery `roadway.hpms_2024` by `ingestion.roadway`. Read
per county from there and cached as received (EPSG:4326) to
data/interim/roadway/hpms/{ST}_{county}_{year}.parquet.
"""
from __future__ import annotations

import geopandas as gpd
import pandas as pd

from ingestion.roadway.constants import (
    FACILITY_MAINLINE, HPMS_FIELDS, HPMS_RAW, HPMS_YEAR, STATE_USPS,
)
from regression_modelling.config import roadway_hpms_county_parquet
from regression_modelling.data_wrangling.roadway.bq import pull_county

F_SYSTEM_ARTERIAL = (3, 4)
F_SYSTEM_INTERSTATE = (1,)
_INT_FIELDS = ("objectid", "f_system", "facility_type", "aadt", "county_id")

_EQUAL_AREA_CRS = "EPSG:5070"

def load_county_hpms(state_fips: str, county_fips: str, year: int = HPMS_YEAR,
                     refresh: bool = False) -> gpd.GeoDataFrame:
    """HPMS mainline sections (f_system 1-4) + ramps for one county, in EPSG:5070."""
    st = STATE_USPS[state_fips]
    cache = roadway_hpms_county_parquet(st, county_fips, year)
    if cache.exists() and not refresh:
        raw = gpd.read_parquet(cache)
    else:
        raw = pull_county("roadway_hpms", HPMS_RAW.format(year=year), state_fips, county_fips,
                          crs="EPSG:4326", int_cols=_INT_FIELDS)
        cache.parent.mkdir(parents=True, exist_ok=True)
        raw.to_parquet(cache)
        print(f"roadway[hpms]: {st} {county_fips} -> {len(raw):,} sections "
              f"(f_system 1-4 mainline + ramps) -> {cache}")
    return raw.to_crs(_EQUAL_AREA_CRS)


def load_hpms_for_counties(counties: list[tuple[str, str]], year: int = HPMS_YEAR,
                           refresh: bool = False) -> gpd.GeoDataFrame:
    """Concat HPMS sections across every (state_fips, county_fips) pair a city touches."""
    frames = [load_county_hpms(s, c, year, refresh=refresh) for s, c in counties]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return gpd.GeoDataFrame(columns=[*HPMS_FIELDS, "geometry"], geometry="geometry", crs=_EQUAL_AREA_CRS)
    # Ramps come from padded bboxes, so neighbouring counties overlap -> dedupe on objectid.
    out = pd.concat(frames, ignore_index=True).drop_duplicates("objectid")
    return gpd.GeoDataFrame(out, crs=_EQUAL_AREA_CRS).reset_index(drop=True)
