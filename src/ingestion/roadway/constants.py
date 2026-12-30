"""Roadway source constants: BigQuery layout, vintages and the HPMS pull filter."""
DATASET = "roadway"
TIGER_YEAR = 2024
HPMS_YEAR = 2024
TIGER_LAYERS = ("roads", "edges")

# Raw tables: every attribute of every county file. The analysis tables are read only by the
# frozen Python build; #48 replaced them with `stg_roadway_tiger_*`, and #51 drops them.
TIGER_RAW = "tiger_{layer}_{year}"
TIGER_ANALYSIS = "tiger_{layer}_{year}_analysis"
HPMS_RAW = "hpms_{year}"

TABLES = (
    *(TIGER_RAW.format(layer=layer, year=TIGER_YEAR) for layer in TIGER_LAYERS),
    *(TIGER_ANALYSIS.format(layer=layer, year=TIGER_YEAR) for layer in TIGER_LAYERS),
    HPMS_RAW.format(year=HPMS_YEAR),
)

# HPMS sections pulled per county (download.py): f_system 1-4 mainline (facility_type 1-2)
# plus ramps (facility_type 4). See download.py for why type 6 is excluded.
F_SYSTEM_PULL = (1, 2, 3, 4)
FACILITY_MAINLINE = (1, 2)
FACILITY_RAMP = 4
HPMS_FIELDS = ("objectid", "route_id", "f_system", "facility_type", "aadt", "aadt_single_unit",
               "aadt_combination", "through_lanes", "access_control", "speed_limit", "nhs",
               "county_id")

# State FIPS -> USPS code (HPMS services and file names are keyed by postal code).
STATE_USPS = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT",
    "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL",
    "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD",
    "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE",
    "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND",
    "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV",
    "55": "WI", "56": "WY",
}
USPS_STATE = {usps: fips for fips, usps in STATE_USPS.items()}
