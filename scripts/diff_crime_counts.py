"""Data diff for feature family ``crime`` (#49): the frozen Python counts vs the SQL ones.

``legacy`` runs today's Python cleaning, block-group join and counts for every city, up to
``merge_all_bgs_with_crimes`` (before the population join), and writes:
- ``crime_features.legacy_crime_counts``: one row per city x geoid of the analysis set;
- ``data/interim/legacy_crime/incidents.parquet``: one row per kept incident, with its
  block group and category, keyed on (city, source_row, split_ord);
- ``data/interim/legacy_crime/steps.parquet``: rows left after each cleaning step.

It never touches the ``data/interim/bg_crime`` cache.

    poetry run python scripts/diff_crime_counts.py legacy
"""
import argparse
import contextlib
import io
import re
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore")

import pandas as pd                                               # noqa: E402

from crime_blockgroup_mapping.boundaries import (                 # noqa: E402
    label_bgs_within_city, load_city_boundary, load_state_block_groups,
)
from crime_blockgroup_mapping.config import INTERIM_DIR           # noqa: E402
from crime_blockgroup_mapping.constants import CITIES             # noqa: E402
from crime_blockgroup_mapping.crime import (                      # noqa: E402
    aggregate_by_bg_category, load_crime_data, map_crime_categories,
    merge_all_bgs_with_crimes, normalize_columns, sjoin_crimes_to_bgs,
)
from features.data_diff import write_legacy                       # noqa: E402
from regression_modelling.data_wrangling.dataset import pull_raw_incidents  # noqa: E402

COUNTS = "crime_counts"
KEY = ["city", "geoid"]
INCIDENT_KEY = ["city", "source_row", "split_ord"]
LEGACY_DIR = INTERIM_DIR / "legacy_crime"

# load_crime_data is frozen and only prints its step counts, so they are read from its output.
STEP_PATTERNS = {
    "in_year":         r"year_filter .*: kept ([\d,]+) of",
    "split":           r"explode on .* -> ([\d,]+) rows",
    "placeholder_out": r"drop_points: removed ([\d,]+)",
    "deduplicated":    r"dedup on .*: kept ([\d,]+) of",
    "with_point":      r"crime data: ([\d,]+) rows with valid coords",
    "matched_to_bg":   r"Matched to BG: ([\d,]+)",
}


def parse_steps(log: str) -> dict[str, int]:
    """Row counts per cleaning step; a step the city doesn't use is absent."""
    hits = {step: re.search(pattern, log) for step, pattern in STEP_PATTERNS.items()}
    return {step: int(m[1].replace(",", "")) for step, m in hits.items() if m}


def python_city(city: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """The frozen pipeline for one city: counts, incidents and step counts."""
    cfg = CITIES[city]
    raw = pull_raw_incidents(city)
    dates = normalize_columns(raw)[cfg.date_col]
    unparsed = int((pd.to_datetime(dates, errors="coerce").isna() & dates.notna()).sum())

    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        bg = label_bgs_within_city(load_state_block_groups(cfg), load_city_boundary(cfg))
        crime = map_crime_categories(sjoin_crimes_to_bgs(load_crime_data(cfg, raw=raw), bg), cfg)
        counts = merge_all_bgs_with_crimes(bg, aggregate_by_bg_category(crime))

    steps = {"city": city, "raw": len(raw), "dates_null": int(dates.isna().sum()),
             "dates_unparsed": unparsed, **parse_steps(log.getvalue())}
    if len(crime) != steps["with_point"]:
        raise RuntimeError(f"{city}: {len(crime) - steps['with_point']:,} extra rows from "
                           "points inside more than one block group")

    # A cell's split rows share one point, so cleaning keeps or drops them together and
    # their order within source_row is the position in the cell.
    incidents = pd.DataFrame({
        "city": city,
        "source_row": crime["source_row"].astype("int64").values,
        "split_ord": crime.groupby("source_row").cumcount().values,
        "geoid": crime["bg_key"].values,
        "crime_category": crime["crime_category"].values,
    })
    counts = pd.DataFrame(counts.drop(columns=["geometry", "bg_key"])).assign(city=city)
    count_cols = [c for c in counts.columns if c.endswith("_count")]
    counts[count_cols] = counts[count_cols].astype("int64")
    return counts[KEY + ["within_city"] + sorted(count_cols)], incidents, steps


def legacy() -> int:
    counts, incidents, steps = [], [], []
    for city in CITIES:
        c, i, s = python_city(city)
        counts.append(c), incidents.append(i), steps.append(s)
        print(f"{city}: {len(c):,} BGs, {int(c['total_count'].sum()):,} incidents counted",
              flush=True)
    LEGACY_DIR.mkdir(parents=True, exist_ok=True)
    pd.concat(incidents, ignore_index=True).to_parquet(LEGACY_DIR / "incidents.parquet")
    steps = pd.DataFrame(steps)
    steps.to_parquet(LEGACY_DIR / "steps.parquet")
    print(steps.to_string(index=False))

    out = pd.concat(counts, ignore_index=True)
    # A city whose codes never map to a category has no column for it (New York: fire).
    count_cols = sorted(c for c in out.columns if c.endswith("_count"))
    out[count_cols] = out[count_cols].fillna(0).astype("int64")
    if out.duplicated(KEY).any() or out.isna().any().any():
        raise RuntimeError("legacy counts have duplicate keys or missing values")
    tbl = write_legacy(COUNTS, out)
    print(f"{tbl.full_table_id}: {tbl.num_rows:,} rows")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["legacy"])
    parser.parse_args()
    sys.exit(legacy())
