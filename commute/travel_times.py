"""Compute public-transport travel times from every IDF area to the 5 job hubs.

For one GTFS reference day (a parameter, so a later timetable with new metro
lines can be compared with this one):
- network  : r5py TransportNetwork from the OSM street extract + the IDFM GTFS;
- origins  : each area's population-weighted centre (dbt model
             int_commune__population_centre, from the Insee 200 m grid);
- hubs     : transform/seeds/job_hubs.csv (5 GTFS stations);
- times    : departures every minute in the window (default 07:30-09:00),
             door to door by walking + public transport, MEDIAN kept;
- output   : commute/output/travel_times_<day>.parquet, read by dbt through the
             `commute.travel_times` source (mart_commute).

Run: `uv run python -m commute.travel_times --day 2026-12-08`
Memory: R5 builds the whole network in RAM; r5py defaults to 80% of RAM and
accepts `--max-memory 6G` on the same command line. The JVM heap must fit in
FREE physical RAM: on a 16 GB laptop, 11 GB made Windows page to disk and the
run crawled for hours (2026-12-03). Origins are routed in batches, each saved
to commute/output/_batches/<day>/, so a stopped run resumes where it stopped.
"""

import argparse
import csv
import io
import logging
import time as clock
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from commute.gtfs_day import build_day_feed
from ingestion.config import DATA_DIR, RAW_DIR, REPO_ROOT, WAREHOUSE_PATH
from ingestion.download_gtfs import REFERENCE_DAY, active_service_ids

logger = logging.getLogger(__name__)

DEFAULT_GTFS = RAW_DIR / "gtfs" / "IDFM-gtfs.zip"
DEFAULT_OSM = RAW_DIR / "osm" / "ile-de-france-latest.osm.pbf"
HUBS_CSV = REPO_ROOT / "transform" / "seeds" / "job_hubs.csv"
OUTPUT_DIR = REPO_ROOT / "commute" / "output"
ORIGINS_TABLE = "intermediate.int_commune__population_centre"

# Walking speed, km/h (decision D54). r5py's default is 3.6 km/h, below every
# group of the reference study: Bohannon RW (1997), "Comfortable and maximum
# walking speed of adults aged 20-79 years: reference values and determinants",
# Age and Ageing 26(1):15-19, doi:10.1093/ageing/26.1.15. Mean comfortable
# speed ranged from 127.2 cm/s (women in their seventies) to 146.2 cm/s (men
# in their forties), i.e. 4.6-5.3 km/h. We take the slowest group mean,
# 127.2 cm/s = 4.58 km/h, rounded to 4.6: conservative, and chosen from the
# source, not from the planner check (which used it afterwards).
WALKING_SPEED_KMH = 4.6


@dataclass(frozen=True)
class DepartureWindow:
    """Departures every minute from `start` (included) for `minutes` minutes."""

    start: datetime
    minutes: int

    @property
    def duration(self) -> timedelta:
        """Window length as a timedelta (what r5py expects)."""
        return timedelta(minutes=self.minutes)


def departure_window(day: date, start: str = "07:30", end: str = "09:00") -> DepartureWindow:
    """Build the departure window of one day from HH:MM bounds.

    Args:
        day: Reference day of the timetable.
        start: First departure, HH:MM.
        end: End of the window, HH:MM (departures stop one minute before).

    Returns:
        The window; 07:30-09:00 gives 90 departures, one per minute.

    Raises:
        ValueError: The end is not after the start.
    """
    start_t, end_t = time.fromisoformat(start), time.fromisoformat(end)
    first = datetime.combine(day, start_t)
    minutes = int((datetime.combine(day, end_t) - first).total_seconds() // 60)
    if minutes <= 0:
        raise ValueError(f"window end {end} must be after start {start}")
    return DepartureWindow(start=first, minutes=minutes)


def _read_zip_csv(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    with zf.open(name) as fh:
        return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")))


def check_service_day(gtfs_zip: Path, day: date) -> int:
    """Return how many GTFS services run on `day`; raise if none.

    A day outside the feed's dates would silently give "no connection" for
    every journey, so it is checked before any routing.

    Raises:
        ValueError: No service on that day in this GTFS file.
    """
    with zipfile.ZipFile(gtfs_zip) as zf:
        calendar = _read_zip_csv(zf, "calendar.txt")
        calendar_dates = _read_zip_csv(zf, "calendar_dates.txt")
    services = active_service_ids(calendar, calendar_dates, day)
    if not services:
        raise ValueError(f"{gtfs_zip.name} has no service on {day}: pick a day inside the feed")
    return len(services)


def load_origins(db_path: Path) -> gpd.GeoDataFrame:
    """Read the population-weighted origin of every area from the dbt model."""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        frame = con.sql(
            f"select commune_code, origin_longitude, origin_latitude from {ORIGINS_TABLE}"
        ).df()
    finally:
        con.close()
    return gpd.GeoDataFrame(
        {"id": frame["commune_code"]},
        geometry=gpd.points_from_xy(frame["origin_longitude"], frame["origin_latitude"]),
        crs="EPSG:4326",
    )


def load_hubs(hubs_csv: Path = HUBS_CSV) -> gpd.GeoDataFrame:
    """Read the job hubs (id + WGS-84 point) from the dbt seed."""
    frame = pd.read_csv(hubs_csv, dtype={"hub_id": str})
    return gpd.GeoDataFrame(
        {"id": frame["hub_id"]},
        geometry=gpd.points_from_xy(frame["longitude"], frame["latitude"]),
        crs="EPSG:4326",
    )


def to_output(
    matrix: pd.DataFrame, origins: pd.Series, hubs: pd.Series, day: date
) -> tuple[pd.DataFrame, int, int]:
    """Shape r5py's matrix into one row per (area, hub), with every pair present.

    Args:
        matrix: r5py result with columns from_id, to_id, travel_time (minutes, median).
        origins: All origin ids that should appear.
        hubs: All hub ids that should appear.
        day: Reference day, stored on every row.

    Returns:
        The table, the number of pairs r5py returned without a time (the
        median trip is longer than max time: a real result, decision D51),
        and the number of pairs absent from r5py's result (a bug).
    """
    expected = pd.MultiIndex.from_product([origins, hubs], names=["commune_code", "hub_id"])
    times = (
        matrix.rename(
            columns={
                "from_id": "commune_code",
                "to_id": "hub_id",
                "travel_time": "travel_time_minutes",
            }
        )
        .set_index(["commune_code", "hub_id"])["travel_time_minutes"]
        .reindex(expected)
    )
    returned = pd.MultiIndex.from_frame(
        matrix[["from_id", "to_id"]].astype(str), names=["commune_code", "hub_id"]
    )
    absent = int((~expected.isin(returned)).sum())
    out = times.reset_index()
    out["travel_time_minutes"] = out["travel_time_minutes"].astype("float64")
    out["reference_day"] = day.isoformat()
    return out, int(out["travel_time_minutes"].isna().sum()) - absent, absent


def write_parquet(table: pd.DataFrame, path: Path, metadata: dict[str, str]) -> None:
    """Write the result with run parameters in the Parquet file metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    arrow = pa.Table.from_pandas(table, preserve_index=False)
    arrow = arrow.replace_schema_metadata(
        {**(arrow.schema.metadata or {}), **{k: str(v) for k, v in metadata.items()}}
    )
    pq.write_table(arrow, path)


def batches(frame: gpd.GeoDataFrame, size: int) -> list[gpd.GeoDataFrame]:
    """Split origins into consecutive batches of at most `size` rows (stable order)."""
    if size <= 0:
        raise ValueError("batch size must be positive")
    ordered = frame.sort_values("id").reset_index(drop=True)
    return [ordered.iloc[i : i + size] for i in range(0, len(ordered), size)]


def main(argv: list[str] | None = None) -> int:
    """Build the network, compute the matrix, write the Parquet file."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--day", type=date.fromisoformat, default=REFERENCE_DAY, help="GTFS reference day"
    )
    parser.add_argument("--gtfs", type=Path, default=DEFAULT_GTFS)
    parser.add_argument("--osm", type=Path, default=DEFAULT_OSM)
    parser.add_argument("--start", default="07:30")
    parser.add_argument("--end", default="09:00")
    parser.add_argument("--max-hours", type=float, default=4.0, help="longest trip kept")
    parser.add_argument(
        "--walking-speed", type=float, default=WALKING_SPEED_KMH, help="km/h (see D54)"
    )
    parser.add_argument("--batch-size", type=int, default=100, help="origins per saved batch")
    args, _unknown = parser.parse_known_args(argv)  # unknown args (e.g. --max-memory) go to r5py

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    window = departure_window(args.day, args.start, args.end)
    services = check_service_day(args.gtfs, args.day)
    logger.info("%s: %d services run on %s", args.gtfs.name, services, args.day)

    origins = load_origins(WAREHOUSE_PATH)
    hubs = load_hubs()
    logger.info(
        "%d origins x %d hubs, %d departures from %s",
        len(origins),
        len(hubs),
        window.minutes,
        window.start,
    )

    import r5py  # imported late: r5py reads its JVM options from the command line at import

    # One-day feed: R5 keeps every trip of a feed in memory, the full IDFM feed
    # (~33 days) does not fit a 16 GB laptop. Built once per day, then reused.
    day_feed = DATA_DIR / "interim" / "gtfs" / f"{args.gtfs.stem}_{args.day.isoformat()}.zip"
    if not day_feed.exists():
        build_day_feed(
            args.gtfs, args.day, day_feed, work_dir=DATA_DIR / "interim" / "gtfs" / "_work"
        )
    network = r5py.TransportNetwork(args.osm, [day_feed])  # cached by r5py after first build
    # one folder per day AND walking speed, so a resumed run never mixes speeds
    batch_dir = OUTPUT_DIR / "_batches" / f"{args.day.isoformat()}_walk{args.walking_speed}"
    batch_dir.mkdir(parents=True, exist_ok=True)
    parts = batches(origins, args.batch_size)
    for number, batch in enumerate(parts, start=1):
        batch_path = batch_dir / f"batch_{number:03d}_of_{len(parts):03d}.parquet"
        if batch_path.exists():
            logger.info("batch %d/%d already done, skipped", number, len(parts))
            continue
        started = clock.monotonic()
        matrix = r5py.TravelTimeMatrix(
            network,
            origins=batch,
            destinations=hubs,
            departure=window.start,
            departure_time_window=window.duration,
            percentiles=[50],
            transport_modes=[r5py.TransportMode.TRANSIT, r5py.TransportMode.WALK],
            max_time=timedelta(hours=args.max_hours),
            speed_walking=args.walking_speed,
            snap_to_network=True,
        )
        pd.DataFrame(matrix).to_parquet(batch_path, index=False)
        logger.info(
            "batch %d/%d: %d origins in %.0f s",
            number,
            len(parts),
            len(batch),
            clock.monotonic() - started,
        )

    combined = pd.concat([pd.read_parquet(f) for f in sorted(batch_dir.glob("batch_*.parquet"))])
    table, over_max, absent = to_output(combined, origins["id"], hubs["id"], args.day)

    path = OUTPUT_DIR / f"travel_times_{args.day.isoformat()}.parquet"
    write_parquet(
        table,
        path,
        {
            "reference_day": args.day.isoformat(),
            "departure_window": f"{args.start}-{args.end}, every minute, median",
            "gtfs_file": args.gtfs.name,
            "gtfs_day_feed": day_feed.name,
            "osm_file": args.osm.name,
            "max_hours": str(args.max_hours),
            "walking_speed_kmh": str(args.walking_speed),
            "computed_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    logger.info(
        "wrote %s (%d rows, %d longer than %s h, %d absent)",
        path,
        len(table),
        over_max,
        args.max_hours,
        absent,
    )
    if absent:
        raise RuntimeError(f"{absent} area-hub pairs are absent from the r5py result: see {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
