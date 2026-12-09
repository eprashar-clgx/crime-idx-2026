"""Registry of ingested sources: who publishes each, how often, and where it lands."""
from dataclasses import dataclass

from crime_blockgroup_mapping.constants import GCS_ROOT
from ingestion.boundaries.constants import BOUNDARIES_TABLES
from ingestion.city_crime.constants import CITY_CRIME_TABLES, SNAPSHOT as CITY_CRIME_SNAPSHOT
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
        update_frequency="per portal: mostly daily or weekly; some monthly or annual (docs/end_to_end_pipeline.md)",
        gcs_prefix=raw_gcs_prefix("city_crime"),
        tables=CITY_CRIME_TABLES,
        issue=26,
        snapshot=CITY_CRIME_SNAPSHOT,
    ),
    "transit": IngestSource(
        name="transit",
        publisher="Transit agencies, via the Mobility Database (GTFS)",
        update_frequency="Mobility Database checks feeds daily; agencies publish on service changes",
        gcs_prefix=raw_gcs_prefix("transit"),
        tables=TRANSIT_TABLES,
        issue=27,
        snapshot="2026-10-02",  # GCS copy; each feed's own stamp is in `feed_snapshot`
    ),
    "roadway": IngestSource(
        name="roadway",
        publisher="US Census Bureau (TIGER/Line) and FHWA (HPMS)",
        update_frequency="annual (TIGER vintage Y in Sep-Nov of Y; HPMS year Y published in Y+1)",
        gcs_prefix=raw_gcs_prefix("roadway"),
        tables=tuple(f"{ROADWAY_DATASET}.{t}" for t in ROADWAY_TABLES),
        issue=28,
        snapshot="2026-10-02",
    ),
    "boundaries": IngestSource(
        name="boundaries",
        publisher="US Census Bureau (cartographic boundary files, 1:500k)",
        update_frequency="annual (vintage Y published in the first half of Y+1)",
        gcs_prefix=raw_gcs_prefix("boundaries"),
        tables=BOUNDARIES_TABLES,
        issue=45,
        snapshot="2026-10-02",  # GCS copy; Census build dates are in the table descriptions
    ),
    "location_inc": IngestSource(
        name="location_inc",
        publisher="Location Inc (derived from ACS, Census and POI data)",
        update_frequency="to confirm (upstream ACS 5-year: annual, December)",
        gcs_prefix=GCS_ROOT,
        tables=(),
        issue=21,
    ),
    "fbi_ucr": IngestSource(
        name="fbi_ucr",
        publisher="FBI Uniform Crime Reporting (UCR)",
        update_frequency="FBI: annual, August of Y+1; Location Inc cycle to confirm",
        gcs_prefix=f"{GCS_ROOT}/crime/2025",
        tables=(),
        issue=22,
    ),
}


def table_ids(source: str) -> tuple[str, ...]:
    return INGEST_SOURCES[source].tables
