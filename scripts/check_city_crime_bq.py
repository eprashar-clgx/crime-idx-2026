"""One-off check for issue #26: city crime from BigQuery matches today's file-based build.

For each city:
1. ``load_crime_data`` on the raw BigQuery table gives the same rows and points, in the
   same order, as ``load_crime_data`` on the file;
2. the table's stored WGS84 ``geom`` matches those points (largest |Δ| in degrees); points
   outside lon/lat bounds are NULL in BigQuery and counted separately;
3. ``build_bg_crime`` with the Python backend equals the cached data/interim/bg_crime/{city}.parquet.

Needs the raw files under data/raw/city_crime/ and the loaded tables. Writes its caches to a
temporary folder, so the shared data/interim/ is untouched.

    poetry run python scripts/check_city_crime_bq.py            # all cities
    poetry run python scripts/check_city_crime_bq.py oakland dc # a subset
"""
import contextlib
import io
import sys
import tempfile
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.filterwarnings("ignore")

import numpy as np                                                # noqa: E402
import pandas as pd                                               # noqa: E402

import regression_modelling.data_wrangling.dataset as ds          # noqa: E402
from crime_blockgroup_mapping.constants import CITIES             # noqa: E402
from crime_blockgroup_mapping.crime import load_crime_data        # noqa: E402
from ingestion.bigquery import client, table_id                   # noqa: E402
from ingestion.city_crime.constants import DATASET as CRIME_DATASET  # noqa: E402
from ingestion.city_crime.constants import RAW_TABLES               # noqa: E402

CACHE = ds.INTERIM_DIR / "bg_crime"


def check(city: str) -> dict:
    cfg = CITIES[city]
    with contextlib.redirect_stdout(io.StringIO()):
        raw = ds.pull_raw_incidents(city)
        today = load_crime_data(cfg)
        via_bq = load_crime_data(cfg, raw=raw)  # keeps source_row
    same_rows = len(today) == len(via_bq)
    same_points = same_rows and bool(
        today.geometry.reset_index(drop=True)
        .geom_equals_exact(via_bq.geometry.reset_index(drop=True), tolerance=0).all())

    stored = client().query(
        f"SELECT source_row, ST_X(geom) AS x, ST_Y(geom) AS y FROM "
        f"`{table_id(CRIME_DATASET, RAW_TABLES[city])}` "
        "WHERE geom IS NOT NULL").to_dataframe()
    pts = pd.DataFrame({"source_row": via_bq["source_row"].to_numpy(),
                        "px": via_bq.geometry.x.to_numpy(), "py": via_bq.geometry.y.to_numpy()})
    pts = pts.merge(stored, on="source_row", how="left")
    max_delta = float(np.nanmax(np.abs(np.r_[pts.px - pts.x, pts.py - pts.y])))
    # BigQuery rejects points outside lon/lat bounds, so the loader writes those as NULL.
    out_of_range = ~((pts.px.abs() <= 180) & (pts.py.abs() <= 90))

    with contextlib.redirect_stdout(io.StringIO()):
        built = ds.build_bg_crime(city, refresh=True, backend="python")
    cached = pd.read_parquet(CACHE / f"{city}.parquet")
    try:
        pd.testing.assert_frame_equal(
            cached.sort_values("geoid").reset_index(drop=True),
            built.sort_values("geoid").reset_index(drop=True)[cached.columns],
            check_dtype=False, check_exact=False, rtol=1e-12)
        bg = "identical"
    except AssertionError as e:
        bg = "DIFF: " + " | ".join(str(e).split("\n")[:4])
    return {"city": city, "raw_rows": len(raw), "clean_rows": len(via_bq),
            "same_rows_and_points": same_points,
            "missing_geom": int((pts.x.isna() & ~out_of_range).sum()),
            "out_of_range": int(out_of_range.sum()),
            "max_geom_delta_deg": max_delta, "bg_crime": bg}


if __name__ == "__main__":
    ds.INTERIM_DIR = Path(tempfile.mkdtemp(prefix="check_city_crime_"))
    rows = []
    for city in sys.argv[1:] or CITIES:
        rows.append(check(city))
        print(rows[-1], flush=True)
    out = pd.DataFrame(rows).set_index("city")
    with pd.option_context("display.width", 200, "display.max_colwidth", 60):
        print(out.to_string())
    ok = out.same_rows_and_points.all() and (out.missing_geom == 0).all() \
        and (out.bg_crime == "identical").all()
    print("ALL MATCH" if ok else "MISMATCHES ABOVE")
    sys.exit(0 if ok else 1)
