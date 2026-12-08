"""City crime source constants: the BigQuery layout and the snapshot loaded."""
DATASET = "crime_incidents"
SNAPSHOT = "2026-12-08"  # date of the GCS copy loaded (YYYY-MM-DD)
TARGET_YEAR = 2025       # the year the model uses; a feed whose busiest year differs is flagged

# Raw tables: one per city, as published, named after the dataset's existing convention.
# <year> is the year of `date_col` with the most rows; the loader recomputes it and refuses
# to load if it no longer matches RAW_YEARS.
RAW_TABLE = "{city}_{year}_{snapshot}"
RAW_YEARS = {
    "houston": 2025, "chicago": 2025, "atlanta": 2025, "sacramento": 2025,
    "san_francisco": 2025, "pittsburgh": 2025, "kansas_city": 2025, "columbus": 2024,
    "jacksonville": 2023, "detroit": 2023, "philadelphia": 2025, "milwaukee": 2024,
    "baltimore": 2023, "dc": 2025, "oakland": 2025, "new_york": 2025, "dallas": 2025,
    "denver": 2022, "las_vegas": 2025, "seattle": 2025,
}
RAW_TABLES = {
    city: RAW_TABLE.format(city=city, year=year, snapshot=SNAPSHOT.replace("-", ""))
    for city, year in RAW_YEARS.items()
}

# Written from `CITIES` on every run; the SQL cleaning (#33) reads them.
CONFIG_TABLES = ("city_config", "city_code_map", "city_refine_patterns", "city_drop_points")

CITY_CRIME_TABLES = tuple(f"{DATASET}.{t}" for t in (*RAW_TABLES.values(), *CONFIG_TABLES))
