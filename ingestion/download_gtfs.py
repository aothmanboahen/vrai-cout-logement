"""Download the IDFM GTFS timetables into data/raw/gtfs/ and check the reference day.

The IDFM feed covers only the next ~30 days and is not archived, so the first
snapshot is kept (idempotent) and dated in the manifest. Small GTFS files are
extracted to data/raw/gtfs/extracted/ for loading; stop_times.txt (1 GB) and
shapes.txt stay in the zip, which r5py reads directly in Phase 3.

Commute times are computed on one "normal" weekday, so after downloading we
verify that the reference day really has service in the snapshot.

Run: `uv run python -m ingestion.download_gtfs`
"""

import csv
import logging
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path

from ingestion.archive import extract_members
from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import FileSource, download_sources, setup_logging

logger = logging.getLogger(__name__)

SOURCES: list[FileSource] = [
    FileSource(
        key="idfm_gtfs",
        url="https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip",
        path="gtfs/IDFM-gtfs.zip",
        licence="Licence Mobilité (Île-de-France Mobilités)",
    )
]

# Files small enough to be useful in SQL (stops for the Line 14 study, calendar
# for checks).
TABLES: tuple[str, ...] = (
    "agency.txt",
    "routes.txt",
    "trips.txt",
    "stops.txt",
    "calendar.txt",
    "calendar_dates.txt",
)

# Tuesday of a normal (non-holiday) week inside the 2026-12-01 snapshot.
# Zone C Christmas holidays start on 2026-12-19.
REFERENCE_DAY = date(2026, 12, 8)

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _parse(yyyymmdd: str) -> date:
    return date(int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:8]))


def active_service_ids(
    calendar: Iterable[Mapping[str, str]],
    calendar_dates: Iterable[Mapping[str, str]],
    day: date,
) -> set[str]:
    """Return the GTFS service_ids running on `day`.

    Follows the GTFS reference: `calendar.txt` gives weekly patterns within a
    date range, and `calendar_dates.txt` adds (exception_type 1) or removes
    (exception_type 2) a service on specific dates.

    Args:
        calendar: Rows of calendar.txt (values as strings).
        calendar_dates: Rows of calendar_dates.txt (values as strings).
        day: Day to test.

    Returns:
        The set of service_ids with service on that day.
    """
    weekday = _WEEKDAYS[day.weekday()]
    active = {
        row["service_id"]
        for row in calendar
        if row[weekday] == "1" and _parse(row["start_date"]) <= day <= _parse(row["end_date"])
    }
    for row in calendar_dates:
        if _parse(row["date"]) != day:
            continue
        if row["exception_type"] == "1":
            active.add(row["service_id"])
        elif row["exception_type"] == "2":
            active.discard(row["service_id"])
    return active


def feed_date_range(
    calendar: Iterable[Mapping[str, str]], calendar_dates: Iterable[Mapping[str, str]]
) -> tuple[date, date]:
    """Return the first and last dates any service is defined for in the feed."""
    days = [_parse(r["start_date"]) for r in calendar] + [_parse(r["end_date"]) for r in calendar]
    days += [_parse(r["date"]) for r in calendar_dates]
    if not days:
        raise ValueError("feed has no calendar information")
    return min(days), max(days)


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    """Download the snapshot, extract the small tables, check the reference day.

    Raises:
        RuntimeError: The snapshot has no service on REFERENCE_DAY.
    """
    setup_logging()
    (zip_path,) = download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)
    out_dir = RAW_DIR / "gtfs" / "extracted"
    extract_members(zip_path, out_dir, set(TABLES))

    calendar = _read_rows(out_dir / "calendar.txt")
    calendar_dates = _read_rows(out_dir / "calendar_dates.txt")
    first, last = feed_date_range(calendar, calendar_dates)
    services = active_service_ids(calendar, calendar_dates, REFERENCE_DAY)
    logger.info(
        "GTFS feed covers %s to %s; %d services run on reference day %s",
        first, last, len(services), REFERENCE_DAY,
    )  # fmt: skip
    if not services:
        raise RuntimeError(f"GTFS snapshot has no service on {REFERENCE_DAY}")


if __name__ == "__main__":
    main()
