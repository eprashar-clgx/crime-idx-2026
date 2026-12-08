"""Load the GTFS feed zips from GCS into BigQuery (``transit.gtfs_*``).

Every zip under ``raw/transit/<city>/<feed_id>-<snapshot>.zip`` is loaded; the city is
its folder name and only the latest snapshot of each feed counts. BigQuery can't read
zips, so the files are parsed here. Values are kept exactly as published: every GTFS
column is ``STRING`` and only empty fields become NULL. Nothing is trimmed or typed;
that cleaning is SQL (ADR 0015, #33).

Each row also carries ``city``, ``feed_id``, ``feed_snapshot`` (the zip's date stamp)
and ``file_row`` (0-based row in its file, to restore file order). A feed shared by two
cities (BART for San Francisco and Oakland) is loaded once per city. The combined tables
hold the union of all feeds' columns, so ``transit.gtfs_files`` lists each file's own
columns and row count.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

import pandas as pd
from gcsfs import GCSFileSystem

from crime_blockgroup_mapping.constants import GCS_PROJECT
from ingestion import bigquery
from ingestion.config import raw_gcs_prefix
from ingestion.transit.constants import DATASET, GTFS_FILES, KEY_COLS, MANIFEST_TABLE

_ZIP_NAME = re.compile(r"^(?P<feed_id>.+)-(?P<snapshot>\d{8,})\.zip$")


@dataclass(frozen=True)
class FeedZip:
    city: str
    feed_id: str
    feed_snapshot: str
    uri: str


def parse_zip_name(name: str) -> tuple[str, str]:
    """``mdb-389-20260917.zip`` → ``("mdb-389", "20260917")``."""
    m = _ZIP_NAME.match(name)
    if not m:
        raise ValueError(f"not a <feed_id>-<snapshot>.zip name: {name!r}")
    return m["feed_id"], m["snapshot"]


def list_feed_zips(fs: GCSFileSystem) -> list[FeedZip]:
    """Latest snapshot of every (city, feed) zip under the GCS transit prefix."""
    prefix = raw_gcs_prefix("transit").removeprefix("gs://")
    latest: dict[tuple[str, str], FeedZip] = {}
    for path in sorted(fs.glob(f"{prefix}/*/*.zip")):
        city, name = path.split("/")[-2:]
        feed_id, snapshot = parse_zip_name(name)
        latest[(city, feed_id)] = FeedZip(city, feed_id, snapshot, f"gs://{path}")
    return sorted(latest.values(), key=lambda z: (z.city, z.feed_id))


def read_gtfs_tables(data: bytes) -> dict[str, pd.DataFrame]:
    """Parse the GTFS files at the zip's root into all-string frames.

    Same file rules as ``gtfs_kit.read_feed``: root-level ``{file}.txt`` only, empty
    files skipped, ``utf-8-sig`` decoding and column names stripped. Values are not
    altered; only empty fields become missing.
    """
    tables = {}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = set(zf.namelist())
        for file in GTFS_FILES:
            name = f"{file}.txt"
            if name not in names or zf.getinfo(name).file_size == 0:
                continue
            with zf.open(name) as fh:
                df = pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""],
                                 encoding="utf-8-sig")
            df.columns = [c.strip() for c in df.columns]
            if clash := set(df.columns) & set(KEY_COLS):
                raise ValueError(f"{name} has columns {sorted(clash)} that the loader adds")
            tables[file] = df
    return tables


def main() -> None:
    fs = GCSFileSystem(project=GCS_PROJECT)
    zips = list_feed_zips(fs)
    print(f"transit: {len(zips)} feed zip(s) under {raw_gcs_prefix('transit')}")

    parts: dict[str, list[pd.DataFrame]] = {f: [] for f in GTFS_FILES}
    manifest = []
    for z in zips:
        tables = read_gtfs_tables(fs.cat_file(z.uri))
        for file, df in tables.items():
            manifest.append({"city": z.city, "feed_id": z.feed_id,
                             "feed_snapshot": z.feed_snapshot, "gcs_uri": z.uri,
                             "file": file, "columns": list(df.columns), "n_rows": len(df)})
            keys = pd.DataFrame({"city": z.city, "feed_id": z.feed_id,
                                 "feed_snapshot": z.feed_snapshot,
                                 "file_row": range(len(df))})
            parts[file].append(pd.concat([keys, df], axis=1))
        print(f"  {z.city}/{z.feed_id}-{z.feed_snapshot}: "
              + ", ".join(f"{f}={len(t):,}" for f, t in tables.items()))

    for file, frames in parts.items():
        df = pd.concat(frames, ignore_index=True)
        gtfs_cols = [c for c in df.columns if c not in KEY_COLS]
        df[gtfs_cols] = df[gtfs_cols].astype(pd.StringDtype("pyarrow"))
        bigquery.load_dataframe(
            df, DATASET, f"gtfs_{file}",
            description=f"GTFS {file}.txt of every transit feed, values as published "
                        "(all STRING). Loaded by ingestion.transit (#27).",
            clustering_fields=["city", "feed_id"])
        print(f"transit.gtfs_{file}: {len(df):,} rows")

    bigquery.load_dataframe(
        pd.DataFrame(manifest), DATASET, MANIFEST_TABLE,
        description="One row per GTFS file loaded into transit.gtfs_*: its feed, source "
                    "zip, columns in file order and row count. Loaded by ingestion.transit (#27).")
    print(f"transit.{MANIFEST_TABLE}: {len(manifest)} files")
