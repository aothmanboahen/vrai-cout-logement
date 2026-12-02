"""Safe zip extraction and the GTFS service calendar."""

import zipfile
from datetime import date
from pathlib import Path

import pytest

from ingestion.archive import UnsafeArchiveError, extract_members
from ingestion.download_gtfs import REFERENCE_DAY, active_service_ids, feed_date_range


def _zip(path: Path, members: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in members.items():
            zf.writestr(name, content)
    return path


def test_extracts_only_wanted_members_flattened(tmp_path: Path) -> None:
    archive = _zip(tmp_path / "bdnb.zip", {"csv/parcelle.csv": "a\n1\n", "csv/other.csv": "x"})
    out = extract_members(archive, tmp_path / "out", {"parcelle.csv"}, flatten=True)

    assert out == [tmp_path / "out" / "parcelle.csv"]
    assert out[0].read_text() == "a\n1\n"
    assert not (tmp_path / "out" / "other.csv").exists()


def test_missing_wanted_member_raises(tmp_path: Path) -> None:
    archive = _zip(tmp_path / "a.zip", {"stops.txt": "x"})
    with pytest.raises(FileNotFoundError, match="calendar.txt"):
        extract_members(archive, tmp_path / "out", {"stops.txt", "calendar.txt"})


@pytest.mark.parametrize("evil", ["../escape.txt", "/etc/passwd", "a/../../escape.txt", "C:/x.txt"])
def test_zip_slip_is_refused(tmp_path: Path, evil: str) -> None:
    archive = _zip(tmp_path / "evil.zip", {evil: "pwned"})
    with pytest.raises(UnsafeArchiveError):
        extract_members(archive, tmp_path / "out")
    assert not (tmp_path / "escape.txt").exists()


def test_already_extracted_file_is_not_rewritten(tmp_path: Path) -> None:
    archive = _zip(tmp_path / "a.zip", {"stops.txt": "abc"})
    (first,) = extract_members(archive, tmp_path / "out")
    mtime = first.stat().st_mtime_ns
    (second,) = extract_members(archive, tmp_path / "out")
    assert second.stat().st_mtime_ns == mtime


DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _calendar_row(service_id: str, pattern: str) -> dict[str, str]:
    """Build a calendar.txt row from a 7-char Mon..Sun pattern like "1111100"."""
    row = dict(zip(DAYS, pattern, strict=True))
    return row | {"service_id": service_id, "start_date": "20261128", "end_date": "20261230"}


# Weekday service and Sunday-only service, through December.
CALENDAR = [_calendar_row("WK", "1111100"), _calendar_row("SU", "0000001")]
CALENDAR_DATES = [
    {"service_id": "WK", "date": "20261225", "exception_type": "2"},  # removed on Christmas
    {"service_id": "SU", "date": "20261225", "exception_type": "1"},  # Sunday service instead
    {"service_id": "EXTRA", "date": "20261208", "exception_type": "1"},
]


def test_weekday_pattern_and_added_service() -> None:
    assert active_service_ids(CALENDAR, CALENDAR_DATES, date(2026, 12, 8)) == {"WK", "EXTRA"}


def test_exception_removes_and_adds_service() -> None:
    assert active_service_ids(CALENDAR, CALENDAR_DATES, date(2026, 12, 25)) == {"SU"}


def test_outside_date_range_has_no_service() -> None:
    assert active_service_ids(CALENDAR, [], date(2027, 1, 5)) == set()


def test_feed_date_range_includes_calendar_dates() -> None:
    assert feed_date_range(CALENDAR, CALENDAR_DATES) == (date(2026, 11, 28), date(2026, 12, 30))


def test_reference_day_is_a_tuesday_before_christmas_holidays() -> None:
    assert REFERENCE_DAY.weekday() == 1
    assert date(2026, 12, 19) > REFERENCE_DAY  # Zone C holidays start 19 Dec 2026
