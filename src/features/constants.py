"""Feature-family registry and the defaults the runner fills into every SQL step."""
from dataclasses import dataclass

from crime_blockgroup_mapping.constants import (
    BQ_PROJECT, BQ_STAGING_DATASET, IDAP_PROJECT, IMAGERY_PROJECT,
)
from ingestion.city_crime.constants import DATASET as CITY_CRIME_DATASET
from ingestion.roadway.constants import DATASET as ROADWAY_DATASET, HPMS_YEAR, TIGER_YEAR
from ingestion.transit.constants import DATASET as TRANSIT_DATASET

FEATURE_DATASET = "crime_features"
FEATURE_DATASET_DESCRIPTION = (
    "Feature SQL output (src/features, ADR 0021): stg_* cleaned, bg_* block-group "
    "features, legacy_* Python output for the data diff."
)

# Cartographic polygons loaded by the boundaries loader (#45); TIGER switch measured in #52.
BOUNDARIES_DATASET = "crime_boundaries"
BG_BOUNDARY_TABLE = "cb_bg_2025"
PLACE_BOUNDARY_TABLE = "cb_place_2024"

# Store points read by the risky-facility step; #68 moves them to crime_points_of_interest.
POI_DATASET = BQ_STAGING_DATASET

# Each transit feed uses its full-service weekday nearest this date.
TRANSIT_TARGET_DATE = "2025-06-04"

# Placeholders every step can use. Overrides passed to the runner win; an unknown
# placeholder is an error. Literal braces in SQL must be doubled: {{ }}.
SQL_DEFAULTS = {
    "bq_project":           BQ_PROJECT,
    "idap_project":         IDAP_PROJECT,
    "imagery_project":      IMAGERY_PROJECT,
    "features_dataset":     FEATURE_DATASET,
    "boundaries_dataset":   BOUNDARIES_DATASET,
    "bg_boundary_table":    BG_BOUNDARY_TABLE,
    "place_boundary_table": PLACE_BOUNDARY_TABLE,
    "city_crime_dataset":   CITY_CRIME_DATASET,
    "transit_dataset":      TRANSIT_DATASET,
    "roadway_dataset":      ROADWAY_DATASET,
    "poi_dataset":          POI_DATASET,
    "transit_target_date":  TRANSIT_TARGET_DATE,
    "tiger_year":           TIGER_YEAR,
    "hpms_year":            HPMS_YEAR,
}


@dataclass(frozen=True)
class FeatureFamily:
    name: str                         # folder under src/features/ and the bg_<name> table
    depends_on: tuple[str, ...] = ()  # families whose tables this one reads
    issue: int | None = None


# Each family's port issue (#33) registers it here when its SQL lands.
FEATURE_FAMILIES: dict[str, FeatureFamily] = {
    "city": FeatureFamily("city", issue=54),  # output is stg_city_bgs (ADR 0022)
    # Outputs are stg_crime_incidents and bg_crime_counts; the target (#50) adds its steps here.
    "crime": FeatureFamily("crime", depends_on=("city",), issue=49),
    "transit": FeatureFamily("transit", depends_on=("city",), issue=47),
    "roadway": FeatureFamily("roadway", depends_on=("city",), issue=48),
}
