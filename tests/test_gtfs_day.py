"""One-day GTFS feed: only the reference day's trips survive, values untouched."""

import csv
import io
import zipfile
from datetime import date
from pathlib import Path

import pytest

from commute.gtfs_day import build_day_feed

FEED = {
    "agency.txt": "agency_id,agency_name\nA,RATP\n",
    "stops.txt": "stop_id,stop_name,stop_lat,stop_lon\nS1,Gare A,48.8,2.3\nS2,Gare B,48.9,2.4\n",
    "routes.txt": "route_id,agency_id,route_short_name,route_type\nR1,A,1,1\nR2,A,2,1\n",
    "calendar.txt": (
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
        "WK,1,1,1,1,1,0,0,20261128,20261230\n"
        "SU,0,0,0,0,0,0,1,20261128,20261230\n"
    ),
    "calendar_dates.txt": "service_id,date,exception_type\n",
    # a headsign with a comma inside quotes must survive untouched
    "trips.txt": (
        'route_id,service_id,trip_id,trip_headsign\nR1,WK,T1,"Gare B, quai 2"\nR2,SU,T2,Gare A\n'
    ),
    "stop_times.txt": (
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
        "T1,08:00:00,08:00:00,S1,1\n"
        "T1,08:10:00,08:10:00,S2,2\n"
        "T2,09:00:00,09:00:00,S2,1\n"
    ),
    "shapes.txt": "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\nSH,48.8,2.3,1\n",
}


@pytest.fixture
def feed(tmp_path: Path) -> Path:
    path = tmp_path / "full.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, text in FEED.items():
            zf.writestr(name, text)
    return path


def _table(zip_path: Path, name: str) -> list[dict[str, str]]:
    with zipfile.ZipFile(zip_path) as zf, zf.open(name) as fh:
        return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")))


def test_keeps_only_the_days_trips(feed: Path, tmp_path: Path) -> None:
    out = tmp_path / "day.zip"
    counts = build_day_feed(feed, date(2026, 12, 8), out, tmp_path / "work")

    assert counts == {"services": 1, "trips": 1, "routes": 1, "stop_times": 2}
    assert [t["trip_id"] for t in _table(out, "trips.txt")] == ["T1"]
    assert {r["trip_id"] for r in _table(out, "stop_times.txt")} == {"T1"}
    assert [r["route_id"] for r in _table(out, "routes.txt")] == ["R1"]
    assert [r["service_id"] for r in _table(out, "calendar.txt")] == ["WK"]


def test_values_survive_untouched(feed: Path, tmp_path: Path) -> None:
    out = tmp_path / "day.zip"
    build_day_feed(feed, date(2026, 12, 8), out, tmp_path / "work")
    assert _table(out, "trips.txt")[0]["trip_headsign"] == "Gare B, quai 2"
    assert _table(out, "stop_times.txt")[0]["departure_time"] == "08:00:00"  # not reformatted
    assert len(_table(out, "stops.txt")) == 2  # stops copied as is


def test_drops_files_r5_does_not_route_with(feed: Path, tmp_path: Path) -> None:
    out = tmp_path / "day.zip"
    build_day_feed(feed, date(2026, 12, 8), out, tmp_path / "work")
    assert "shapes.txt" not in zipfile.ZipFile(out).namelist()
    assert not list((tmp_path / "work").glob("*.txt"))  # scratch files cleaned up


def test_day_without_service_is_refused(feed: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no service"):
        build_day_feed(feed, date(2027, 3, 2), tmp_path / "day.zip", tmp_path / "work")
