"""Shared BigQuery load helpers for every source loader.

Loads replace the whole table (``WRITE_TRUNCATE``), so every loader is safe to rerun.
Geometry columns are written as WGS84 ``GEOGRAPHY``: BigQuery has no other CRS.
"""
from collections.abc import Sequence

import geopandas as gpd
import pandas as pd
from google.cloud import bigquery

from crime_blockgroup_mapping.constants import BQ_PROJECT
from ingestion.constants import BQ_LOCATION

_client: bigquery.Client | None = None


def client() -> bigquery.Client:
    global _client
    if _client is None:
        _client = bigquery.Client(project=BQ_PROJECT, location=BQ_LOCATION)
    return _client


def table_id(dataset: str, table: str) -> str:
    return f"{BQ_PROJECT}.{dataset}.{table}"


def ensure_dataset(dataset: str, description: str | None = None) -> None:
    ds = bigquery.Dataset(f"{BQ_PROJECT}.{dataset}")
    ds.location = BQ_LOCATION
    if description:
        ds.description = description
    client().create_dataset(ds, exists_ok=True)


def to_bq_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, list[bigquery.SchemaField]]:
    """Prepare a (Geo)DataFrame for loading.

    A GeoDataFrame's active geometry is reprojected to EPSG:4326 and written as WKT at full
    precision (shapely's default rounds to 6 decimals, ~0.1 m), with a ``GEOGRAPHY``
    schema field. Other columns keep BigQuery's type inference.
    """
    if not isinstance(df, gpd.GeoDataFrame):
        return df, []
    if df.crs is None:
        raise ValueError("GeoDataFrame has no CRS; set it before loading")
    geo_col = df.geometry.name
    gdf = df.to_crs(epsg=4326) if df.crs.to_epsg() != 4326 else df
    wkt = gdf.geometry.to_wkt(rounding_precision=-1).where(gdf.geometry.notna() & ~gdf.geometry.is_empty, None)
    frame = pd.DataFrame(gdf.drop(columns=geo_col)).assign(**{geo_col: wkt})
    return frame, [bigquery.SchemaField(geo_col, "GEOGRAPHY")]


def load_dataframe(df: pd.DataFrame, dataset: str, table: str, *,
                   description: str | None = None, **job_options) -> bigquery.Table:
    """Replace ``dataset.table`` with ``df``; returns the loaded table.

    ``job_options`` pass through to ``LoadJobConfig`` (e.g. ``clustering_fields``).
    """
    ensure_dataset(dataset)
    frame, schema = to_bq_frame(df)
    config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE", schema=schema,
                                    **job_options)
    tid = table_id(dataset, table)
    client().load_table_from_dataframe(frame, tid, job_config=config).result()
    return _describe(tid, description)


def load_from_gcs(uris: str | Sequence[str], dataset: str, table: str, *,
                  source_format: str,
                  schema: Sequence[bigquery.SchemaField] | None = None,
                  description: str | None = None, **job_options) -> bigquery.Table:
    """Replace ``dataset.table`` with files loaded straight from GCS (CSV, Parquet, ...).

    Without ``schema`` BigQuery autodetects types. ``job_options`` pass through to
    ``LoadJobConfig`` (e.g. ``skip_leading_rows=1``).
    """
    ensure_dataset(dataset)
    config = bigquery.LoadJobConfig(
        source_format=source_format, write_disposition="WRITE_TRUNCATE",
        schema=schema, autodetect=schema is None, **job_options)
    tid = table_id(dataset, table)
    client().load_table_from_uri(uris, tid, job_config=config).result()
    return _describe(tid, description)


def _describe(tid: str, description: str | None) -> bigquery.Table:
    tbl = client().get_table(tid)
    if description and tbl.description != description:
        tbl.description = description
        tbl = client().update_table(tbl, ["description"])
    return tbl
