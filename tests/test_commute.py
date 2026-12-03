"""Commute engine helpers: departure window, service-day check, output shape.

r5py itself is not run here (it needs Java and minutes of network building);
`make commute` runs it, and dbt tests check the result is complete.
"""

import zipfile
from datetime import date, datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyarrow.parquet as pq
import pytest

from commute.travel_times import (
    batches,
    check_service_day,
    departure_window,
    load_hubs,
    to_output,
    write_parquet,
)


def test_window_is_90_departures_from_0730() -> None:
    window = departure_window(date(2026, 12, 8))
    assert window.start == datetime(2026, 12, 8, 7, 30)
    assert window.minutes == 90
    assert window.duration.total_seconds() == 90 * 60


def test_window_rejects_end_before_start() -> None:
    with pytest.raises(ValueError, match="after start"):
        departure_window(date(2026, 12, 8), "09:00", "07:30")


def _gtfs(tmp_path: Path) -> Path:
    path = tmp_path / "gtfs.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "calendar.txt",
            "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
            "WK,1,1,1,1,1,0,0,20261128,20261230\n",
        )
        zf.writestr("calendar_dates.txt", "service_id,date,exception_type\n")
    return path


def test_service_day_inside_feed(tmp_path: Path) -> None:
    assert check_service_day(_gtfs(tmp_path), date(2026, 12, 8)) == 1


@pytest.mark.parametrize(
    "day", [date(2026, 12, 13), date(2027, 3, 2)], ids=["sunday", "after-feed"]
)
def test_service_day_without_service_is_refused(tmp_path: Path, day: date) -> None:
    with pytest.raises(ValueError, match="no service"):
        check_service_day(_gtfs(tmp_path), day)


def test_output_has_every_pair_and_separates_over_max_from_absent() -> None:
    matrix = pd.DataFrame(
        {
            "from_id": ["75101", "75101", "77001", "77002"],
            "to_id": ["chatelet", "roissy_cdg", "chatelet", "chatelet"],
            "travel_time": [12, 55, 70, None],  # 77002: longer than max time
        }
    )
    out, over_max, absent = to_output(
        matrix,
        pd.Series(["75101", "77001", "77002"]),
        pd.Series(["chatelet", "roissy_cdg"]),
        date(2026, 12, 8),
    )

    assert len(out) == 6  # 3 areas x 2 hubs, even if r5py dropped pairs
    assert over_max == 1  # returned by r5py without a time
    assert absent == 2  # 77001 and 77002 to roissy_cdg never came back
    gap = out[(out.commune_code == "77001") & (out.hub_id == "roissy_cdg")]
    assert gap["travel_time_minutes"].isna().all()
    assert set(out["reference_day"]) == {"2026-12-08"}


def test_parquet_keeps_run_metadata(tmp_path: Path) -> None:
    path = tmp_path / "out" / "travel_times_2026-12-08.parquet"
    write_parquet(
        pd.DataFrame({"commune_code": ["75101"], "travel_time_minutes": [12.0]}),
        path,
        {"reference_day": "2026-12-08"},
    )
    assert pq.read_schema(path).metadata[b"reference_day"] == b"2026-12-08"


def test_hub_seed_has_the_five_hubs() -> None:
    hubs = load_hubs()
    assert set(hubs["id"]) == {
        "chatelet",
        "la_defense",
        "paris_saclay",
        "marne_la_vallee",
        "roissy_cdg",
    }
    assert hubs.crs.to_epsg() == 4326
    # all hubs inside Île-de-France
    assert hubs.geometry.x.between(1.4, 3.6).all() and hubs.geometry.y.between(48.1, 49.3).all()


def test_batches_cover_every_origin_once_in_stable_order() -> None:
    frame = gpd.GeoDataFrame(
        {"id": ["c", "a", "e", "b", "d"]}, geometry=gpd.points_from_xy([0] * 5, [0] * 5)
    )
    parts = batches(frame, 2)
    assert [list(p["id"]) for p in parts] == [["a", "b"], ["c", "d"], ["e"]]


def test_batch_size_must_be_positive() -> None:
    with pytest.raises(ValueError):
        batches(gpd.GeoDataFrame({"id": ["a"]}, geometry=gpd.points_from_xy([0], [0])), 0)
