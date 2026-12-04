"""Load every downloaded file into DuckDB (data/dvf.duckdb), schema `raw`, from scratch.

Principles (they make Phase 2 simpler and safer):
- **Raw means untouched, all VARCHAR.** Type inference would turn commune
  "01001" into the integer 1001, or guess a type from the first rows and fail
  later; casting is explicit, in dbt staging. Geometries are stored as WKT text.
  The only change allowed is a documented scope filter (rows outside IDF dropped).
- **Lineage on every row.** `_source_file` (path relative to data/raw, with
  `!member` for files inside zips) and `_loaded_at` (UTC, rule 7).
- **Rebuilt from scratch.** The database file is deleted and recreated, so its
  content depends only on the files in data/raw, never on a previous run.
- **Counted.** Row counts per file are logged and written to PROGRESS.md.

Run: `uv run python -m ingestion.load_raw` (after the download_* scripts).
"""

import logging
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd

from ingestion import download_bdnb, download_gtfs
from ingestion.config import (
    IDF_BBOX_L93,
    IDF_DEPARTEMENTS,
    PROGRESS_PATH,
    RAW_DIR,
    SCOPE_DEPARTEMENTS,
    WAREHOUSE_PATH,
)
from ingestion.fetch import setup_logging

logger = logging.getLogger(__name__)

RAW_SCHEMA = "raw"
_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
COUNTS_START = "<!-- raw-row-counts:start -->"
COUNTS_END = "<!-- raw-row-counts:end -->"


# --- What to load ---------------------------------------------------------------


@dataclass(frozen=True)
class CsvTable:
    """A raw table built from CSV files matching a glob under data/raw."""

    name: str
    pattern: str
    comment: str
    keep_if_in: tuple[str, tuple[str, ...]] | None = None


@dataclass(frozen=True)
class GeoTable:
    """A raw table built from vector files under data/raw.

    `pattern` matches either zips (then `layer_contains` selects the .shp
    members inside each zip) or plain vector files such as GeoJSON
    (`layer_contains` is None).
    """

    name: str
    pattern: str
    layer_contains: str | None
    comment: str
    bbox: tuple[float, float, float, float] | None = None


_MELODI_FILOSOFI = "insee/extracted/DS_FILOSOFI_CC_2023_CSV_FR"
_MELODI_RP = "insee/extracted/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR"

CSV_TABLES: tuple[CsvTable, ...] = (
    CsvTable(
        "dvf_mutations",
        "dvf/*.csv.gz",
        "Geo-DVF (Etalab, Oct 2026 delivery), Jul 2021-Jun 2026. Scope filter: "
        "code_departement in the 8 IDF départements. Otherwise untouched.",
        keep_if_in=("code_departement", SCOPE_DEPARTEMENTS),
    ),
    CsvTable(
        "dpe_logements",
        "dpe/*.csv",
        "ADEME DPE logements existants (API), 8 IDF départements; column projection, untouched.",
    ),
    *(
        CsvTable(
            f"bdnb_{table}",
            f"bdnb/extracted/dep*/{table}.csv",
            f"BDNB (CSTB) millésime {download_bdnb.MILLESIME}, {table}, 8 IDF départements.",
        )
        for table in download_bdnb.TABLES
    ),
    CsvTable("insee_cog_communes", "insee/v_commune_2026.csv", "Insee COG 2026 communes (France)."),
    CsvTable(
        "insee_grid_200m",
        "insee_grid/extracted/carreaux_200m_met.csv",
        "Insee Filosofi 2021 200 m grid, mainland France: residents per inhabited cell.",
    ),
    CsvTable(
        "insee_filosofi",
        f"{_MELODI_FILOSOFI}/*_data.csv",
        "Insee Filosofi 2023 (DS_FILOSOFI_CC), all geographies.",
    ),
    CsvTable(
        "insee_filosofi_metadata",
        f"{_MELODI_FILOSOFI}/*_metadata.csv",
        "Insee Filosofi 2023 code labels.",
    ),
    CsvTable(
        "insee_rp_logement",
        f"{_MELODI_RP}/*_data.csv",
        "Insee census 2023 housing (DS_RP_TD_LOGEMENT_CARACT_PRINC), all geographies.",
    ),
    CsvTable(
        "insee_rp_logement_metadata", f"{_MELODI_RP}/*_metadata.csv", "Insee census code labels."
    ),
    *(
        CsvTable(
            f"gtfs_{name.removesuffix('.txt')}",
            f"gtfs/extracted/{name}",
            f"IDFM GTFS snapshot (2026-12-01), {name}.",
        )
        for name in download_gtfs.TABLES
    ),
)

GEO_TABLES: tuple[GeoTable, ...] = (
    GeoTable(
        "georisques_argiles",
        "georisques/AleaRG_Fxx_L93.zip",
        "ExpoArgile",
        "Géorisques clay shrink-swell exposure, features intersecting an IDF bounding box.",
        bbox=IDF_BBOX_L93,
    ),
    GeoTable(
        "georisques_tri",
        "georisques/tri_2020_sig_di_*.zip",
        "_inondable_",
        "Géorisques TRI 2020 flood-prone areas (scenarios 01_01for high, 01_02moy medium, "
        "01_04fai low probability), per IDF département zip; overlapping TRIs repeat.",
    ),
    GeoTable(
        "admin_express_communes",
        "admin_express/communes_idf_2026.geojson",
        None,
        "IGN ADMIN EXPRESS COG 2026 communes, 8 IDF départements (WFS, WGS-84).",
    ),
    GeoTable(
        "admin_express_arrondissements",
        "admin_express/arrondissements_paris_2026.geojson",
        None,
        "IGN ADMIN EXPRESS COG 2026 Paris municipal arrondissements (WFS, WGS-84).",
    ),
)

EXPECTED_TABLES: tuple[str, ...] = tuple(t.name for t in (*CSV_TABLES, *GEO_TABLES))


# --- How to load ----------------------------------------------------------------


def utc_now() -> datetime:
    """Return the current UTC time as a naive datetime (DuckDB TIMESTAMP, UTC by convention)."""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _check_identifier(name: str) -> str:
    """Guard against SQL injection through table names built in f-strings."""
    if not _IDENTIFIER.match(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return name


def connect(warehouse_path: Path | str, *, fresh: bool = False) -> duckdb.DuckDBPyConnection:
    """Open the database and ensure the raw schema exists.

    Args:
        warehouse_path: DuckDB file, or ":memory:".
        fresh: Delete the file (and its WAL) first, to rebuild from scratch.
    """
    if str(warehouse_path) != ":memory:":
        path = Path(warehouse_path)
        if fresh:
            path.unlink(missing_ok=True)
            path.with_name(path.name + ".wal").unlink(missing_ok=True)
        path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse_path))
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {RAW_SCHEMA}")
    return con


def _comment(con: duckdb.DuckDBPyConnection, table: str, text: str) -> None:
    con.execute(f"COMMENT ON TABLE {RAW_SCHEMA}.{table} IS '{text.replace(chr(39), chr(39) * 2)}'")


def counts_by_file(con: duckdb.DuckDBPyConnection, table: str) -> dict[str, int]:
    """Return {_source_file: row count} for a raw table, sorted by file."""
    rows = con.execute(
        f"SELECT _source_file, count(*) FROM {RAW_SCHEMA}.{_check_identifier(table)} "
        "GROUP BY 1 ORDER BY 1"
    ).fetchall()
    return dict(rows)


def _log_counts(table: str, counts: dict[str, int]) -> None:
    for source_file, rows in counts.items():
        logger.info("raw.%s <- %s: %d rows", table, source_file, rows)
    logger.info("raw.%s: %d rows in total", table, sum(counts.values()))


def load_csv(
    con: duckdb.DuckDBPyConnection,
    table: str,
    files: Sequence[Path],
    *,
    raw_dir: Path,
    loaded_at: datetime,
    keep_if_in: tuple[str, Sequence[str]] | None = None,
    comment: str = "",
) -> dict[str, int]:
    """Load CSV files (optionally gzipped) into `raw.<table>`, every column VARCHAR.

    Args:
        con: Database connection.
        table: Target table name in the raw schema.
        files: CSV files; columns are matched by name across files.
        raw_dir: Raw data root; `_source_file` is stored relative to it.
        loaded_at: Load timestamp (naive UTC) written to `_loaded_at`.
        keep_if_in: Optional scope filter (column, allowed values).
        comment: Table description stored in the DuckDB catalog.

    Returns:
        Row counts per source file.
    """
    _check_identifier(table)
    if not files:
        raise ValueError(f"no files to load into {table}")
    paths = [Path(f).resolve().as_posix() for f in files]
    prefix = raw_dir.resolve().as_posix().rstrip("/") + "/"

    # Values travel as bound parameters ($1..$4); only validated identifiers go in the f-string.
    where, params = "", [paths, prefix, loaded_at]
    if keep_if_in is not None:
        column, values = keep_if_in
        where = f'WHERE "{_check_identifier(column)}" IN (SELECT unnest($4::VARCHAR[]))'
        params.append(list(values))

    # Quoting is declared, not sniffed: DuckDB samples the first rows, and in
    # DVF 2021-S2 the first quoted field ("RUE ANNE, COMTE DE TOURVILLE") is on
    # line 1,274,086. The sniffer concluded "no quote character" and the comma
    # inside the quotes split the row. Every source here uses RFC 4180 quotes.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {RAW_SCHEMA}.{table} AS
        SELECT * EXCLUDE (filename),
               replace(replace(filename, '\\', '/'), $2, '') AS _source_file,
               $3::TIMESTAMP AS _loaded_at
        FROM read_csv($1, all_varchar = true, header = true, filename = true,
                      union_by_name = true, quote = '"', escape = '"')
        {where}
        """,
        params,
    )
    if comment:
        _comment(con, table, comment)
    counts = counts_by_file(con, table)
    _log_counts(table, counts)
    return counts


def geodataframe_to_raw(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """Turn a GeoDataFrame into an all-text DataFrame: attributes as str, geometry as WKT.

    Nulls stay null (not the string "None"). The CRS goes to `_crs`; nothing is
    reprojected. WKT is verbose but readable and standard; dbt rebuilds
    geometries with DuckDB spatial's ST_GeomFromText.
    """
    crs = gdf.crs.to_string() if gdf.crs is not None else None
    df = pd.DataFrame(gdf.drop(columns=gdf.geometry.name))
    df = df.astype("string")
    df["geometry_wkt"] = gdf.geometry.to_wkt().astype("string")
    df["_crs"] = crs
    df["_crs"] = df["_crs"].astype("string")
    return df


def shp_members(zip_path: Path, contains: str) -> list[str]:
    """Return .shp members of a zip whose base name contains `contains`."""
    with zipfile.ZipFile(zip_path) as zf:
        return sorted(n for n in zf.namelist() if n.endswith(".shp") and contains in Path(n).name)


def load_geo_layers(
    con: duckdb.DuckDBPyConnection,
    table: str,
    layers: Sequence[tuple[Path, str | None]],
    *,
    raw_dir: Path,
    loaded_at: datetime,
    bbox: tuple[float, float, float, float] | None = None,
    comment: str = "",
) -> dict[str, int]:
    """Read vector layers (zipped shapefiles or plain files) into `raw.<table>`, all VARCHAR.

    Args:
        con: Database connection.
        table: Target table name in the raw schema.
        layers: (path, member) pairs: member is the .shp inside a zip, or None
            when the path is itself a vector file (e.g. GeoJSON).
        raw_dir: Raw data root; `_source_file` is stored relative to it.
        loaded_at: Load timestamp (naive UTC) written to `_loaded_at`.
        bbox: Optional (xmin, ymin, xmax, ymax) in the layer's CRS: only
            features intersecting it are read (a spatial scope filter).
        comment: Table description stored in the DuckDB catalog.

    Returns:
        Row counts per source file (`zip!member` or the file path).
    """
    _check_identifier(table)
    if not layers:
        raise ValueError(f"no layers to load into {table}")
    frames = []
    for path, member in layers:
        resolved = Path(path).resolve()
        relative = resolved.relative_to(raw_dir.resolve()).as_posix()
        if member is None:
            gdf = gpd.read_file(resolved, bbox=bbox)
            source_file = relative
        else:
            gdf = gpd.read_file(f"/vsizip/{resolved.as_posix()}/{member}", bbox=bbox)
            source_file = f"{relative}!{member}"
        df = geodataframe_to_raw(gdf)
        df["_source_file"] = source_file
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    combined["_loaded_at"] = loaded_at

    con.register("_geo_frame", combined)
    try:
        con.execute(f"CREATE OR REPLACE TABLE {RAW_SCHEMA}.{table} AS SELECT * FROM _geo_frame")
    finally:
        con.unregister("_geo_frame")
    if comment:
        _comment(con, table, comment)
    counts = counts_by_file(con, table)
    _log_counts(table, counts)
    return counts


def _glob(raw_dir: Path, pattern: str) -> list[Path]:
    files = sorted(raw_dir.glob(pattern))
    if not files:
        raise FileNotFoundError(
            f"no file matches data/raw/{pattern}: run the download scripts first (make ingest)"
        )
    return files


def write_row_counts(
    progress_path: Path, counts: dict[str, dict[str, int]], loaded_at: datetime
) -> None:
    """Write the per-file row counts into PROGRESS.md, between the count markers.

    The section is replaced on every run (appended at the end the first time),
    so PROGRESS.md always shows the counts of the last load.
    """
    lines = [
        COUNTS_START,
        f"Last `make ingest`: {loaded_at.isoformat()} UTC. Database: `data/dvf.duckdb`.",
        "",
        "| Table | Rows | Rows per file |",
        "|---|---:|---|",
    ]
    for table, per_file in counts.items():
        detail = "<br>".join(f"`{f}`: {n:,}" for f, n in per_file.items())
        lines.append(f"| `raw.{table}` | {sum(per_file.values()):,} | {detail} |")
    lines.append(COUNTS_END)
    block = "\n".join(lines)

    text = progress_path.read_text(encoding="utf-8")
    if COUNTS_START in text and COUNTS_END in text:
        head, rest = text.split(COUNTS_START, 1)
        _, tail = rest.split(COUNTS_END, 1)
        text = head + block + tail
    else:
        text = text.rstrip("\n") + "\n\n## Raw row counts\n\n" + block + "\n"
    progress_path.write_text(text, encoding="utf-8", newline="\n")


def load_all(
    con: duckdb.DuckDBPyConnection, raw_dir: Path, loaded_at: datetime
) -> dict[str, dict[str, int]]:
    """Load every table of CSV_TABLES and GEO_TABLES; return counts per table and file."""
    counts: dict[str, dict[str, int]] = {}
    for spec in CSV_TABLES:
        counts[spec.name] = load_csv(
            con,
            spec.name,
            _glob(raw_dir, spec.pattern),
            raw_dir=raw_dir,
            loaded_at=loaded_at,
            keep_if_in=spec.keep_if_in,
            comment=spec.comment,
        )
    for spec in GEO_TABLES:
        files = _glob(raw_dir, spec.pattern)
        if spec.layer_contains is None:
            layers: list[tuple[Path, str | None]] = [(f, None) for f in files]
        else:
            layers = [(z, m) for z in files for m in shp_members(z, spec.layer_contains)]
        counts[spec.name] = load_geo_layers(
            con,
            spec.name,
            layers,
            raw_dir=raw_dir,
            loaded_at=loaded_at,
            bbox=spec.bbox,
            comment=spec.comment,
        )
    return counts


def main() -> dict[str, dict[str, int]]:
    """Rebuild data/dvf.duckdb from the files in data/raw and record the row counts.

    Returns:
        Row counts per raw table and source file (also shown by Dagster).
    """
    setup_logging()
    loaded_at = utc_now()
    con = connect(WAREHOUSE_PATH, fresh=True)
    try:
        counts = load_all(con, RAW_DIR, loaded_at)
    finally:
        con.close()
    if SCOPE_DEPARTEMENTS == IDF_DEPARTEMENTS:
        write_row_counts(PROGRESS_PATH, counts, loaded_at)
    else:  # a sample run (CI) must not overwrite the full-scope counts in PROGRESS.md
        logger.info("sample run on %s: PROGRESS.md row counts left unchanged", SCOPE_DEPARTEMENTS)
    logger.info("DVF total: %d rows in raw.dvf_mutations", sum(counts["dvf_mutations"].values()))
    return counts


if __name__ == "__main__":
    main()
