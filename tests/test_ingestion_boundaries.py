import zipfile

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

from ingestion.boundaries.load import read_boundary

_POLY = Polygon([(-115.1712345678912, 36.1712345678912), (-115.1601234567891, 36.1712345678912),
                 (-115.1601234567891, 36.1801234567891)])


def _zip(tmp_path, crs: str) -> bytes:
    src = gpd.GeoDataFrame({"GEOID": ["320030001001"], "ALAND": [12345], "AWATER": [0]},
                           geometry=[_POLY], crs=crs)
    src.to_file(tmp_path / "cb_2025_us_bg_500k.shp")
    zip_path = tmp_path / "cb_2025_us_bg_500k.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in tmp_path.glob("cb_2025_us_bg_500k.*"):
            if f.suffix != ".zip":
                zf.write(f, f.name)
    return zip_path.read_bytes()


def test_read_boundary_lowercases_and_retags_nad83_without_moving_coordinates(tmp_path):
    gdf = read_boundary(_zip(tmp_path, "EPSG:4269"))

    assert list(gdf.columns) == ["geoid", "aland", "awater", "geometry"]
    assert gdf.loc[0, "geoid"] == "320030001001"
    assert gdf.crs.to_epsg() == 4326
    # Shapefiles store exterior rings clockwise; the reader re-orders them counter-clockwise
    # (BigQuery's orientation) without moving a vertex.
    assert gdf.geometry[0].exterior.is_ccw
    assert set(gdf.geometry[0].exterior.coords) == set(_POLY.exterior.coords)


def test_read_boundary_rejects_other_crs(tmp_path):
    with pytest.raises(ValueError, match="EPSG:4269"):
        read_boundary(_zip(tmp_path, "EPSG:4326"))
