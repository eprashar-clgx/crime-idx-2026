"""Check that transit features built from BigQuery match today's cached files (#27).

Rebuilds every city's per-stop table from ``transit.gtfs_*`` (no cache read or written)
and compares it with ``data/interim/transit/stops/{city}.parquet``. With all cities, it
then rebuilds the block-group table from those stops and compares it with
``data/interim/sources/transit.parquet``. Facility points and block-group boundaries
come from their existing caches, so only the GTFS path differs.

    poetry run python scripts/check_transit_bq.py               # all cities
    poetry run python scripts/check_transit_bq.py chicago dc    # a subset (stops only)
"""
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore")

import pandas as pd                                                       # noqa: E402

from regression_modelling.config import source_parquet, transit_stops_parquet  # noqa: E402
from regression_modelling.constants import TRANSIT_FEEDS                  # noqa: E402
from regression_modelling.data_wrangling.transit import build             # noqa: E402
from regression_modelling.data_wrangling.transit.feeds import build_city_stops  # noqa: E402


def _sorted_lists(s: pd.Series) -> pd.Series:
    return s.map(lambda x: sorted(int(v) for v in x))


def _compare(name: str, new: pd.DataFrame, old: pd.DataFrame, **kw) -> bool:
    try:
        pd.testing.assert_frame_equal(new.reset_index(drop=True),
                                      old.reset_index(drop=True), **kw)
    except AssertionError as exc:
        print(f"DIFF       {name}: new {new.shape} vs cached {old.shape}\n  {exc}")
        return False
    print(f"IDENTICAL  {name} {new.shape}")
    return True


def main(cities: list[str]) -> int:
    stops, ok = {}, True
    for city in cities:
        stops[city] = build_city_stops(city)
        new = stops[city].assign(route_types=_sorted_lists(stops[city]["route_types"]))
        old = pd.read_parquet(transit_stops_parquet(city))
        old = old.assign(route_types=_sorted_lists(old["route_types"]))
        ok &= _compare(f"stops/{city}", new, old)

    if set(cities) == set(TRANSIT_FEEDS):
        build.load_city_stops = lambda city, refresh=False: stops[city]
        facilities = build.load_risky_facilities()
        bg = pd.concat([build.build_transit(c, facilities=facilities) for c in TRANSIT_FEEDS],
                       ignore_index=True)
        ok &= _compare("sources/transit", bg, pd.read_parquet(source_parquet("transit")),
                       check_exact=False, rtol=1e-9)

    print("ALL IDENTICAL" if ok else "DIFFERENCES FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or list(TRANSIT_FEEDS)))
