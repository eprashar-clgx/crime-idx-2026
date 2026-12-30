"""Data diff for feature family ``roadway`` (#48): ``bg_roadway`` vs the frozen Python build.

Writes ``build_all_roadway()`` to ``crime_features.legacy_roadway``, compares it with
``bg_roadway`` on (city, geoid), and explains every value outside tolerance. The two sides use
the same rules but different geometry (ADR 0024):

- the Python draws block-group edges as straight lines in EPSG:5070 and measures lengths there;
- BigQuery draws them as great circles and measures on the sphere;
- a point exactly on a block-group line can miss it by about 1e-10 m in the Python, after
  reprojection.

For each mismatch the script repeats the Python calculation with BigQuery's geometry. If that
gives the SQL value, geometry is the whole difference; anything else is "UNEXPLAINED" and
fails the run.

The Python build is cached under ``--build-dir``, away from the shared ``data/interim``.

    PYTHONPATH=src poetry run python -m features roadway
    poetry run python scripts/diff_roadway.py [--build-dir DIR]
"""
import argparse
import contextlib
import io
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
warnings.filterwarnings("ignore")

import geopandas as gpd                                           # noqa: E402
import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402
import shapely                                                    # noqa: E402
from pyproj import Geod                                           # noqa: E402

import regression_modelling.config as config                      # noqa: E402
from crime_blockgroup_mapping.boundaries import load_state_block_groups   # noqa: E402
from crime_blockgroup_mapping.constants import CITIES             # noqa: E402
from features.data_diff import Tolerance, diff, write_legacy      # noqa: E402

KEY = ["city", "geoid"]
SPHERE = Geod(a=6371010.0, b=6371010.0)       # BigQuery GEOGRAPHY's sphere
STEP_M = 5.0                                  # great-circle edges are sampled this often
ON_LINE_M = 1e-6                              # closer to a block-group line than this = on it
NOISE_KM = 2e-5                               # clipped road length lost to edge sampling

DISTANCE = Tolerance(abs=2.0, rel=0.01)
RATIO = Tolerance(abs=1e-9)
TOLERANCES = {
    "roadway_nearest_ramp_m": DISTANCE,
    "roadway_nearest_interstate_m": DISTANCE,
    "roadway_ramp_count": Tolerance(),
    "roadway_arterial_density": Tolerance(rel=0.01),
    "roadway_intersection_density": Tolerance(rel=0.01),
    "roadway_x_ratio": RATIO,
    "roadway_deadend_share": RATIO,
}


def great_circle(geom):
    """The geometry (lon/lat) with points added along each edge's great circle."""
    def line(xy):
        out = []
        for (x0, y0), (x1, y1) in zip(xy[:-1], xy[1:]):
            out.append((x0, y0))
            n = int(SPHERE.inv(x0, y0, x1, y1)[2] // STEP_M)
            if n:
                out += SPHERE.npts(x0, y0, x1, y1, n)
        return [*out, tuple(xy[-1])]

    if hasattr(geom, "geoms"):
        return type(geom)([great_circle(g) for g in geom.geoms])
    if geom.geom_type == "Polygon":
        return shapely.Polygon(line(geom.exterior.coords),
                               [line(r.coords) for r in geom.interiors])
    return shapely.LineString(line(shapely.force_2d(geom).coords))


def to_great_circle(geoms: gpd.GeoSeries) -> gpd.GeoSeries:
    """EPSG:5070 or lon/lat geometries -> EPSG:5070, with edges that follow great circles."""
    ll = geoms.to_crs(4326)
    return gpd.GeoSeries([great_circle(g) for g in ll], index=ll.index, crs=4326).to_crs(5070)


def sphere_km(lines: gpd.GeoSeries) -> float:
    lines = lines[lines.length > 0].to_crs(4326)
    return sum(SPHERE.geometry_length(g) for g in lines) / 1000


def bigquery_values(city: str, geoids: list[str], all_geoids: list[str]) -> pd.DataFrame:
    """The Python roadway columns that depend on block-group edges, with BigQuery's geometry."""
    from regression_modelling.data_wrangling.roadway import build, hpms, tiger

    cfg = CITIES[city]
    with contextlib.redirect_stdout(io.StringIO()):
        bg = load_state_block_groups(cfg)
        in_city = bg[bg["geoid"].isin(all_geoids)].to_crs(5070)
        counties = sorted({(cfg.state_fips, f[len(cfg.state_fips):]) for f in in_city["county_fips"]})
        roads = tiger.load_roads_for_counties(counties)
        junctions = tiger.load_junctions_for_counties(counties)
        nodes = tiger.street_nodes(build._node_counties(bg, in_city, cfg.state_fips))
        sections = hpms.load_hpms_for_counties(counties)
    ramps = roads[roads["mtfcc"] == tiger.MTFCC_RAMP].geometry
    arterials = sections[sections["f_system"].isin(hpms.F_SYSTEM_ARTERIAL)
                         & sections["facility_type"].isin(hpms.FACILITY_MAINLINE)].geometry
    lonlat = bg.set_index("geoid").geometry.to_crs(4326)
    edges = to_great_circle(lonlat[geoids])

    rows = []
    for geoid, poly in edges.items():
        km2 = abs(SPHERE.geometry_area_perimeter(lonlat[geoid])[0]) / 1e6
        near = poly.buffer(50)
        art = to_great_circle(arterials[arterials.intersects(near)])
        ramp = to_great_circle(ramps[ramps.intersects(near)])
        inside = nodes[nodes.within(poly) & (nodes.distance(poly.boundary) > ON_LINE_M)]
        n_t = int((inside["deg_street"] == 3).sum())
        n_x = int((inside["deg_street"] >= 4).sum())
        n_dead = int(((inside["deg_street"] == 1) & (inside["deg_all"] == 1)).sum())
        rows.append({
            "city": city, "geoid": geoid, "km2": km2,
            "roadway_ramp_count": int((ramp.distance(poly) <= ON_LINE_M).sum()),
            "roadway_arterial_density": sphere_km(art.intersection(poly)) / km2,
            "roadway_intersection_density":
                int((junctions.distance(poly) <= ON_LINE_M).sum()) / km2,
            "roadway_x_ratio": n_x / (n_t + n_x) if n_t + n_x else np.nan,
            "roadway_deadend_share": n_dead / (n_dead + n_t + n_x) if n_dead + n_t + n_x else np.nan,
        })
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--build-dir", type=Path, default=ROOT / "data/temp/roadway_legacy_build",
                        help="where the frozen Python build caches its files")
    config.INTERIM_DIR = parser.parse_args().build_dir.resolve()

    path = config.source_parquet("roadway")
    if path.exists():
        legacy = pd.read_parquet(path)
    else:
        from regression_modelling.data_wrangling.roadway import build_all_roadway
        legacy = build_all_roadway()
    write_legacy("roadway", legacy)

    report = diff("roadway", key=KEY, tolerances=TOLERANCES)
    print(report.summary())
    if report.missing_columns or len(report.only_in_legacy) or len(report.only_in_new):
        return 1
    if not report.mismatches:
        return 0

    bad = pd.concat([df.assign(column=col) for col, df in report.mismatches.items()],
                    ignore_index=True)
    redone = pd.concat(
        [bigquery_values(city, sorted(set(g["geoid"])), list(legacy.loc[legacy["city"] == city, "geoid"]))
         for city, g in bad.groupby("city")], ignore_index=True)
    redone = redone.melt([*KEY, "km2"], var_name="column", value_name="legacy_bq_geometry")
    bad = bad.merge(redone, on=[*KEY, "column"], how="left")
    explained = np.isclose(bad["legacy_bq_geometry"], bad["new"], rtol=1e-3, atol=1e-6, equal_nan=True)
    road_km = (bad["legacy_bq_geometry"] - bad["new"]).abs() * bad.pop("km2")
    explained |= (bad["column"] == "roadway_arterial_density") & (road_km <= NOISE_KM)
    bad["cause"] = np.where(explained, "geometry", "UNEXPLAINED")
    print(f"\n{len(bad)} values in {bad['geoid'].nunique()} block groups are outside tolerance:")
    print(bad.groupby(["column", "cause"]).size().to_string())
    print(bad.sort_values(["cause", "column", *KEY]).to_string(index=False))
    return 0 if explained.all() else 1


if __name__ == "__main__":
    sys.exit(main())
