"""Cut the IDFM GTFS feed down to the trips that run on one day.

R5 keeps every trip of a feed in memory. The IDFM feed holds ~33 days of
service (551,826 trips, a 1 GB stop_times.txt), but a commute run uses one
day (144,988 trips on Tue 2026-12-08). On a 16 GB laptop the full feed did
not fit: Java either paged to disk for hours (11 GB heap) or ran out of
memory (6 GB heap). A one-day feed is ~4x smaller and routes the same
journeys for that day, since trips of other days could never be used.

Kept: trips whose service runs on the day, their stop_times, routes and
calendar rows, plus agency, stops and transfers unchanged. Dropped: files R5
does not route with (shapes, pathways, ticketing and booking extras).
The derived feed is cached per day under data/interim/gtfs/.
"""

import csv
import io
import logging
import zipfile
from datetime import date
from pathlib import Path

import duckdb

from ingestion.download_gtfs import active_service_ids

logger = logging.getLogger(__name__)

COPIED_AS_IS = ("agency.txt", "stops.txt", "transfers.txt", "feed_info.txt")


def _rows(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    with zf.open(name) as fh:
        return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")))


def _filtered_csv(con: duckdb.DuckDBPyConnection, path: Path, where: str) -> bytes:
    """Return a CSV (header + rows) of `path` filtered by `where`, values untouched."""
    out = path.with_suffix(".filtered.csv")
    con.execute(
        f"""
        copy (
            select * from read_csv('{path.as_posix()}', all_varchar = true, header = true,
                                   quote = '"', escape = '"')
            where {where}
        ) to '{out.as_posix()}' (header true, quote '"')
        """
    )
    data = out.read_bytes()
    out.unlink()
    return data


def build_day_feed(source_zip: Path, day: date, dest_zip: Path, work_dir: Path) -> dict[str, int]:
    """Write a GTFS zip holding only the service of `day`; return row counts.

    Args:
        source_zip: Full GTFS feed.
        day: Day to keep.
        dest_zip: Output zip (written atomically: .part then rename).
        work_dir: Scratch directory for the extracted large files.

    Returns:
        Number of kept rows per file (services, trips, stop_times, routes).

    Raises:
        ValueError: No service runs on that day.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source_zip) as zf:
        services = active_service_ids(
            _rows(zf, "calendar.txt"), _rows(zf, "calendar_dates.txt"), day
        )
        if not services:
            raise ValueError(f"{source_zip.name} has no service on {day}")
        for name in (
            "trips.txt",
            "stop_times.txt",
            "routes.txt",
            "calendar.txt",
            "calendar_dates.txt",
        ):
            if name in zf.namelist():
                zf.extract(name, work_dir)
        copied = {n: zf.read(n) for n in COPIED_AS_IS if n in zf.namelist()}

    con = duckdb.connect()
    try:
        con.execute("create temp table active(service_id varchar)")
        con.executemany("insert into active values (?)", [(s,) for s in sorted(services)])
        trips_csv = _filtered_csv(
            con, work_dir / "trips.txt", "service_id in (select service_id from active)"
        )
        trips_path = (work_dir / "trips.txt").as_posix()
        con.execute(
            f"""create temp table kept_trips as
                select trip_id, route_id
                from read_csv('{trips_path}', all_varchar = true, header = true,
                              quote = '"', escape = '"')
                where service_id in (select service_id from active)"""
        )
        files = {
            "trips.txt": trips_csv,
            "stop_times.txt": _filtered_csv(
                con, work_dir / "stop_times.txt", "trip_id in (select trip_id from kept_trips)"
            ),
            "routes.txt": _filtered_csv(
                con, work_dir / "routes.txt", "route_id in (select route_id from kept_trips)"
            ),
            "calendar.txt": _filtered_csv(
                con, work_dir / "calendar.txt", "service_id in (select service_id from active)"
            ),
            "calendar_dates.txt": _filtered_csv(
                con,
                work_dir / "calendar_dates.txt",
                "service_id in (select service_id from active)",
            ),
        }
        counts = {
            "services": len(services),
            "trips": con.execute("select count(*) from kept_trips").fetchall()[0][0],
            "routes": con.execute("select count(distinct route_id) from kept_trips").fetchall()[0][
                0
            ],
        }
    finally:
        con.close()
    counts["stop_times"] = files["stop_times.txt"].count(b"\n") - 1

    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    part = dest_zip.with_name(dest_zip.name + ".part")
    with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for name, data in {**copied, **files}.items():
            out.writestr(name, data)
    part.replace(dest_zip)
    for extracted in work_dir.glob("*.txt"):
        extracted.unlink()
    logger.info("one-day GTFS for %s: %s -> %s", day, counts, dest_zip)
    return counts
