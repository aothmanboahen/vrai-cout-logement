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
import sys
from pathlib import Path

import duckdb
import pandas as pd
import requests

from commute.travel_times import HUBS_CSV, OUTPUT_DIR
from ingestion.config import REPO_ROOT, USER_AGENT, WAREHOUSE_PATH
from ingestion.download_gtfs import REFERENCE_DAY

VALIDATION_CSV = REPO_ROOT / "commute" / "validation" / "journeys.csv"
README = REPO_ROOT / "commute" / "README.md"
START, END = "<!-- validation:start -->", "<!-- validation:end -->"
REVERSE_URL = "https://data.geopf.fr/geocodage/reverse"
PLANNER_DEPARTURE = "08:15"
ENGINE_COLUMN = "engine_0815_minutes"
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
        "| # | From | To | Ours at 08:15 (min) | Planner from 08:15 (min) | Difference | OK |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for r in result.itertuples():
        lines.append(
            f"| {r.journey} | {r.from_area}, {r.from_address} | {r.to_hub} | "
            f"{getattr(r, ENGINE_COLUMN)} | {r.planner_from_0815} | {r.engine_difference:+d} | "
            f"{'✅' if r.within_tolerance else '❌'} |"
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
        snap_to_network=True,
    )
    times = matrix.set_index(["from_id", "to_id"])["travel_time"]
    sheet[ENGINE_COLUMN] = [times.get((code, hub)) for code, hub, _ in JOURNEYS]
    sheet.to_csv(VALIDATION_CSV, index=False, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    return sheet


def write_readme_section(table: str, readme: Path = README) -> None:
    """Replace the text between the validation markers of the README."""
    text = readme.read_text(encoding="utf-8")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{table}\n{END}{tail}", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    """Command line: prepare | engine-check | report."""
    parser = argparse.ArgumentParser(description="IDFM planner validation")
    parser.add_argument("step", choices=["prepare", "engine-check", "report"])
    args, _unknown = parser.parse_known_args(argv)  # e.g. --max-memory, read by r5py
    if args.step == "prepare":
        sheet = prepare()
        sys.stdout.write(sheet.to_string(index=False) + "\n")
    elif args.step == "engine-check":
        sheet = engine_check()
        sys.stdout.write(
            sheet[["journey", "from_area", "to_hub", ENGINE_COLUMN]].to_string() + "\n"
        )
    else:
        result = compare(pd.read_csv(VALIDATION_CSV))
        table = markdown_table(result)
        write_readme_section(table)
        sys.stdout.write(table + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
