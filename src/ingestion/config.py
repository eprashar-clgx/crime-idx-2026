"""Paths only: where raw source files sit in GCS."""
from crime_blockgroup_mapping.constants import GCS_ROOT

# A copy of the local data/raw/ tree (2026-10-02), one folder per source.
RAW_GCS_ROOT = f"{GCS_ROOT}/crime/2025/data/raw"


def raw_gcs_prefix(source_dir: str) -> str:
    return f"{RAW_GCS_ROOT}/{source_dir}"
