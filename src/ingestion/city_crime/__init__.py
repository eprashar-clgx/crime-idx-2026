"""City crime incident files → BigQuery ``crime_incidents`` (issue #26, ADRs 0015 and 0019).

``load`` writes one raw table per city (published columns as STRING, plus ``source_row``
and a WGS84 ``geom``) and the city config tables that the SQL cleaning reads. Readers
look up table ids with ``raw_table_id``.
"""
import re

from ingestion.bigquery import table_id
from ingestion.constants import INGEST_SOURCES

DATASET = "crime_incidents"
CONFIG_TABLES = ("city_config", "city_code_map", "city_refine_patterns", "city_drop_points")


def raw_table_name(city: str, year: int, snapshot: str) -> str:
    """``<city>_<year with most rows>_<snapshot YYYYMMDD>``, the dataset's naming convention."""
    return f"{city}_{year}_{snapshot.replace('-', '')}"


def raw_table_id(city: str) -> str:
    """Fully qualified id of ``city``'s raw table, from the ``INGEST_SOURCES`` registry."""
    pattern = re.compile(rf"{DATASET}\.{re.escape(city)}_\d{{4}}_\d{{8}}")
    hits = [t for t in INGEST_SOURCES["city_crime"].tables if pattern.fullmatch(t)]
    if len(hits) != 1:
        raise KeyError(f"expected one registered raw table for {city!r}, found {hits}")
    return table_id(*hits[0].split("."))
