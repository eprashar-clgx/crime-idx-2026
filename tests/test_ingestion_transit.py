import io
import zipfile

import gtfs_kit as gk
import pandas as pd
import pytest

from ingestion.config import raw_gcs_prefix
from ingestion.transit.load import list_feed_zips, parse_zip_name, read_gtfs_tables
from regression_modelling.data_wrangling.transit.feeds import feed_from_tables

# A tiny feed with the quirks the loader must keep: a BOM, a padded column name, padded
# ids and dates (SacRT / DDOT), a blank field, a literal "NA", a header-only file and a
# file the loader does not read (shapes).
_GTFS = {
    "stops.txt": "\ufeffstop_id,stop_name ,stop_lat,stop_lon,parent_station\n"
                 "S1,Main St,41.88,-87.63,\nS2,NA,41.89,-87.64,P1\n",
    "routes.txt": "route_id,route_type\nR1,3\n",
    "trips.txt": "route_id,service_id,trip_id\nR1,1,T1\n",
    "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                      "T1,25:30:00,25:30:00,S1,1\nT1,25:40:00,25:40:00,S2,2\n",
    "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
                    "start_date,end_date\n 1,1,1,1,1,1,0,0,20250101,20251231 \n",
    "calendar_dates.txt": "service_id,date,exception_type\n",
    "shapes.txt": "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\nX,41.8,-87.6,1\n",
}


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in _GTFS.items():
            zf.writestr(name, text.encode("utf-8"))
    return buf.getvalue()


@pytest.mark.parametrize("name, expected", [
    ("mdb-389-20260917.zip", ("mdb-389", "20260917")),
    ("tld-764-20260917.zip", ("tld-764", "20260917")),
    ("mdb-2886-202511251947.zip", ("mdb-2886", "202511251947")),
])
def test_parse_zip_name(name, expected):
    assert parse_zip_name(name) == expected


def test_parse_zip_name_rejects_other_names():
    with pytest.raises(ValueError):
        parse_zip_name("mdb-389.zip")


def test_list_feed_zips_keeps_latest_snapshot_per_city_and_feed():
    root = raw_gcs_prefix("transit").removeprefix("gs://")

    class FakeFS:
        def glob(self, pattern):
            return [f"{root}/san_francisco/mdb-2886-202511251947.zip",
                    f"{root}/oakland/mdb-53-20260917.zip",
                    f"{root}/san_francisco/mdb-53-20260917.zip",
                    f"{root}/san_francisco/mdb-2886-20250101.zip"]

    got = [(z.city, z.feed_id, z.feed_snapshot) for z in list_feed_zips(FakeFS())]
    assert got == [("oakland", "mdb-53", "20260917"),
                   ("san_francisco", "mdb-2886", "202511251947"),
                   ("san_francisco", "mdb-53", "20260917")]


def test_read_gtfs_tables_keeps_values_as_published():
    tables = read_gtfs_tables(_zip_bytes())

    assert set(tables) == {"stops", "routes", "trips", "stop_times", "calendar",
                           "calendar_dates"}
    assert list(tables["stops"].columns)[:2] == ["stop_id", "stop_name"]
    assert tables["calendar"].loc[0, "service_id"] == " 1"
    assert tables["calendar"].loc[0, "end_date"] == "20251231 "
    assert tables["stops"].loc[1, "stop_name"] == "NA"
    assert pd.isna(tables["stops"].loc[0, "parent_station"])
    assert tables["calendar_dates"].empty


def test_feed_from_loaded_tables_matches_reading_the_zip(tmp_path):
    zip_path = tmp_path / "mdb-1-20260101.zip"
    zip_path.write_bytes(_zip_bytes())
    # As BigQuery returns them: object columns with None for NULL.
    pulled = {f: df.astype(object).where(df.notna(), None)
              for f, df in read_gtfs_tables(_zip_bytes()).items()}

    rebuilt = feed_from_tables(pulled)
    original = gk.read_feed(zip_path, dist_units="km")

    for table in ("stops", "routes", "trips", "stop_times", "calendar", "calendar_dates"):
        a, b = getattr(rebuilt, table), getattr(original, table)
        if b is None:
            assert a is None, table
        else:
            pd.testing.assert_frame_equal(a, b, obj=table)
