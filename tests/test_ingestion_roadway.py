import zipfile

import geopandas as gpd
import pytest
from shapely import wkt
from shapely.geometry import LineString

from ingestion.bigquery import to_bq_frame
from ingestion.roadway.load import parse_hpms_name, parse_tiger_name, read_tiger


def test_parse_file_names():
    assert parse_tiger_name("gs://b/raw/roadway/tiger/tl_2024_06001_edges.zip") == (2024, "06", "001", "edges")
    assert parse_hpms_name("gs://b/raw/roadway/hpms/CA_075_2024.parquet") == ("CA", "075", 2024)
    with pytest.raises(ValueError):
        parse_tiger_name("tl_2024_06001_faces.zip")


def test_tiger_zip_keeps_ids_and_nad83_coordinates_through_wkt(tmp_path):
    line = LineString([(-122.271234567891, 37.804567891234), (-122.270987654321, 37.805123456789)])
    src = gpd.GeoDataFrame({"TLID": [618123456], "MTFCC": ["S1400"], "TNIDF": [123456789012],
                            "TNIDT": [123456789013]}, geometry=[line], crs="EPSG:4269")
    src.to_file(tmp_path / "tl_2024_06001_edges.shp")
    zip_path = tmp_path / "tl_2024_06001_edges.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in tmp_path.glob("tl_2024_06001_edges.*"):
            if f.suffix != ".zip":
                zf.write(f, f.name)

    gdf = read_tiger(zip_path.read_bytes(), "06", "001")

    assert list(gdf.columns) == ["state_fips", "county_fips", "tlid", "mtfcc", "tnidf", "tnidt",
                                 "geometry"]
    assert gdf.loc[0, ["tlid", "tnidf", "tnidt"]].tolist() == [618123456, 123456789012, 123456789013]
    # Re-tagged, not transformed: the GEOGRAPHY WKT carries the Census NAD83 values exactly.
    assert gdf.crs.to_epsg() == 4326
    frame, _ = to_bq_frame(gdf)
    assert list(wkt.loads(frame.loc[0, "geometry"]).coords) == list(line.coords)


def test_pull_county_restores_source_decimals(monkeypatch):
    import pandas as pd
    from shapely.geometry import Point

    from regression_modelling.data_wrangling.roadway import bq

    # GEOGRAPHY hands back TIGER's 6-decimal lon/lat a few ulps off.
    jittered = Point(-77.03654700000001, 38.89511199999999)
    monkeypatch.setattr(bq, "run_bq_pull", lambda *a, **k: pd.DataFrame(
        {"tlid": pd.array([1], dtype="Int64"), "geometry_wkb": [jittered.wkb]}))

    gdf = bq.pull_county("roadway_tiger_edges", "tiger_edges_2024_analysis", "11", "001",
                         crs="EPSG:4269", int_cols=("tlid",), decimals=6)

    assert (gdf.geometry.x[0], gdf.geometry.y[0]) == (-77.036547, 38.895112)
    assert gdf["tlid"].dtype == "int64" and gdf.crs.to_epsg() == 4269
