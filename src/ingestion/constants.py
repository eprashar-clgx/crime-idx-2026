"""Registry of ingested sources: who publishes each, how often, and where it lands."""
from dataclasses import dataclass

from crime_blockgroup_mapping.constants import GCS_ROOT
from ingestion.config import raw_gcs_prefix
from ingestion.roadway.constants import DATASET as ROADWAY_DATASET, TABLES as ROADWAY_TABLES
from ingestion.transit.constants import TRANSIT_TABLES

BQ_LOCATION = "US"  # location of the project's existing datasets


@dataclass(frozen=True)
class IngestSource:
    name: str
    publisher: str
    update_frequency: str        # publisher's cadence; "to confirm" until checked (#29)
    gcs_prefix: str              # raw files as received
    tables: tuple[str, ...]      # "dataset.table" ids this source writes
    issue: int
    snapshot: str | None = None  # date of the copy loaded (YYYY-MM-DD)


# Each source's issue fills in its tables and snapshot when its loader lands.
INGEST_SOURCES: dict[str, IngestSource] = {
    "city_crime": IngestSource(
        name="city_crime",
        publisher="City open-data portals (20 cities)",
        update_frequency="to confirm (per portal)",
        gcs_prefix=raw_gcs_prefix("city_crime"),
        # Raw tables are <city>_<year with most rows>_<snapshot>; then the config tables.
        tables=(
            "crime_incidents.houston_2025_20261208",
            "crime_incidents.chicago_2025_20261208",
            "crime_incidents.atlanta_2025_20261208",
            "crime_incidents.sacramento_2025_20261208",
            "crime_incidents.san_francisco_2025_20261208",
            "crime_incidents.pittsburgh_2025_20261208",
            "crime_incidents.kansas_city_2025_20261208",
            "crime_incidents.columbus_2024_20261208",
            "crime_incidents.jacksonville_2023_20261208",
            "crime_incidents.detroit_2023_20261208",
            "crime_incidents.philadelphia_2025_20261208",
            "crime_incidents.milwaukee_2024_20261208",
            "crime_incidents.baltimore_2023_20261208",
            "crime_incidents.dc_2025_20261208",
            "crime_incidents.oakland_2025_20261208",
            "crime_incidents.new_york_2025_20261208",
            "crime_incidents.dallas_2025_20261208",
            "crime_incidents.denver_2022_20261208",
            "crime_incidents.las_vegas_2025_20261208",
            "crime_incidents.seattle_2025_20261208",
            "crime_incidents.city_config",
            "crime_incidents.city_code_map",
            "crime_incidents.city_refine_patterns",
            "crime_incidents.city_drop_points",
        ),
        issue=26,
        snapshot="2026-12-08",
    ),
    "transit": IngestSource(
        name="transit",
        publisher="Transit agencies, via the Mobility Database (GTFS)",
        update_frequency="to confirm (per feed)",
        gcs_prefix=raw_gcs_prefix("transit"),
        tables=TRANSIT_TABLES,
        issue=27,
        snapshot="2026-10-02",  # GCS copy; each feed's own stamp is in `feed_snapshot`
    ),
    "roadway": IngestSource(
        name="roadway",
        publisher="US Census Bureau (TIGER/Line) and FHWA (HPMS)",
        update_frequency="to confirm (annual releases)",
        gcs_prefix=raw_gcs_prefix("roadway"),
        tables=tuple(f"{ROADWAY_DATASET}.{t}" for t in ROADWAY_TABLES),
        issue=28,
        snapshot="2026-10-02",
    ),
    "location_inc": IngestSource(
        name="location_inc",
        publisher="Location Inc (derived from ACS, Census and POI data)",
        update_frequency="to confirm",
        gcs_prefix=GCS_ROOT,
        tables=(),
        issue=21,
    ),
    "fbi_ucr": IngestSource(
        name="fbi_ucr",
        publisher="FBI Uniform Crime Reporting (UCR)",
        update_frequency="to confirm (annual)",
        gcs_prefix=f"{GCS_ROOT}/crime/2025",
        tables=(),
        issue=22,
    ),
}


def table_ids(source: str) -> tuple[str, ...]:
    return INGEST_SOURCES[source].tables
