"""Export the public, aggregated marts to Parquet (decision D58).

Only tables aggregated per area leave the warehouse. `fct_sales` (one row per
sale) is never exported: the DVF licence forbids republishing individual
sales. The export is what refresh.yml attaches to a GitHub Release, with the
commute matrix: the next refresh restores it from there, since a GitHub runner
cannot recompute it (D52).
"""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import duckdb

# Aggregated per area (and property type / hub): safe to publish.
EXPORT_TABLES: tuple[str, ...] = (
    "dim_commune",
    "mart_commune_prices",
    "mart_commute",
    "mart_true_cost",
    "mart_energy_benchmark",
    "mart_market_trends",  # per département x quarter (D69)
)
NEVER_EXPORTED: frozenset[str] = frozenset({"fct_sales"})  # one row per sale (DVF licence)


def export_marts(
    warehouse: Path,
    out_dir: Path,
    tables: tuple[str, ...] = EXPORT_TABLES,
    extra_files: tuple[Path, ...] = (),
) -> dict[str, int]:
    """Write each table of schema `marts` to `<out_dir>/<table>.parquet`, plus a manifest.

    Args:
        warehouse: The DuckDB database built by dbt.
        out_dir: Folder for the Parquet files and `manifest.json`.
        tables: Mart tables to export.
        extra_files: Files copied as they are (the commute matrix Parquet).

    Returns:
        Row count per exported table.

    Raises:
        ValueError: A table that must never be published was requested.
    """
    forbidden = sorted(set(tables) & NEVER_EXPORTED)
    if forbidden:
        raise ValueError(f"{forbidden} hold one row per sale and are never exported (D58)")
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    con = duckdb.connect(str(warehouse), read_only=True)
    try:
        for table in tables:
            path = (out_dir / f"{table}.parquet").as_posix()
            con.execute(f"copy (select * from marts.{table}) to '{path}' (format parquet)")
            counts[table] = con.execute(f"select count(*) from marts.{table}").fetchall()[0][0]
    finally:
        con.close()
    for path in extra_files:
        shutil.copy2(path, out_dir / path.name)
    manifest = {
        "exported_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "tables": counts,
        "files": sorted(path.name for path in extra_files),
        "licence_note": (
            "Aggregates derived from DVF (DGFiP, Etalab), ADEME DPE, BDNB, Insee, IGN, IDFM "
            "and Géorisques open data. Individual sales are not included. Travel times use "
            "the IDFM GTFS (Licence Mobilités) and OpenStreetMap data, © OpenStreetMap "
            "contributors, ODbL. The assistant's rules passages come from service-public.gouv.fr "
            "(DILA), Licence Ouverte / Etalab 2.0."
        ),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return counts
