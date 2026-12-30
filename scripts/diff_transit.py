"""Data diff for feature family ``transit`` (#47): ``bg_transit`` vs the frozen Python output.

1. Block groups: compares ``legacy_transit`` with ``bg_transit`` on (city, geoid), within
   ``TOLERANCES``, and prints the share of each city's block groups that differ.
2. Stops: compares ``stg_transit_stops`` with ``data/interim/transit/stops/{city}.parquet``
   on (city, agency, stop_id).

``--write-legacy`` first loads the cached Python output, ``data/interim/sources/transit.parquet``,
into ``legacy_transit``. Use it only while that file still holds the Python output;
``scripts/check_transit_bq.py`` rebuilds the Python output and confirms it.

    PYTHONPATH=src poetry run python -m features transit
    poetry run python scripts/diff_transit.py [--write-legacy]
"""
import argparse
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore")

import pandas as pd                                                            # noqa: E402

from features.data_diff import DiffReport, Tolerance, diff, diff_frames, write_legacy  # noqa: E402
from features.tables import read_table, stg_table                              # noqa: E402
from regression_modelling.config import source_parquet, transit_stops_parquet  # noqa: E402
from regression_modelling.constants import TRANSIT_FEEDS                       # noqa: E402

KEY = ["city", "geoid"]
STOP_KEY = ["city", "agency", "stop_id"]
SHARE = Tolerance(abs=1e-9)
# Counts are exact. Density and distance allow for BigQuery measuring area and centroids on
# a sphere, where the Python used the EPSG:5070 projection.
TOLERANCES = {
    "transit_overnight_stop_share": SHARE,
    "transit_risky_stop_share": SHARE,
    "transit_route_mode_diversity": SHARE,
    "transit_stop_density": Tolerance(rel=0.005),
    "transit_nearest_stop_m": Tolerance(abs=2.0, rel=0.005),
}
STOP_TOLERANCES = {"stop_lat": Tolerance(abs=1e-9), "stop_lon": Tolerance(abs=1e-9)}
REVIEW_SHARE = 0.005   # of a city's block groups; above this, review before accepting


def _route_types(values: pd.Series) -> pd.Series:
    return values.map(lambda ts: ",".join(str(t) for t in sorted(int(t) for t in ts)))


def legacy_stops() -> pd.DataFrame:
    df = pd.concat([pd.read_parquet(transit_stops_parquet(c)).assign(city=c)
                    for c in TRANSIT_FEEDS], ignore_index=True)
    return df.assign(route_types=_route_types(df["route_types"]))[
        STOP_KEY + ["stop_lat", "stop_lon", "n_trips_day", "n_routes", "first_dep_s",
                    "last_dep_s", "overnight_flag", "route_types"]]


def new_stops() -> pd.DataFrame:
    agency = {(c, f.feed_id): f.agency for c, feeds in TRANSIT_FEEDS.items() for f in feeds}
    df = read_table(stg_table("transit", "stops"))
    df["agency"] = [agency[k] for k in zip(df["city"], df["feed_id"])]
    df["overnight_flag"] = df["is_overnight"].astype(int)
    return df.assign(route_types=_route_types(df["route_types"]))


def print_report(title: str, report: DiffReport) -> None:
    print(f"\n== {title}\n{report.summary()}")
    for name, keys in (("legacy", report.only_in_legacy), ("new", report.only_in_new)):
        if len(keys):
            print(f"\nOnly in {name}:\n{keys.to_string(index=False)}")
    for col, rows in report.mismatches.items():
        print(f"\n{col}:\n{rows.to_string(index=False)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write-legacy", action="store_true",
                        help="load the cached Python output into legacy_transit first")
    if parser.parse_args().write_legacy:
        write_legacy("transit", pd.read_parquet(source_parquet("transit")))

    bg = diff("transit", KEY, TOLERANCES)
    print_report("Block groups", bg)
    print_report("Stops", diff_frames(legacy_stops(), new_stops(), STOP_KEY, STOP_TOLERANCES))

    n_bgs = read_table("bg_transit").groupby("city").size()
    changed = pd.concat([m[KEY] for m in bg.mismatches.values()] or [pd.DataFrame(columns=KEY)])
    share = (changed.drop_duplicates().groupby("city").size()
             .reindex(n_bgs.index, fill_value=0) / n_bgs)
    print("\n== Share of each city's block groups that differ\n"
          + share.map("{:.2%}".format).to_string())
    over = list(share.index[share > REVIEW_SHARE])
    print(f"\nCities above the {REVIEW_SHARE:.1%} review threshold: {over or 'none'}")
    return 0 if bg.only_in_legacy.empty and bg.only_in_new.empty and not over else 1


if __name__ == "__main__":
    sys.exit(main())
