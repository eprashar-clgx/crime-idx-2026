"""One-off check (#28): roadway features built from BigQuery match today's cached files.

Rebuilds every roadway cache and `roadway.parquet` from the BigQuery `roadway` tables into a
separate INTERIM_DIR (the real data/interim/ is shared by every worktree, so it is never
written), then compares them with the file-built ones:

    roadway.parquet   same rows and columns; counts and NaN pattern exact; floats rtol 1e-6,
                      arterial_density also atol 1e-4 km/km^2 (HPMS lines along BG boundaries
                      are not exactly restorable; ~3 mm of arterial in a handful of BGs)
    TIGER caches      same rows per county; node ids, degrees, tlids and coordinates exact
    HPMS              same sections per county (vs data/raw/roadway/hpms/); attributes exact;
                      geometry within 0.5 m (BigQuery normalises a few lines on load)

Run: PYTHONPATH=src poetry run python scripts/check_roadway_bq.py [--out DIR] [--baseline PATH]
  --out       keep the BigQuery build in DIR (reused if DIR/sources/roadway.parquet exists)
  --baseline  file-built roadway.parquet to compare with (default: the cached one)
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

import regression_modelling.config as rm_config
from crime_blockgroup_mapping.config import INTERIM_DIR, RAW_DIR

RTOL = 1e-6
ATOL = {"roadway_arterial_density": 1e-4}
_FAIL: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        _FAIL.append(msg)


def max_coord_diff(a: gpd.GeoSeries, b: gpd.GeoSeries) -> float:
    ca, cb = shapely.get_coordinates(a.values), shapely.get_coordinates(b.values)
    if ca.shape != cb.shape:
        return np.inf
    return float(np.abs(ca - cb).max()) if len(ca) else 0.0


def compare_features(new_dir: Path, baseline: Path) -> None:
    print(f"roadway.parquet (baseline {baseline})")
    key = ["city", "geoid"]
    old = pd.read_parquet(baseline).sort_values(key, ignore_index=True)
    new = pd.read_parquet(new_dir / "sources" / "roadway.parquet").sort_values(key, ignore_index=True)
    check(list(old.columns) == list(new.columns), f"columns {list(new.columns)}")
    check(old.dtypes.equals(new.dtypes), "dtypes")
    check(old.shape == new.shape and old[key].equals(new[key]), f"rows {new.shape[0]:,} (city, geoid)")
    n_diff = int((old["roadway_ramp_count"] != new["roadway_ramp_count"]).sum())
    check(n_diff == 0, f"roadway_ramp_count exact ({n_diff} BGs differ)")
    for col in old.columns.drop([*key, "roadway_ramp_count"]):
        a, b = old[col].to_numpy(float), new[col].to_numpy(float)
        same_nan = np.array_equal(np.isnan(a), np.isnan(b))
        atol = ATOL.get(col, 0.0)
        close = np.allclose(a, b, rtol=RTOL, atol=atol, equal_nan=True)
        with np.errstate(invalid="ignore", divide="ignore"):
            rel = np.nanmax(np.abs(a - b) / np.abs(a)) if np.isfinite(a).any() else 0.0
        n_diff = int((~np.isclose(a, b, rtol=RTOL, atol=0, equal_nan=True)).sum())
        max_abs = float(np.nanmax(np.abs(a - b))) if len(a) else 0.0
        check(same_nan and close, f"{col}: NaN pattern {'same' if same_nan else 'DIFFERS'}, "
                                  f"max rel diff {rel:.1e}, max abs diff {max_abs:.1e} ({n_diff} BGs beyond rtol)")


def compare_tiger(new_dir: Path) -> None:
    print("TIGER caches")
    for sub, kind in (("tiger", "roads"), ("tiger_junctions", "junctions"),
                      ("tiger_edge_ends", "edge_ends")):
        old_files = sorted((INTERIM_DIR / "roadway" / sub).glob("*.parquet"))
        new_files = sorted((new_dir / "roadway" / sub).glob("*.parquet"))
        check([f.name for f in old_files] == [f.name for f in new_files],
              f"{kind}: {len(new_files)} county files")
        bad, worst = [], 0.0
        for fo, fn in zip(old_files, new_files):
            if kind == "edge_ends":
                o = pd.read_parquet(fo).sort_values(["tlid", "end"], ignore_index=True)
                n = pd.read_parquet(fn).sort_values(["tlid", "end"], ignore_index=True)
                same = o[["tlid", "end", "mtfcc", "node"]].equals(n[["tlid", "end", "mtfcc", "node"]])
                diff = float(np.abs(o[["x", "y"]].to_numpy() - n[["x", "y"]].to_numpy()).max()) if same else np.inf
            elif kind == "junctions":
                o = gpd.read_parquet(fo).sort_values("node", ignore_index=True)
                n = gpd.read_parquet(fn).sort_values("node", ignore_index=True)
                same = o[["node", "degree"]].equals(n[["node", "degree"]])
                diff = max_coord_diff(o.geometry, n.geometry) if same else np.inf
            else:
                o, n = gpd.read_parquet(fo), gpd.read_parquet(fn)
                order = lambda g: g.assign(_l=g.length).sort_values(  # noqa: E731
                    ["mtfcc", "fullname", "_l"], ignore_index=True)
                o, n = order(o), order(n)
                same = len(o) == len(n) and o[["mtfcc", "fullname"]].equals(n[["mtfcc", "fullname"]])
                diff = max_coord_diff(o.geometry, n.geometry) if same else np.inf
            worst = max(worst, diff)
            if not same:
                bad.append(fo.stem)
        check(not bad, f"{kind}: ids/attributes identical" + (f" (differ: {bad})" if bad else ""))
        check(worst == 0, f"{kind}: max coordinate diff {worst:.1e} m (EPSG:5070)")


def compare_hpms(new_dir: Path) -> None:
    print("HPMS")
    old_files = sorted((RAW_DIR / "roadway" / "hpms").glob("*.parquet"))
    new_files = sorted((new_dir / "roadway" / "hpms").glob("*.parquet"))
    check([f.name for f in old_files] == [f.name for f in new_files], f"{len(new_files)} county files")
    bad, worst, reshaped = [], 0.0, 0
    for fo, fn in zip(old_files, new_files):
        o = gpd.read_parquet(fo).sort_values("objectid", ignore_index=True)
        n = gpd.read_parquet(fn).sort_values("objectid", ignore_index=True)
        attrs = o.columns.drop("geometry")
        same = list(o.columns) == list(n.columns) and o[attrs].astype(object).equals(n[attrs].astype(object))
        if not same:
            bad.append(fo.stem)
            continue
        reshaped += int((shapely.get_num_coordinates(o.geometry.values)
                         != shapely.get_num_coordinates(n.geometry.values)).sum())
        go, gn = o.geometry.to_crs(5070).values, n.geometry.to_crs(5070).values
        if len(go):
            worst = max(worst, float(np.nanmax(shapely.hausdorff_distance(go, gn))))
    check(not bad, "sections and attributes identical" + (f" (differ: {bad})" if bad else ""))
    check(worst < 0.5, f"max Hausdorff distance {worst:.1e} m; {reshaped} section(s) with "
                       "a different vertex count")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--baseline", type=Path, default=INTERIM_DIR / "sources" / "roadway.parquet")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="roadway_bq_") as tmp:
        new_dir = (args.out or Path(tmp)).resolve()
        if new_dir == INTERIM_DIR.resolve():
            raise SystemExit("--out must not be the shared data/interim/")
        if not (new_dir / "sources" / "roadway.parquet").exists():
            rm_config.INTERIM_DIR = new_dir  # every roadway cache path resolves under new_dir
            from regression_modelling.data_wrangling.roadway import build_all_roadway
            build_all_roadway()
        compare_features(new_dir, args.baseline)
        compare_tiger(new_dir)
        compare_hpms(new_dir)
    print(f"\n{'PASS' if not _FAIL else f'FAIL ({len(_FAIL)})'}")
    return 1 if _FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
