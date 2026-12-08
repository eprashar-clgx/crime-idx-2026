"""One-off check for issue #45: block-group and place polygons in BigQuery match today's files.

1. **Files:** each state's BG zip (``CityConfig.bg_zip``, what today's Python reads) has the
   same block groups and identical geometries as the national file that was loaded.
2. **Round trip:** the polygons read back from ``cb_bg_2025`` have the same vertices as the
   national file (largest |Δ| in degrees; BigQuery returns some up to ~1e-14° off).
3. **Gate, per city:** ``label_bgs_within_city`` on the BigQuery BGs and place gives the same BG
   set and the same ``within_city`` labels as on the local files.
4. **Report only, per city:** the SQL-native rule ``ST_WITHIN(ST_CENTROID(bg), place)``
   (spherical) against the Python label (planar); each flip is listed.
5. **Area:** ``ST_AREA`` against the geodesic area of the file polygon on a sphere, for every
   BG in the country. Fails above 0.5% relative difference. BigQuery measures on a sphere, so
   an ellipsoidal reference (e.g. EPSG:5070) differs by latitude, from +0.4% (Hawaii, Puerto
   Rico) to -0.6% (Alaska), whatever the polygons.

Needs the local files under data/raw/boundaries/ and the loaded tables.

    poetry run python scripts/check_boundaries_bq.py
"""
import contextlib
import io
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore")

import geopandas as gpd                                           # noqa: E402
import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402
import shapely                                                    # noqa: E402

from pyproj import Geod                                           # noqa: E402

from crime_blockgroup_mapping.boundaries import (                 # noqa: E402
    label_bgs_within_city, load_city_boundary, load_state_block_groups,
)
from crime_blockgroup_mapping.config import BOUNDARIES_DIR        # noqa: E402
from crime_blockgroup_mapping.constants import CITIES             # noqa: E402
from ingestion.bigquery import client, table_id                   # noqa: E402
from ingestion.boundaries.constants import (                      # noqa: E402
    BG_FILE, BG_TABLE, BG_YEAR, DATASET, PLACE_TABLE, PLACE_YEAR,
)

AREA_TOL = 0.005
SPHERE = Geod(a=6371008.8, b=6371008.8)  # mean Earth radius
BG_TID = table_id(DATASET, BG_TABLE.format(year=BG_YEAR))
PLACE_TID = table_id(DATASET, PLACE_TABLE.format(year=PLACE_YEAR))


def _quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


def _bq_frame(sql: str) -> gpd.GeoDataFrame:
    df = client().query(sql).to_dataframe()
    geom = shapely.from_wkb(df.pop("wkb").to_numpy())
    return gpd.GeoDataFrame(df, geometry=geom, crs="EPSG:4326")


def _max_vertex_delta(a: gpd.GeoSeries, b: gpd.GeoSeries) -> float:
    """Largest coordinate difference after normalising ring order and orientation."""
    ca = shapely.get_coordinates(shapely.normalize(a.to_numpy()))
    cb = shapely.get_coordinates(shapely.normalize(b.to_numpy()))
    if ca.shape != cb.shape:
        return float("inf")
    return float(np.abs(ca - cb).max())


def check_states(national: gpd.GeoDataFrame) -> pd.DataFrame:
    rows = []
    states = sorted({cfg.state_fips for cfg in CITIES.values()})
    for st in states:
        local = gpd.read_file(BOUNDARIES_DIR / f"cb_{BG_YEAR}_{st}_bg_500k.zip")
        nat = national[national["STATEFP"] == st]
        m = local.merge(nat[["GEOID", "geometry"]], on="GEOID", how="outer",
                        suffixes=("", "_nat"), indicator=True)
        both = m[m["_merge"] == "both"]
        geom_equal = gpd.GeoSeries(both.geometry).geom_equals_exact(
            gpd.GeoSeries(both["geometry_nat"]), tolerance=0)

        bq = _bq_frame(f"SELECT geoid, ST_ASBINARY(geometry) AS wkb FROM `{BG_TID}` "
                       f"WHERE statefp = '{st}' ORDER BY geoid")
        nat_sorted = nat.sort_values("GEOID")
        same_ids = bq["geoid"].tolist() == nat_sorted["GEOID"].tolist()
        rows.append({
            "state": st, "bgs": len(local),
            "only_state_zip": int((m["_merge"] == "left_only").sum()),
            "only_national": int((m["_merge"] == "right_only").sum()),
            "geom_differs": int((~geom_equal).sum()),
            "bq_same_ids": same_ids,
            "bq_max_vertex_delta": (_max_vertex_delta(bq.geometry, nat_sorted.geometry)
                                    if same_ids else float("nan")),
        })
    return pd.DataFrame(rows)


def check_city(city: str) -> tuple[dict, pd.DataFrame]:
    cfg = CITIES[city]
    py = _quiet(label_bgs_within_city, _quiet(load_state_block_groups, cfg),
                _quiet(load_city_boundary, cfg))

    bq_bg = _bq_frame(f"SELECT geoid, ST_ASBINARY(geometry) AS wkb FROM `{BG_TID}` "
                      f"WHERE statefp = '{cfg.state_fips}'")
    bq_place = _bq_frame(f"SELECT ST_ASBINARY(geometry) AS wkb FROM `{PLACE_TID}` "
                         f"WHERE statefp = '{cfg.state_fips}' AND placefp = '{cfg.place_fips}'")
    bq = _quiet(label_bgs_within_city, bq_bg, bq_place)

    sql = client().query(f"""
        SELECT b.geoid, ST_WITHIN(ST_CENTROID(b.geometry), p.geometry) AS within_sql
        FROM `{BG_TID}` b
        CROSS JOIN (SELECT geometry FROM `{PLACE_TID}`
                    WHERE statefp = '{cfg.state_fips}' AND placefp = '{cfg.place_fips}') p
        WHERE b.statefp = '{cfg.state_fips}'""").to_dataframe()

    m = (py[["geoid", "within_city"]]
         .merge(bq[["geoid", "within_city"]].rename(columns={"within_city": "within_bq"}),
                on="geoid", how="outer", indicator=True)
         .merge(sql, on="geoid", how="left"))
    both = m[m["_merge"] == "both"]
    flips = both[both["within_city"] != both["within_sql"]][["geoid", "within_city", "within_sql"]]
    return {
        "city": city, "bgs": len(py), "in_city": int(py["within_city"].sum()),
        "bg_set_diff": int((m["_merge"] != "both").sum()),
        "label_diff": int((both["within_city"] != both["within_bq"]).sum()),
        "sql_flips": len(flips),
    }, flips.assign(city=city)


def check_area(national: gpd.GeoDataFrame) -> pd.Series:
    bq = client().query(f"SELECT geoid, ST_AREA(geometry) AS area_bq FROM `{BG_TID}`").to_dataframe()
    geos = pd.DataFrame({"geoid": national["GEOID"], "area_geos": [
        abs(SPHERE.geometry_area_perimeter(g)[0]) for g in national.geometry]})
    m = geos.merge(bq, on="geoid", how="outer")
    if m[["area_geos", "area_bq"]].isna().any().any():
        raise AssertionError("BG ids differ between the national file and BigQuery")
    return ((m["area_bq"] - m["area_geos"]).abs() / m["area_geos"]).rename("rel_diff")


def main() -> int:
    national = gpd.read_file(f"zip://{BOUNDARIES_DIR / BG_FILE.format(year=BG_YEAR)}")
    ok = True

    states = check_states(national)
    print("States: state zip vs national file, and BigQuery read-back\n")
    print(states.to_string(index=False), "\n")
    ok &= bool((states[["only_state_zip", "only_national", "geom_differs"]] == 0).all().all()
               and states["bq_same_ids"].all())

    results, flips = zip(*(check_city(c) for c in CITIES))
    cities = pd.DataFrame(results)
    print("Cities: Python labels on local files vs BigQuery polygons (gate), and the SQL rule\n")
    print(cities.to_string(index=False), "\n")
    ok &= bool((cities[["bg_set_diff", "label_diff"]] == 0).all().all())
    flips = pd.concat(flips, ignore_index=True)
    if len(flips):
        print("SQL-rule flips (report only):\n")
        print(flips.to_string(index=False), "\n")

    rel = check_area(national)
    q = rel.quantile([0.5, 0.95, 0.99, 1.0])
    print(f"Area |ST_AREA - spherical geodesic area| / area over {len(rel):,} BGs: "
          f"p50 {q[0.5]:.2e}  p95 {q[0.95]:.2e}  p99 {q[0.99]:.2e}  max {q[1.0]:.2e}  "
          f"(> {AREA_TOL:.1%}: {(rel > AREA_TOL).sum()})")
    ok &= bool((rel <= AREA_TOL).all())

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
