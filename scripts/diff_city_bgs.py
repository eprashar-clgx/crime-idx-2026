"""Data diff for feature family ``city`` (#54): ``stg_city_bgs`` vs ``label_bgs_within_city``.

Writes today's Python labels for every city to ``crime_features.legacy_city``, compares them
with ``stg_city_bgs`` on (city, geoid), and lists every flip with the distance from the
block-group centroid to the city edge (EPSG:5070, metres).

Needs the local files under data/raw/boundaries/ and a built ``stg_city_bgs``.

    poetry run python -m features city          # with PYTHONPATH=src
    poetry run python scripts/diff_city_bgs.py
"""
import contextlib
import io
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
from crime_blockgroup_mapping.constants import CITIES             # noqa: E402
from features.data_diff import diff, write_legacy                 # noqa: E402
from features.tables import stg_table                             # noqa: E402

KEY = ["city", "geoid"]


def python_labels() -> tuple[pd.DataFrame, pd.DataFrame]:
    """The legacy labels, and each block group's centroid-to-city-edge distance."""
    labels, edges = [], []
    for city, cfg in CITIES.items():
        with contextlib.redirect_stdout(io.StringIO()):
            boundary = load_city_boundary(cfg)
            bg = label_bgs_within_city(load_state_block_groups(cfg), boundary)
        labels.append(bg[["geoid", "within_city"]].assign(city=city))
        edge = gpd.GeoSeries([boundary.union_all().boundary], crs=boundary.crs).to_crs(5070).iloc[0]
        dist = bg.geometry.centroid.to_crs(5070).distance(edge)
        edges.append(pd.DataFrame({"city": city, "geoid": bg["geoid"], "edge_dist_m": dist}))
        print(f"{city}: {len(bg):,} BGs, {int(bg['within_city'].sum()):,} in city")
    return (pd.concat(labels, ignore_index=True)[KEY + ["within_city"]],
            pd.concat(edges, ignore_index=True))


def main() -> int:
    legacy, edges = python_labels()
    write_legacy("city", legacy)
    report = diff("city", key=KEY, new=stg_table("city", "bgs"))
    print(report.summary())
    for name, keys in (("legacy", report.only_in_legacy), ("new", report.only_in_new)):
        if len(keys):
            print(f"\nOnly in {name}:\n{keys.to_string(index=False)}")
    if report.mismatches:
        flips = report.mismatches["within_city"].merge(edges, on=KEY, how="left")
        print(f"\nFlips:\n{flips.to_string(index=False)}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
