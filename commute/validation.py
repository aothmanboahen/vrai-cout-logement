"""Check 10 computed travel times against the official IDFM journey planner.

Two steps, because the planner lookups are done by hand on
https://www.iledefrance-mobilites.fr (no API key involved):

1. `uv run python -m commute.validation prepare`
   writes commute/validation/journeys.csv: for each journey, an address near
   the area's origin point (reverse-geocoded with the national address
   service, BAN / IGN Géoplateforme), the hub station, the date and departure
   time to enter in the planner, our median time, and an empty
   `planner_minutes` column.
2. Fill `planner_minutes` (the duration of the planner's first result) and
   `planner_arrival` (its arrival time) for a departure at 08:15 on the
   reference day.
3. `uv run python -m commute.validation engine-check --max-memory 12G`
   routes the same 10 journeys with r5py for ONE departure at 08:15 and
   stores `engine_0815_minutes` (needs the RAM of the main run).
4. `uv run python -m commute.validation report`
   writes two tables into commute/README.md, between the validation markers.

Two different questions, two tables (decision D53):
- A. Engine check (pass/fail, +/-5 min): r5py leaving at 08:15 against the
  planner leaving at 08:15 (planner arrival - 08:15). Same question on both
  sides, so the network, walking and transfers are what is tested.
- B. What the median adds (information): our MEDIAN over 90 departures
  (07:30-08:59), which includes waiting for the next service, against the
  planner's duration, which starts when you leave to catch the right train.
  B's gap is by design: a commuter lives the median, not the best case.
"""

import argparse
import csv
import logging
import sys
from pathlib import Path

import duckdb
import pandas as pd
import requests

from commute.travel_times import HUBS_CSV, OUTPUT_DIR, WALKING_SPEED_KMH
from ingestion.config import REPO_ROOT, USER_AGENT, WAREHOUSE_PATH
from ingestion.download_gtfs import REFERENCE_DAY

logger = logging.getLogger(__name__)

VALIDATION_CSV = REPO_ROOT / "commute" / "validation" / "journeys.csv"
README = REPO_ROOT / "commute" / "README.md"
START, END = "<!-- validation:start -->", "<!-- validation:end -->"
REVERSE_URL = "https://data.geopf.fr/geocodage/reverse"
PLANNER_DEPARTURE = "08:15"
ENGINE_COLUMN = "engine_0815_minutes"
BEFORE_COLUMN = "engine_0815_walk36_minutes"  # same check at r5py's default 3.6 km/h
TOLERANCE_MINUTES = 5

# 10 journeys chosen to test different situations, not at random.
JOURNEYS: list[tuple[str, str, str]] = [
    ("75111", "chatelet", "short metro trip"),
    ("93066", "roissy_cdg", "RER B to the airport"),
    ("95018", "la_defense", "Transilien suburb"),
    ("78646", "la_defense", "rail from the west"),
    ("91377", "paris_saclay", "bus to the plateau (no Line 18 yet)"),
    ("94028", "chatelet", "metro line 8"),
    ("77288", "chatelet", "long RER D trip"),
    ("93051", "marne_la_vallee", "short local trip"),
    ("95127", "la_defense", "end of RER A"),
    ("77379", "chatelet", "far rural line"),
]


def nearest_address(longitude: float, latitude: float, session: requests.Session) -> str:
    """Return the closest postal address to a point (BAN reverse geocoding)."""
    response = session.get(
        REVERSE_URL, params={"lon": longitude, "lat": latitude, "limit": 1}, timeout=30
    )
    response.raise_for_status()
    features = response.json().get("features", [])
    return features[0]["properties"]["label"] if features else ""


def prepare(day: str = REFERENCE_DAY.isoformat()) -> pd.DataFrame:
    """Write the journeys sheet with addresses and our median times."""
    codes = sorted({code for code, _, _ in JOURNEYS})
    con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    try:
        origins = con.execute(
            """select p.commune_code, d.commune_name, p.origin_longitude, p.origin_latitude
               from intermediate.int_commune__population_centre p
               join marts.dim_commune d using (commune_code)
               where p.commune_code in (select unnest(?::varchar[]))""",
            [codes],
        ).df()
    finally:
        con.close()
    times = pd.read_parquet(OUTPUT_DIR / f"travel_times_{day}.parquet")
    hubs = pd.read_csv(HUBS_CSV, dtype=str)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    rows = []
    for number, (code, hub_id, purpose) in enumerate(JOURNEYS, start=1):
        origin = origins.set_index("commune_code").loc[code]
        hub = hubs.set_index("hub_id").loc[hub_id]
        ours = times[(times.commune_code == code) & (times.hub_id == hub_id)]["travel_time_minutes"]
        rows.append(
            {
                "journey": number,
                "purpose": purpose,
                "from_area": f"{origin.commune_name} ({code})",
                "from_address": nearest_address(
                    origin.origin_longitude, origin.origin_latitude, session
                ),
                "to_hub": hub.hub_name,
                "to_station": hub.gtfs_stop_name,
                "date": day,
                "depart_at": PLANNER_DEPARTURE,
                "our_median_minutes": None if ours.empty else round(float(ours.iloc[0])),
                "planner_minutes": "",
            }
        )
    sheet = pd.DataFrame(rows)
    VALIDATION_CSV.parent.mkdir(parents=True, exist_ok=True)
    sheet.to_csv(VALIDATION_CSV, index=False, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    return sheet


def minutes_after(clock_time: str, start: str = PLANNER_DEPARTURE) -> int:
    """Minutes from `start` to `clock_time` (both "HH:MM", same day)."""
    hours, minutes = (int(x) for x in clock_time.split(":"))
    start_hours, start_minutes = (int(x) for x in start.split(":"))
    return hours * 60 + minutes - (start_hours * 60 + start_minutes)


def _numbers(sheet: pd.DataFrame, column: str) -> pd.Series:
    values = pd.to_numeric(sheet[column], errors="coerce")
    if values.isna().any():
        missing = sheet.loc[values.isna(), "journey"].tolist()
        raise ValueError(f"{column} missing for journeys {missing}")
    return values.round().astype(int)


def compare(sheet: pd.DataFrame, tolerance: int = TOLERANCE_MINUTES) -> pd.DataFrame:
    """Add both comparisons to the sheet.

    A (engine check): engine_0815_minutes - (planner_arrival - 08:15), with
    `within_tolerance`. B (median vs best case): our_median_minutes -
    planner_minutes.

    Raises:
        ValueError: Some planner or engine values are still missing.
    """
    out = sheet.copy()
    out["planner_minutes"] = _numbers(sheet, "planner_minutes")
    out["our_median_minutes"] = _numbers(sheet, "our_median_minutes")
    out[ENGINE_COLUMN] = _numbers(sheet, ENGINE_COLUMN)
    if sheet["planner_arrival"].isna().any():
        missing = sheet.loc[sheet["planner_arrival"].isna(), "journey"].tolist()
        raise ValueError(f"planner_arrival missing for journeys {missing}")
    out["planner_from_0815"] = sheet["planner_arrival"].map(minutes_after)
    out["engine_difference"] = out[ENGINE_COLUMN] - out["planner_from_0815"]
    out["within_tolerance"] = out["engine_difference"].abs() <= tolerance
    out["median_difference"] = out["our_median_minutes"] - out["planner_minutes"]
    return out


def markdown_table(result: pd.DataFrame) -> str:
    """Render tables A (engine check) and B (median vs best case) as Markdown."""
    ok = int(result["within_tolerance"].sum())
    lines = [
        "**A. Engine check: leaving at 08:15** (r5py, one departure, against the planner's"
        " arrival time minus 08:15)",
        "",
        "| # | From | To | Ours at 08:15 (min) | Planner from 08:15 (min) | Difference | OK |"
        + (" Before D54, walk 3.6 km/h |" if BEFORE_COLUMN in result else ""),
        "|---|---|---|---:|---:|---:|---|" + ("---:|" if BEFORE_COLUMN in result else ""),
    ]
    for r in result.itertuples():
        before = ""
        if BEFORE_COLUMN in result:
            was = int(getattr(r, BEFORE_COLUMN))
            before = f" {was} ({was - r.planner_from_0815:+d}) |"
        lines.append(
            f"| {r.journey} | {r.from_area}, {r.from_address} | {r.to_hub} | "
            f"{getattr(r, ENGINE_COLUMN)} | {r.planner_from_0815} | {r.engine_difference:+d} | "
            f"{'✅' if r.within_tolerance else '❌'} |{before}"
        )
    lines += [
        "",
        f"{ok}/{len(result)} journeys within ±{TOLERANCE_MINUTES} minutes; "
        f"mean absolute difference {result['engine_difference'].abs().mean():.1f} min.",
        "",
        "**B. What the median adds** (our median over 90 departures 07:30-08:59, against the"
        " duration of the planner's first result, which starts when you leave to catch the"
        " right train)",
        "",
        "| # | From | To | Our median (min) | Planner duration (min) | Gap |",
        "|---|---|---|---:|---:|---:|",
    ]
    for r in result.itertuples():
        lines.append(
            f"| {r.journey} | {r.from_area} | {r.to_hub} | {r.our_median_minutes} | "
            f"{r.planner_minutes} | {r.median_difference:+d} |"
        )
    lines += [
        "",
        f"Mean gap {result['median_difference'].mean():+.1f} min: the median includes waiting"
        " for the next service, so it is longer than the best case, most on infrequent lines.",
    ]
    return "\n".join(lines)


def engine_check(day: str = REFERENCE_DAY.isoformat()) -> pd.DataFrame:
    """Route the 10 journeys for ONE departure at 08:15 and store the times.

    Uses the same network inputs as the main run (OSM extract + one-day GTFS
    feed) and the same origins and hubs. Must run where the network fits in
    memory (see commute/README.md).
    """
    from datetime import date as date_type
    from datetime import datetime, timedelta

    import r5py  # late import: r5py reads JVM options (--max-memory) from the command line

    from commute.travel_times import DEFAULT_GTFS, DEFAULT_OSM, load_hubs, load_origins
    from ingestion.config import DATA_DIR

    sheet = pd.read_csv(VALIDATION_CSV, dtype=str)
    codes = {code for code, _, _ in JOURNEYS}
    origins = load_origins(WAREHOUSE_PATH)
    origins = origins[origins["id"].isin(codes)]
    hubs = load_hubs()
    day_feed = DATA_DIR / "interim" / "gtfs" / f"{DEFAULT_GTFS.stem}_{day}.zip"
    network = r5py.TransportNetwork(DEFAULT_OSM, [day_feed])
    hours, minutes = (int(x) for x in PLANNER_DEPARTURE.split(":"))
    departure = datetime.combine(date_type.fromisoformat(day), datetime.min.time()).replace(
        hour=hours, minute=minutes
    )
    matrix = r5py.TravelTimeMatrix(
        network,
        origins=origins,
        destinations=hubs,
        departure=departure,
        departure_time_window=timedelta(minutes=1),  # one departure: 08:15
        percentiles=[50],
        transport_modes=[r5py.TransportMode.TRANSIT, r5py.TransportMode.WALK],
        max_time=timedelta(hours=4),
        speed_walking=WALKING_SPEED_KMH,  # same as the main run (D54)
        snap_to_network=True,
    )
    times = matrix.set_index(["from_id", "to_id"])["travel_time"]
    sheet[ENGINE_COLUMN] = [times.get((code, hub)) for code, hub, _ in JOURNEYS]
    sheet.to_csv(VALIDATION_CSV, index=False, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    return sheet


PROBE_CSV = REPO_ROOT / "commute" / "validation" / "probe.csv"
PROBE_WALKING_SPEEDS_KMH = (3.6, 4.0, 4.8)  # r5py default, then two faster test values
PLATFORM_RADIUS_M = 300


def platforms_near(
    stops: pd.DataFrame, longitude: float, latitude: float, radius_m: float
) -> pd.DataFrame:
    """Return the GTFS platforms (location_type 0 or empty) within `radius_m` of a point.

    Distance is the equirectangular approximation, accurate to well under 1 %
    at this scale (a few hundred metres).
    """
    import numpy as np

    lat = pd.to_numeric(stops["stop_lat"])
    lon = pd.to_numeric(stops["stop_lon"])
    x = np.radians(lon - longitude) * np.cos(np.radians((lat + latitude) / 2))
    y = np.radians(lat - latitude)
    distance = 6_371_000 * np.sqrt(x**2 + y**2)
    is_platform = stops["location_type"].fillna("0").isin(["0", ""])
    return stops[is_platform & (distance <= radius_m)].assign(distance_m=distance)


def journey_points(origins: pd.DataFrame, hubs: pd.DataFrame) -> tuple:
    """Pair each journey's origin ("j1".."j10") with its hub ("h1".."h10").

    r5py routes origin i to destination i when both frames have the same length.
    """
    import geopandas as gpd

    by_code = origins.set_index("id").geometry
    by_hub = hubs.set_index("id").geometry
    ids = [f"j{n}" for n in range(1, len(JOURNEYS) + 1)]
    starts = gpd.GeoDataFrame(
        {"id": ids}, geometry=[by_code[c] for c, _, _ in JOURNEYS], crs="EPSG:4326"
    )
    # destinations get their own ids ("h1".."h10"): with the same ids as the
    # origins, r5py's matrix treated "j1 -> j1" as a zero-length trip
    ends = gpd.GeoDataFrame(
        {"id": [f"h{n}" for n in range(1, len(JOURNEYS) + 1)]},
        geometry=[by_hub[h] for _, h, _ in JOURNEYS],
        crs="EPSG:4326",
    )
    return starts, ends


def diagnose(day: str = REFERENCE_DAY.isoformat()) -> pd.DataFrame:
    """Test the two suspected causes of the engine-check gaps, leaving at 08:15.

    Writes commute/validation/probe.csv, one row per journey:
    - walk_<speed>: travel time to the hub point at each walking speed
      (r5py's default 3.6 km/h, then 4.0 and 4.8 km/h);
    - nearest_platform_3.6: travel time to the fastest-reached GTFS platform
      within PLATFORM_RADIUS_M of the hub point, at 3.6 km/h, to measure the
      walk from the platforms to the hub point itself.
    Diagnostic only: the main matrix is not changed. (r5py's detailed
    itineraries would show each leg, but ran out of a 10-12 GB heap even for
    one journey on the IDF network, 2026-12-04.)
    """
    import zipfile
    from datetime import date as date_type
    from datetime import datetime, timedelta

    import geopandas as gpd
    import r5py  # late import: r5py reads JVM options (--max-memory) from the command line

    from commute.travel_times import DEFAULT_GTFS, DEFAULT_OSM, load_hubs, load_origins
    from ingestion.config import DATA_DIR

    hubs = load_hubs()
    starts, ends = journey_points(load_origins(WAREHOUSE_PATH), hubs)
    day_feed = DATA_DIR / "interim" / "gtfs" / f"{DEFAULT_GTFS.stem}_{day}.zip"
    network = r5py.TransportNetwork(DEFAULT_OSM, [day_feed])
    hours, minutes = (int(x) for x in PLANNER_DEPARTURE.split(":"))
    departure = datetime.combine(date_type.fromisoformat(day), datetime.min.time()).replace(
        hour=hours, minute=minutes
    )
    common = {
        "departure": departure,
        "departure_time_window": timedelta(minutes=1),
        "percentiles": [50],
        "transport_modes": [r5py.TransportMode.TRANSIT, r5py.TransportMode.WALK],
        "max_time": timedelta(hours=4),
        "snap_to_network": True,
    }

    probe = pd.DataFrame({"journey": range(1, len(JOURNEYS) + 1)})
    for speed in PROBE_WALKING_SPEEDS_KMH:
        matrix = r5py.TravelTimeMatrix(network, starts, ends, speed_walking=speed, **common)
        times = matrix.set_index(["from_id", "to_id"])["travel_time"]
        probe[f"walk_{speed}"] = [times.get((f"j{n}", f"h{n}")) for n in probe["journey"]]
        probe.to_csv(PROBE_CSV, index=False, lineterminator="\n")
        logger.info("walking speed %s km/h done", speed)

    with zipfile.ZipFile(day_feed) as zf, zf.open("stops.txt") as fh:
        stops = pd.read_csv(fh, dtype=str)
    hub_xy = hubs.set_index("id").geometry
    platforms = []
    for hub_id in sorted({hub for _, hub, _ in JOURNEYS}):
        near = platforms_near(stops, hub_xy[hub_id].x, hub_xy[hub_id].y, PLATFORM_RADIUS_M)
        platforms.append(near.assign(hub_id=hub_id))
        logger.info("%s: %d platforms within %d m", hub_id, len(near), PLATFORM_RADIUS_M)
    platforms = pd.concat(platforms).reset_index(drop=True)
    targets = gpd.GeoDataFrame(
        {"id": [f"p{i}" for i in platforms.index]},
        geometry=gpd.points_from_xy(
            pd.to_numeric(platforms["stop_lon"]), pd.to_numeric(platforms["stop_lat"])
        ),
        crs="EPSG:4326",
    )
    matrix = r5py.TravelTimeMatrix(network, starts, targets, **common)
    matrix["hub_id"] = platforms["hub_id"].to_numpy()[matrix["to_id"].str[1:].astype(int)]
    best = matrix.groupby(["from_id", "hub_id"])["travel_time"].min()
    probe["nearest_platform_3.6"] = [
        best.get((f"j{n}", hub)) for n, (_, hub, _) in enumerate(JOURNEYS, start=1)
    ]
    probe.to_csv(PROBE_CSV, index=False, lineterminator="\n")
    logger.info("probe written:\n%s", probe)
    return probe


def write_readme_section(table: str, readme: Path = README) -> None:
    """Replace the text between the validation markers of the README."""
    text = readme.read_text(encoding="utf-8")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{table}\n{END}{tail}", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    """Command line: prepare | engine-check | diagnose | report."""
    parser = argparse.ArgumentParser(description="IDFM planner validation")
    parser.add_argument("step", choices=["prepare", "engine-check", "diagnose", "report"])
    args, _unknown = parser.parse_known_args(argv)  # e.g. --max-memory, read by r5py
    if args.step == "prepare":
        sheet = prepare()
        sys.stdout.write(sheet.to_string(index=False) + "\n")
    elif args.step == "engine-check":
        sheet = engine_check()
        sys.stdout.write(
            sheet[["journey", "from_area", "to_hub", ENGINE_COLUMN]].to_string() + "\n"
        )
    elif args.step == "diagnose":
        probe = diagnose()
        sys.stdout.write(probe.to_string() + "\n")
    else:
        result = compare(pd.read_csv(VALIDATION_CSV))
        table = markdown_table(result)
        write_readme_section(table)
        sys.stdout.write(table + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
