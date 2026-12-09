"""Pull one county from a `roadway` BigQuery table (loaded by `ingestion.roadway`).

FROZEN (ADR 0021): being ported to SQL in `src/features/roadway/` (#48).
Don't edit this module; change the SQL. Kept until the final model-level check (#51).
"""
from __future__ import annotations

from collections.abc import Iterable

import geopandas as gpd
import numpy as np
import shapely

from ingestion.constants import table_ids
from regression_modelling.data_wrangling.sources import run_bq_pull


def roadway_table(table: str) -> str:
    """`dataset.table` id, checked against INGEST_SOURCES["roadway"].tables."""
    tid = f"roadway.{table}"
    if tid not in table_ids("roadway"):
        raise KeyError(f"{tid} is not in INGEST_SOURCES['roadway'].tables")
    return tid


def pull_county(sql_name: str, table: str, state_fips: str, county_fips: str, crs: str,
                int_cols: Iterable[str] = (), decimals: int | None = None) -> gpd.GeoDataFrame:
    """Run sql/pull/{sql_name}.sql for one county; `geometry_wkb` becomes the geometry.

    `crs` tags the lon/lat as read (TIGER: EPSG:4269, see ingestion.roadway.load).
    `int_cols` are cast from BigQuery's nullable Int64 back to int64, or to float64 (NaN) when
    they hold nulls, as in the files they were loaded from (e.g. HPMS ramp `county_id`).
    `decimals` rounds lon/lat back to the source's precision: GEOGRAPHY returns coordinates up
    to ~1e-14 deg off, which flips exact point-on-BG-boundary tests for TIGER-derived points.
    """
    df = run_bq_pull(sql_name, table=roadway_table(table), state_fips=state_fips,
                     county_fips=county_fips)
    geometry = gpd.GeoSeries.from_wkb(df.pop("geometry_wkb").to_numpy(), crs=crs)
    if decimals is not None:
        geometry = gpd.GeoSeries(shapely.transform(geometry.values,
                                                   lambda c: np.round(c, decimals)), crs=crs)
    df = df.astype({c: "float64" if df[c].isna().any() else "int64" for c in int_cols})
    return gpd.GeoDataFrame(df, geometry=geometry, crs=crs)
