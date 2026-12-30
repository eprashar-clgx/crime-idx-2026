"""Paths only for the regression_modelling task. Constants live in constants.py."""
from crime_blockgroup_mapping.config import PROJECT_ROOT, RAW_DIR, INTERIM_DIR

# all task SQL templates live under data_wrangling/sql/{build,pull,explore}
SQL_DIR = PROJECT_ROOT / "src" / "regression_modelling" / "data_wrangling" / "sql"


def source_parquet(name: str):
    return INTERIM_DIR / "sources" / f"{name}.parquet"


def features_source_parquet(name: str):
    """Cache of a SQL-built source (``backend="features"``), apart from the Python-built
    parquet of the same name, which the data diffs still need."""
    return INTERIM_DIR / "sources" / "features" / f"{name}.parquet"


def agency_parquet(name: str):
    """Cache for agency-level (police-jurisdiction) artifacts (data/interim/agency/).

    Task-1 agency comparison intermediates: the block-group -> agency crosswalk
    (`bg_akey_crosswalk`) and our BG predictor set rolled up to agency level
    (`agency_predictors`). Keyed by the UCR agency key `akey`.
    """
    return INTERIM_DIR / "agency" / f"{name}.parquet"


def features_parquet(name: str = "bg_predictors"):
    """Engineered BG predictor table (data/interim/features/{name}.parquet). Keyed by geoid."""
    return INTERIM_DIR / "features" / f"{name}.parquet"


def bias_parquet(name: str = "protected_attributes"):
    """Cache for the bias-testing-only protected-attribute table (data/interim/bias/).

    Kept in a separate tier from `sources/` so protected attributes can never be swept
    into the predictor matrix by construction (ADR 0004). Keyed by `geoid`.
    """
    return INTERIM_DIR / "bias" / f"{name}.parquet"


def experiments_dir():
    """Experiment log root (data/interim/experiments/): one summary + one out-of-sample
    prediction parquet per logged run (ADR 0010)."""
    return INTERIM_DIR / "experiments"


def transit_stops_parquet(city: str):
    """Per-stop feature intermediate for a city (data/interim/transit/stops/{city}.parquet)."""
    return INTERIM_DIR / "transit" / "stops" / f"{city}.parquet"


def transit_facilities_parquet(category: str):
    """Cached risky-facility point layer (data/interim/transit/facilities/{category}.parquet).

    Centroids of firmographics parcels for a co-location category (convenience/liquor/atm),
    pulled once from BigQuery then reused offline for the stop co-location join.
    """
    return INTERIM_DIR / "transit" / "facilities" / f"{category}.parquet"


def roadway_tiger_county_parquet(state_fips: str, county_fips: str, year: int = 2024):
    """Cached, filtered (MTFCC-relevant) county roads layer, reprojected to EPSG:5070.

    data/interim/roadway/tiger/{state_fips}{county_fips}_{year}.parquet — one per county,
    reused across cities without re-querying BigQuery each build.
    """
    return INTERIM_DIR / "roadway" / "tiger" / f"{state_fips}{county_fips}_{year}.parquet"


def roadway_tiger_junctions_parquet(state_fips: str, county_fips: str, year: int = 2024):
    """Cached street-junction points for one county, derived from TIGER EDGES topology.

    data/interim/roadway/tiger_junctions/{state_fips}{county_fips}_{year}.parquet — nodes
    where >= 3 public-street edges meet (EPSG:5070), with their degree.
    """
    return INTERIM_DIR / "roadway" / "tiger_junctions" / f"{state_fips}{county_fips}_{year}.parquet"


def roadway_tiger_edge_ends_parquet(state_fips: str, county_fips: str, year: int = 2024):
    """Cached endpoints of every TIGER road/path edge (MTFCC S1xxx) for one county.

    data/interim/roadway/tiger_edge_ends/{state_fips}{county_fips}_{year}.parquet — two rows
    per edge (from/to node id + EPSG:5070 x/y), the input to street-node degree.
    """
    return INTERIM_DIR / "roadway" / "tiger_edge_ends" / f"{state_fips}{county_fips}_{year}.parquet"


def roadway_hpms_county_parquet(state_usps: str, county_fips: str, year: int = 2024):
    """Cached HPMS sections for one county, as stored in BigQuery `roadway.hpms_{year}`.

    data/interim/roadway/hpms/{ST}_{county}_{year}.parquet, EPSG:4326 as received (f_system
    1-4 mainline + ramps). The raw pulls this was loaded from stay in data/raw/roadway/hpms/.
    """
    return INTERIM_DIR / "roadway" / "hpms" / f"{state_usps}_{county_fips}_{year}.parquet"
