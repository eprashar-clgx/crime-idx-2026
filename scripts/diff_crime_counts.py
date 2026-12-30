"""Data diff for feature family ``crime`` (#49): the frozen Python counts vs the SQL ones.

``legacy`` runs today's Python cleaning, block-group join and counts for every city, up to
``merge_all_bgs_with_crimes`` (before the population join), and writes:
- ``crime_features.legacy_crime_counts``: one row per city x geoid of the analysis set;
- ``data/interim/legacy_crime/incidents.parquet``: one row per kept incident, with its
  block group and category, keyed on (city, source_row, split_ord);
- ``data/interim/legacy_crime/steps.parquet``: rows left after each cleaning step.

It never touches the ``data/interim/bg_crime`` cache.

``diff`` compares those with ``stg_crime_step_counts``, ``stg_crime_incidents`` and
``bg_crime_counts``: rows after each step, every incident whose block group or category
changed (with its distance to the legacy block group's edge, EPSG:5070 metres), then the
counts. Changed incidents and counts are saved next to the legacy files as CSV.

    poetry run python scripts/diff_crime_counts.py legacy
    poetry run python -m features crime          # with PYTHONPATH=src
    poetry run python scripts/diff_crime_counts.py diff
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

import geopandas as gpd                                           # noqa: E402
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
from features.constants import FEATURE_DATASET                    # noqa: E402
from features.data_diff import diff, diff_frames, write_legacy    # noqa: E402
from features.tables import read_table, stg_table                 # noqa: E402
from ingestion.bigquery import client, table_id                   # noqa: E402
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


def step_table() -> pd.DataFrame:
    """Rows after each step, Python next to SQL; a step the city doesn't use keeps the count
    of the step before it, as the SQL reports it."""
    py = pd.read_parquet(LEGACY_DIR / "steps.parquet").set_index("city")
    py["split"] = py["split"].fillna(py["in_year"])
    py["real_point"] = py["split"] - py["placeholder_out"].fillna(0)
    py["deduplicated"] = py["deduplicated"].fillna(py["real_point"])
    sql = read_table(stg_table("crime", "step_counts")).set_index("city").reindex(py.index)
    steps = ["raw", "in_year", "split", "real_point", "deduplicated", "with_point", "matched_to_bg"]
    return pd.concat({"python": py[steps].astype("int64"), "sql": sql[steps].astype("int64")},
                     axis=1).swaplevel(axis=1)[steps]


def sql_incidents() -> pd.DataFrame:
    tid = table_id(FEATURE_DATASET, stg_table("crime", "incidents"))
    return client().query(f"SELECT {', '.join(INCIDENT_KEY)}, geoid, crime_category, "
                          f"ST_X(geom) AS lon, ST_Y(geom) AS lat FROM `{tid}`").to_dataframe()


def edge_distance(changed: pd.DataFrame) -> pd.Series:
    """Metres from each point to the edge of its legacy block group (else its new one)."""
    out = pd.Series(float("nan"), index=changed.index)
    for city, rows in changed.groupby("city"):
        with contextlib.redirect_stdout(io.StringIO()):
            bg = load_state_block_groups(CITIES[city]).set_index("geoid").geometry
        edges = bg.reindex(rows["legacy"].fillna(rows["new"])).boundary.to_crs(5070)
        points = gpd.GeoSeries(gpd.points_from_xy(rows["lon"], rows["lat"]), crs=4326).to_crs(5070)
        out.loc[rows.index] = points.distance(edges.reset_index(drop=True)).values
    return out


def compare() -> int:
    steps = step_table()
    differs = steps.xs("python", axis=1, level=1) != steps.xs("sql", axis=1, level=1)
    print(f"Rows after each step:\n{steps.to_string()}\n")
    print(f"Steps that differ:\n{differs.sum().to_string()}\n")

    new = sql_incidents()
    legacy_rows = pd.read_parquet(LEGACY_DIR / "incidents.parquet")
    rows = diff_frames(legacy_rows, new, INCIDENT_KEY, columns=["geoid", "crime_category"])
    print(f"Incidents: {rows.summary()}\n")
    flips = rows.mismatches.get("geoid", pd.DataFrame(columns=INCIDENT_KEY + ["legacy", "new"]))
    flips = flips.merge(new[INCIDENT_KEY + ["lon", "lat"]], on=INCIDENT_KEY, how="left")
    flips["edge_dist_m"] = edge_distance(flips)
    flips.to_csv(LEGACY_DIR / "bg_flips.csv", index=False)
    per_city = legacy_rows.groupby("city").size().to_frame("incidents")
    by_city = flips.groupby("city")
    per_city["flips"] = by_city.size()
    per_city["flip_pct"] = 100 * per_city["flips"] / per_city["incidents"]
    per_city["edge_m_median"] = by_city["edge_dist_m"].median()
    per_city["edge_m_max"] = by_city["edge_dist_m"].max()
    print(f"Block-group flips per city:\n{per_city.fillna({'flips': 0, 'flip_pct': 0}).to_string()}\n")

    report = diff(COUNTS, key=KEY)
    print(f"Counts: {report.summary()}")
    for name, keys in (("legacy", report.only_in_legacy), ("new", report.only_in_new)):
        if len(keys):
            print(f"\nOnly in {name}:\n{keys.to_string(index=False)}")
    if report.mismatches:
        pd.concat(report.mismatches, names=["column"]).reset_index("column").to_csv(
            LEGACY_DIR / "count_diffs.csv", index=False)
    return 0 if report.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["legacy", "diff"])
    sys.exit({"legacy": legacy, "diff": compare}[parser.parse_args().command]())
