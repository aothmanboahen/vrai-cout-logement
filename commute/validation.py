"""Check 10 computed travel times against the official IDFM journey planner.

Two steps, because the planner lookups are done by hand on
https://www.iledefrance-mobilites.fr (no API key involved):

1. `uv run python -m commute.validation prepare`
   writes commute/validation/journeys.csv: for each journey, an address near
   the area's origin point (reverse-geocoded with the national address
   service, BAN / IGN Géoplateforme), the hub station, the date and departure
   time to enter in the planner, our median time, and an empty
   `planner_minutes` column.
2. Fill `planner_minutes` with the planner's duration for a departure at
   08:15 on the reference day (or the same weekday of another normal week).
3. `uv run python -m commute.validation report`
   computes the differences and writes the comparison table into
   commute/README.md, between the validation markers.

A difference "within a few minutes" is expected: our figure is the MEDIAN
over 90 departures (07:30-08:59) and includes waiting at the first stop,
while the planner shows one journey for one departure time.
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


def compare(sheet: pd.DataFrame, tolerance: int = TOLERANCE_MINUTES) -> pd.DataFrame:
    """Add the difference (ours - planner) and whether it is within tolerance.

    Raises:
        ValueError: Some planner times are still missing.
    """
    planner = pd.to_numeric(sheet["planner_minutes"], errors="coerce")
    if planner.isna().any():
        missing = sheet.loc[planner.isna(), "journey"].tolist()
        raise ValueError(f"planner_minutes missing for journeys {missing}")
    out = sheet.copy()
    out["planner_minutes"] = planner.astype(int)
    out["difference_minutes"] = out["our_median_minutes"].astype(int) - out["planner_minutes"]
    out["within_tolerance"] = out["difference_minutes"].abs() <= tolerance
    return out


def markdown_table(result: pd.DataFrame) -> str:
    """Render the comparison as a Markdown table plus a one-line summary."""
    lines = [
        "| # | From | To | Ours (median, min) | Planner (min) | Difference | OK |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for r in result.itertuples():
        lines.append(
            f"| {r.journey} | {r.from_area}, {r.from_address} | {r.to_hub} | "
            f"{r.our_median_minutes} | {r.planner_minutes} | {r.difference_minutes:+d} | "
            f"{'✅' if r.within_tolerance else '❌'} |"
        )
    ok = int(result["within_tolerance"].sum())
    lines.append("")
    lines.append(
        f"{ok}/{len(result)} journeys within ±{TOLERANCE_MINUTES} minutes; "
        f"mean absolute difference {result['difference_minutes'].abs().mean():.1f} min."
    )
    return "\n".join(lines)


def write_readme_section(table: str, readme: Path = README) -> None:
    """Replace the text between the validation markers of the README."""
    text = readme.read_text(encoding="utf-8")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{table}\n{END}{tail}", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    """Command line: prepare | report."""
    parser = argparse.ArgumentParser(description="IDFM planner validation")
    parser.add_argument("step", choices=["prepare", "report"])
    args = parser.parse_args(argv)
    if args.step == "prepare":
        sheet = prepare()
        sys.stdout.write(sheet.to_string(index=False) + "\n")
    else:
        result = compare(pd.read_csv(VALIDATION_CSV))
        table = markdown_table(result)
        write_readme_section(table)
        sys.stdout.write(table + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
