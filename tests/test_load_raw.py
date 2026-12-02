"""load_raw.py: all-VARCHAR raw tables, lineage, scope filter, per-file counts, PROGRESS.md."""

import gzip
import zipfile
from datetime import datetime
from pathlib import Path

import duckdb
import geopandas as gpd
import pytest

from ingestion.load_raw import (
    COUNTS_END,
    COUNTS_START,
    connect,
    geodataframe_to_raw,
    load_csv,
    utc_now,
    write_row_counts,
)

LOADED_AT = datetime(2026, 12, 1, 21, 0, 0)


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    connection = connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def dvf_files(tmp_path: Path) -> list[Path]:
    raw = tmp_path / "raw" / "dvf"
    raw.mkdir(parents=True)
    a = raw / "full-2024.csv.gz"
    with gzip.open(a, "wt", encoding="utf-8") as fh:
        fh.write("id_mutation,code_commune,code_departement,valeur_fonciere\n")
        fh.write("2024-1,01001,01,150000.5\n")
        fh.write("2024-2,75056,75,450000\n")
        fh.write("2024-3,2A004,2A,90000\n")  # Corsica: letters in the code
    b = raw / "full-2025.csv.gz"
    with gzip.open(b, "wt", encoding="utf-8") as fh:
        # Column order differs between files: matched by name, not position.
        fh.write("code_departement,id_mutation,valeur_fonciere,code_commune\n")
        fh.write("93,2025-1,300000,93001\n")
    return [a, b]


def test_codes_stay_text_with_leading_zeros(con, dvf_files, tmp_path) -> None:
    load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    codes = {r[0] for r in con.execute("SELECT code_commune FROM raw.dvf").fetchall()}
    assert "01001" in codes and "2A004" in codes  # rule 7: never cast to integer


def test_every_column_is_varchar_except_load_time(con, dvf_files, tmp_path) -> None:
    load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    types = dict(con.execute("SELECT column_name, column_type FROM (DESCRIBE raw.dvf)").fetchall())
    assert types.pop("_loaded_at") == "TIMESTAMP"
    assert set(types.values()) == {"VARCHAR"}


def test_lineage_columns(con, dvf_files, tmp_path) -> None:
    load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    rows = con.execute(
        "SELECT DISTINCT _source_file, _loaded_at FROM raw.dvf ORDER BY 1"
    ).fetchall()
    assert rows == [
        ("dvf/full-2024.csv.gz", LOADED_AT),
        ("dvf/full-2025.csv.gz", LOADED_AT),
    ]


def test_columns_matched_by_name_across_files(con, dvf_files, tmp_path) -> None:
    load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    row = con.execute(
        "SELECT code_commune, valeur_fonciere FROM raw.dvf WHERE id_mutation = '2025-1'"
    ).fetchone()
    assert row == ("93001", "300000")


def test_scope_filter_keeps_only_listed_values(con, dvf_files, tmp_path) -> None:
    counts = load_csv(
        con,
        "dvf",
        dvf_files,
        raw_dir=tmp_path / "raw",
        loaded_at=LOADED_AT,
        keep_if_in=("code_departement", ("75", "93")),
    )
    assert counts == {"dvf/full-2024.csv.gz": 1, "dvf/full-2025.csv.gz": 1}
    deps = {r[0] for r in con.execute("SELECT code_departement FROM raw.dvf").fetchall()}
    assert deps == {"75", "93"}


def test_reload_replaces_instead_of_appending(con, dvf_files, tmp_path) -> None:
    first = load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    second = load_csv(con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    assert first == second == {"dvf/full-2024.csv.gz": 3, "dvf/full-2025.csv.gz": 1}
    assert con.execute("SELECT count(*) FROM raw.dvf").fetchone()[0] == 4


def test_table_comment_is_stored(con, dvf_files, tmp_path) -> None:
    load_csv(
        con, "dvf", dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT, comment="it's raw"
    )
    (comment,) = con.execute(
        "SELECT comment FROM duckdb_tables() WHERE schema_name = 'raw' AND table_name = 'dvf'"
    ).fetchone()
    assert comment == "it's raw"


@pytest.mark.parametrize("bad", ["dvf; DROP TABLE x", "Dvf", "1dvf", ""])
def test_unsafe_table_names_are_rejected(con, dvf_files, tmp_path, bad) -> None:
    with pytest.raises(ValueError, match="invalid SQL identifier"):
        load_csv(con, bad, dvf_files, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)


def test_no_files_is_an_error(con, tmp_path) -> None:
    with pytest.raises(ValueError, match="no files"):
        load_csv(con, "empty", [], raw_dir=tmp_path, loaded_at=LOADED_AT)


def _gdf() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"alea": ["Fort", None], "niveau": [3, 1]},
        geometry=gpd.GeoSeries.from_wkt(
            [
                "POLYGON ((650000 6860000, 651000 6860000, 651000 6861000, 650000 6860000))",
                "POINT (652000 6862000)",
            ]
        ),
        crs="EPSG:2154",
    )


def test_geodataframe_to_raw_is_all_text_and_roundtrips_geometry() -> None:
    gdf = _gdf()
    df = geodataframe_to_raw(gdf)

    assert "geometry" not in df.columns
    assert all(str(dtype) == "string" for dtype in df.dtypes)  # numbers too: raw = text
    assert df["niveau"].tolist() == ["3", "1"]
    assert df["alea"].isna().tolist() == [False, True]  # null stays null, not "None"
    assert list(df["_crs"].unique()) == ["EPSG:2154"]
    restored = gpd.GeoSeries.from_wkt(df["geometry_wkt"], crs="EPSG:2154")
    assert restored.geom_equals(gdf.geometry).all()


def test_geo_layers_load_as_varchar(con, tmp_path) -> None:
    from ingestion.load_raw import load_geo_layers

    raw = tmp_path / "raw" / "georisques"
    raw.mkdir(parents=True)
    shp_dir = tmp_path / "shp"
    shp_dir.mkdir()
    _gdf().iloc[[0]].to_file(shp_dir / "ExpoArgile_test.shp")
    archive = raw / "argiles.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for f in shp_dir.iterdir():
            zf.write(f, f.name)

    layers = [(archive, "ExpoArgile_test.shp")]
    counts = load_geo_layers(con, "argiles", layers, raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    assert counts == {"georisques/argiles.zip!ExpoArgile_test.shp": 1}
    described = con.execute("SELECT column_name, column_type FROM (DESCRIBE raw.argiles)")
    types = dict(described.fetchall())
    assert types.pop("_loaded_at") == "TIMESTAMP"
    assert set(types.values()) == {"VARCHAR"}


def test_connect_fresh_deletes_previous_database(tmp_path) -> None:
    db = tmp_path / "dvf.duckdb"
    first = connect(db)
    first.execute("CREATE TABLE raw.leftover AS SELECT 1 AS x")
    first.close()

    second = connect(db, fresh=True)
    tables = second.execute("SELECT table_name FROM duckdb_tables()").fetchall()
    second.close()
    assert tables == []  # rebuilt from scratch: nothing survives from the previous run


def test_row_counts_are_written_then_replaced_in_progress(tmp_path) -> None:
    progress = tmp_path / "PROGRESS.md"
    progress.write_text("# PROGRESS\n\n## Known limits\n\n- none\n", encoding="utf-8")
    old = {"dvf_mutations": {"dvf/a.csv.gz": 1000, "dvf/b.csv.gz": 234}}
    write_row_counts(progress, old, LOADED_AT)
    write_row_counts(progress, {"dvf_mutations": {"dvf/a.csv.gz": 5}}, LOADED_AT)

    text = progress.read_text(encoding="utf-8")
    assert text.count(COUNTS_START) == 1 and text.count(COUNTS_END) == 1
    assert "| `raw.dvf_mutations` | 5 |" in text
    assert "1,234" not in text  # the old block was replaced, not kept
    assert text.startswith("# PROGRESS") and "- none" in text  # the rest is untouched


def test_utc_now_is_naive_and_whole_seconds() -> None:
    now = utc_now()
    assert now.tzinfo is None and now.microsecond == 0


def test_quoted_comma_far_below_the_sniffer_sample(con, tmp_path) -> None:
    # Real case (DVF 2021-S2, 2026-12-02): no quotes in the first 1.27 M lines, so
    # DuckDB's sniffer guessed "no quote char" and a quoted comma split the row.
    raw = tmp_path / "raw" / "dvf"
    raw.mkdir(parents=True)
    path = raw / "late_quote.csv"
    lines = ["id_mutation,adresse_nom_voie,code_commune"]
    lines += [f"2021-{i},RUE DE LA PAIX,75056" for i in range(25_000)]
    lines.append('2021-x,"RUE ANNE, COMTE DE TOURVILLE",49007')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    load_csv(con, "dvf", [path], raw_dir=tmp_path / "raw", loaded_at=LOADED_AT)
    row = con.execute(
        "SELECT adresse_nom_voie, code_commune FROM raw.dvf WHERE id_mutation = '2021-x'"
    ).fetchone()
    assert row == ("RUE ANNE, COMTE DE TOURVILLE", "49007")


def test_plain_geojson_loads_with_relative_source_file(con, tmp_path) -> None:
    from ingestion.load_raw import load_geo_layers

    raw = tmp_path / "raw" / "admin_express"
    raw.mkdir(parents=True)
    path = raw / "communes.geojson"
    _gdf().to_crs("EPSG:4326").to_file(path, driver="GeoJSON")

    counts = load_geo_layers(
        con, "communes", [(path, None)], raw_dir=tmp_path / "raw", loaded_at=LOADED_AT
    )
    assert counts == {"admin_express/communes.geojson": 2}
    (crs,) = con.execute("SELECT DISTINCT _crs FROM raw.communes").fetchone()
    assert crs == "EPSG:4326"
