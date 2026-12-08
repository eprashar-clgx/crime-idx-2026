import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point
from shapely import wkt

from ingestion.bigquery import to_bq_frame


def test_geodataframe_is_reprojected_to_wgs84_wkt_geography():
    # Seattle in WA State Plane North (ft); BigQuery GEOGRAPHY must be WGS84.
    gdf = gpd.GeoDataFrame({"id": [1, 2]}, geometry=[Point(1270000, 230000), None],
                           crs="EPSG:2926")
    frame, schema = to_bq_frame(gdf)

    assert [(f.name, f.field_type) for f in schema] == [("geometry", "GEOGRAPHY")]
    assert not isinstance(frame, gpd.GeoDataFrame)
    pt = wkt.loads(frame.loc[0, "geometry"])
    assert -123 < pt.x < -122 and 47 < pt.y < 48
    assert pd.isna(frame.loc[1, "geometry"])
    assert frame["id"].tolist() == [1, 2]


def test_wkt_keeps_full_coordinate_precision():
    gdf = gpd.GeoDataFrame(geometry=[Point(-122.123456789012, 37.987654321098)], crs="EPSG:4326")
    frame, _ = to_bq_frame(gdf)
    pt = wkt.loads(frame.loc[0, "geometry"])
    assert (pt.x, pt.y) == (-122.123456789012, 37.987654321098)


def test_geodataframe_without_crs_is_rejected():
    with pytest.raises(ValueError, match="no CRS"):
        to_bq_frame(gpd.GeoDataFrame(geometry=[Point(0, 0)]))


def test_plain_dataframe_passes_through():
    df = pd.DataFrame({"a": [1]})
    frame, schema = to_bq_frame(df)
    assert frame is df and schema == []
