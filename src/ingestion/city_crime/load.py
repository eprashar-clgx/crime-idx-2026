"""Load the city crime incident files from GCS into BigQuery: ``python -m ingestion.city_crime``.

Raw tables (one per city, ``<city>_<year with most rows>_<snapshot>``):
- every published column, as STRING, under its original header. The CSV is parsed the way
  ``load_crime_data`` parses it (python engine, malformed lines skipped), so the cleaning
  sees the same rows from BigQuery as from the file;
- ``source_row``: 1-based row order in the parsed file, which ``load_crime_data`` needs
  because its de-duplication keeps the first row of each group;
- ``geom``: the WGS84 point ``load_crime_data`` builds, at full precision (NULL when the
  row has no usable coordinates). Projected sources are reprojected here, since BigQuery
  can't.

City config tables, rewritten from ``CITIES`` on every run (``CITIES`` stays the source of
truth): ``city_config``, ``city_code_map``, ``city_refine_patterns``, ``city_drop_points``.
Column names in them are the raw tables' published headers.
"""
import csv
from dataclasses import dataclass

import fsspec
import geopandas as gpd
import numpy as np
import pandas as pd

from crime_blockgroup_mapping.constants import CITIES, CityConfig
from crime_blockgroup_mapping.crime import crime_points, normalize_columns, read_crime_file
from ingestion.bigquery import client, load_dataframe, table_id
from ingestion.city_crime import CONFIG_TABLES, DATASET, raw_table_id, raw_table_name
from ingestion.config import RAW_GCS_ROOT
from ingestion.constants import INGEST_SOURCES

TARGET_YEAR = 2025  # the year the model uses; a raw table whose busiest year differs is flagged


@dataclass
class ParseStats:
    """How the parsed row count relates to the file."""
    lines: int | None = None          # physical lines (CSV only)
    records: int | None = None        # CSV records incl. the header, as the csv module reads them
    blank: int = 0                    # blank records, which pandas skips
    bad_lines: int = 0                # malformed lines skipped (too many fields)
    rows: int = 0                     # rows loaded

    def explained(self) -> bool:
        return self.records is None or self.records == 1 + self.rows + self.bad_lines + self.blank

    def __str__(self) -> str:
        if self.records is None:
            return f"{self.rows:,} rows parsed from the sheet"
        multiline = self.lines - self.records
        return (f"{self.lines:,} lines = {self.records:,} CSV records + {multiline:,} extra lines "
                f"inside quoted fields; records = 1 header + {self.rows:,} rows loaded + "
                f"{self.bad_lines:,} malformed lines skipped + {self.blank:,} blank")


def gcs_uri(cfg: CityConfig) -> str:
    return f"{RAW_GCS_ROOT}/{cfg.crime_csv.removeprefix('raw/')}"


def _count_csv_records(uri: str) -> tuple[int, int, int]:
    with fsspec.open(uri, "rt", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        records = blank = 0
        for row in reader:
            records += 1
            blank += not row
        return reader.line_num, records, blank


def parse_city(city: str) -> tuple[pd.DataFrame, ParseStats]:
    """Read ``city``'s file from GCS as text, as published, and account for its rows."""
    cfg = CITIES[city]
    uri = gcs_uri(cfg)
    if uri.lower().endswith((".xlsx", ".xls")):
        df = read_crime_file(cfg, uri)
        return df, ParseStats(rows=len(df))
    bad: list = []
    df = read_crime_file(cfg, uri, dtype=str, on_bad_lines=lambda line: bad.append(line))
    lines, records, blank = _count_csv_records(uri)
    return df, ParseStats(lines=lines, records=records, blank=blank, bad_lines=len(bad), rows=len(df))


def busiest_year(df: pd.DataFrame, cfg: CityConfig) -> int:
    """Year of ``cfg.date_col`` with the most rows (``df`` has normalized columns)."""
    dt = pd.to_datetime(df[cfg.date_col], errors="coerce")
    if getattr(dt.dtype, "tz", None) is not None:
        dt = dt.dt.tz_localize(None)
    return int(dt.dt.year.value_counts().idxmax())


def raw_frame(df: pd.DataFrame, cfg: CityConfig) -> tuple[gpd.GeoDataFrame, int]:
    """Add ``source_row`` and the WGS84 ``geom`` to the parsed file.

    Points outside lon/lat bounds after reprojection are written as NULL, since BigQuery
    rejects them; returns how many.
    """
    geom = crime_points(normalize_columns(df), cfg).to_crs(epsg=4326)
    usable = geom.notna() & ~geom.is_empty
    x = np.where(usable, geom.x, 0.0)
    y = np.where(usable, geom.y, 0.0)
    invalid = usable & ~(np.isfinite(x) & np.isfinite(y) & (np.abs(x) <= 180) & (np.abs(y) <= 90))
    geom = geom.where(~invalid)
    out = df.assign(source_row=np.arange(1, len(df) + 1), geom=geom.values)
    return gpd.GeoDataFrame(out, geometry="geom", crs="EPSG:4326"), int(invalid.sum())


def _describe(cfg: CityConfig, uri: str, snapshot: str, stats: ParseStats, year: int,
              n_invalid: int) -> str:
    coords = f"'{cfg.wkt_col}' (WKT)" if cfg.wkt_col else f"'{cfg.lon_col}'/'{cfg.lat_col}'"
    return (f"{cfg.name} crime incidents as published, from {uri} (snapshot {snapshot}, "
            f"issue #26). Published columns are STRING under their original headers; "
            f"'NA', 'NULL' and empty values are NULL. source_row: 1-based row order in the "
            f"parsed file. geom: WGS84 point from {coords} in {cfg.crs}, NULL when unusable"
            f"{f' ({n_invalid:,} out-of-range points set to NULL)' if n_invalid else ''}. "
            f"Rows: {stats}. Busiest year: {year}.")


def load_city(city: str, snapshot: str) -> str:
    """Parse, add the point and load ``city``'s raw table; returns its ``dataset.table`` id."""
    cfg = CITIES[city]
    uri = gcs_uri(cfg)
    df, stats = parse_city(city)
    if not stats.explained():
        raise RuntimeError(f"{city}: row count not explained by the file: {stats}")
    year = busiest_year(normalize_columns(df), cfg)
    if year != TARGET_YEAR:
        print(f"WARNING {city}: busiest year is {year}, not {TARGET_YEAR}")
    name = raw_table_name(city, year, snapshot)
    if f"{DATASET}.{name}" not in INGEST_SOURCES["city_crime"].tables:
        raise RuntimeError(f"{DATASET}.{name} is not in INGEST_SOURCES['city_crime'].tables; "
                           "register it before loading")
    gdf, n_invalid = raw_frame(df, cfg)
    tbl = load_dataframe(gdf, DATASET, name,
                         description=_describe(cfg, uri, snapshot, stats, year, n_invalid))
    if tbl.num_rows != stats.rows:
        raise RuntimeError(f"{city}: loaded {tbl.num_rows:,} rows, parsed {stats.rows:,}")
    print(f"{city}: {DATASET}.{name} | {stats}"
          + (f" | {n_invalid:,} out-of-range points -> NULL" if n_invalid else ""))
    return f"{DATASET}.{name}"


def _published_names(city: str) -> dict[str, str]:
    """Normalized column name (as in ``CityConfig``) → the raw table's published header."""
    headers = [f.name for f in client().get_table(raw_table_id(city)).schema
               if f.name not in ("source_row", "geom")]
    return dict(zip(normalize_columns(pd.DataFrame(columns=headers)).columns, headers))


def config_frames() -> dict[str, pd.DataFrame]:
    """The city config tables, built from ``CITIES`` and the raw tables' headers."""
    config, codes, refine, drops = [], [], [], []
    for city, cfg in CITIES.items():
        col = _published_names(city)
        pub = lambda c: col[c] if c else None
        start, end = cfg.year_filter or (None, None)
        config.append({
            "city": city, "name": cfg.name, "state_fips": cfg.state_fips,
            "place_fips": cfg.place_fips, "raw_table": raw_table_id(city),
            "source_uri": gcs_uri(cfg),
            "date_col": pub(cfg.date_col),
            "year_start": pd.Timestamp(start).date() if start else None,
            "year_end": pd.Timestamp(end).date() if end else None,
            "offense_col": pub(cfg.crime_type_col),
            "explode_delim": cfg.explode_delim or None,
            "dedup_keys": [pub(k) for k in cfg.dedup_keys],
            "refine_col": pub(cfg.refine_col),
            "wkt_col": pub(cfg.wkt_col), "lon_col": pub(cfg.lon_col),
            "lat_col": pub(cfg.lat_col), "source_crs": cfg.crs,
            "property_only": cfg.property_only,
        })
        codes += [{"city": city, "raw_code": str(k), "category": v}
                  for k, v in cfg.crime_type_mapping.items()]
        refine += [{"city": city, "raw_code": str(k), "pattern": v}
                   for k, v in cfg.refine_map.items()]
        drops += [{"city": city, "latitude": lat, "longitude": lon} for lat, lon in cfg.drop_points]
    return dict(zip(CONFIG_TABLES, map(pd.DataFrame, (config, codes, refine, drops))))


_CONFIG_DESCRIPTIONS = {
    "city_config": "Per-city cleaning settings from crime_blockgroup_mapping.constants.CITIES "
                   "(issue #26). Column-name fields hold the raw table's published headers. "
                   "Keep rows with year_start <= date < year_end.",
    "city_code_map": "Raw offence code -> crime category per city, from CITIES "
                     "crime_type_mapping. Codes not listed are unmapped.",
    "city_refine_patterns": "Per city and raw code, a regex that the city's refine_col must "
                            "match (case-insensitively) for the code's category to be kept. "
                            "Checked against BigQuery's RE2 on load.",
    "city_drop_points": "Geocoder placeholder points to discard, in the city's source_crs; "
                        "compare after rounding to 5 decimals.",
}


def load_config() -> None:
    for name, frame in config_frames().items():
        load_dataframe(frame, DATASET, name, description=_CONFIG_DESCRIPTIONS[name])
        print(f"{DATASET}.{name}: {len(frame):,} rows")
    # Fails if any refine pattern isn't valid RE2.
    client().query(f"SELECT COUNTIF(REGEXP_CONTAINS('', CONCAT('(?i)', pattern))) "
                   f"FROM `{table_id(DATASET, 'city_refine_patterns')}`"
                   ).result()


def load(cities=None, config: bool = True) -> None:
    snapshot = INGEST_SOURCES["city_crime"].snapshot
    if not snapshot:
        raise RuntimeError("set INGEST_SOURCES['city_crime'].snapshot before loading")
    for city in cities or CITIES:
        load_city(city, snapshot)
    if config:
        load_config()
