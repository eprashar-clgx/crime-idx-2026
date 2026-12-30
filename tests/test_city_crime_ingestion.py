import pandas as pd
import pytest

from crime_blockgroup_mapping.constants import CITIES, CityConfig
from ingestion.city_crime.load import config_frames, raw_frame


def _cfg(**kw):
    base = dict(name="Test", state_fips="00", place_fips="00000", crime_csv="unused.csv",
                lat_col="lat", lon_col="lon", crime_type_col="code", crime_type_mapping={})
    return CityConfig(**{**base, **kw})


def test_raw_frame_keeps_published_columns_and_adds_order_and_wgs84_point():
    # Dallas: Texas State Plane North Central (US ft), as published text.
    df = pd.DataFrame({"X Coord": ["2490000", None], "Y Coord": ["6970000", None],
                       "code": ["220", "13A"]})
    gdf, n_invalid = raw_frame(df, _cfg(lat_col="y_coord", lon_col="x_coord", crs="EPSG:2276"))

    assert list(gdf.columns) == ["X Coord", "Y Coord", "code", "source_row", "geom"]
    assert gdf.source_row.tolist() == [1, 2]
    assert gdf.crs.to_epsg() == 4326
    assert -97.2 < gdf.geom.iloc[0].x < -96.4 and 32.5 < gdf.geom.iloc[0].y < 33.1
    assert gdf.geom.iloc[1] is None and n_invalid == 0


def test_raw_frame_nulls_points_bigquery_would_reject():
    df = pd.DataFrame({"lat": ["40.0", "95.0"], "lon": ["-80.0", "-80.0"]})
    gdf, n_invalid = raw_frame(df, _cfg())
    assert n_invalid == 1
    assert gdf.geom.iloc[0].y == pytest.approx(40.0)
    assert gdf.geom.iloc[1] is None


def test_config_frames_give_every_city_the_date_format_the_sql_parses_with():
    config = config_frames()["city_config"].set_index("city")
    assert config["date_format"].to_dict() == {c: cfg.date_format for c, cfg in CITIES.items()}
    assert config["date_format"].str.contains("%Y|%y").all()
