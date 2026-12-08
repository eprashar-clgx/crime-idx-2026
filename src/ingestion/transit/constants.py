"""Which GTFS files are loaded, and the BigQuery tables they land in."""

DATASET = "transit"

# GTFS files the transit features read; each lands in `transit.gtfs_{file}`, combined
# across feeds. `frequencies` matters for headway-based feeds (CTA, PRT, DDOT).
GTFS_FILES = ("stops", "routes", "trips", "stop_times",
              "calendar", "calendar_dates", "frequencies")

# One row per GTFS file loaded, with its columns in file order (`transit.gtfs_files`).
MANIFEST_TABLE = "gtfs_files"

# Columns the loader adds to every `gtfs_*` row.
KEY_COLS = ("city", "feed_id", "feed_snapshot", "file_row")

TRANSIT_TABLES = tuple(
    f"{DATASET}.{t}" for t in (MANIFEST_TABLE, *(f"gtfs_{f}" for f in GTFS_FILES))
)
