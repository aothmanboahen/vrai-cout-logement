"""Dagster orchestration: lineage, commute skip rule, public export."""

import json
import warnings
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from commute.travel_times import write_parquet
from orchestration.assets import (
    RAW_TABLES,
    TRANSFORM_DIR,
    commute_is_up_to_date,
    source_of_raw_table,
)
from orchestration.export import EXPORT_TABLES, export_marts

MANIFEST = TRANSFORM_DIR / "target" / "manifest.json"


@pytest.mark.parametrize(
    ("table", "source"),
    [
        ("dvf_mutations", "dvf"),
        ("bdnb_rel_batiment_groupe_parcelle", "bdnb"),
        ("insee_grid_200m", "insee_grid"),  # not "insee": longest prefix wins
        ("insee_filosofi", "insee"),
        ("admin_express_communes", "admin_express"),
    ],
)
def test_raw_table_maps_to_its_download(table: str, source: str) -> None:
    assert source_of_raw_table(table) == source


def test_every_raw_table_has_a_download() -> None:
    for table in RAW_TABLES:
        source_of_raw_table(table)  # raises if not


def test_unknown_raw_table_is_refused() -> None:
    with pytest.raises(ValueError, match="no download"):
        source_of_raw_table("mystery_table")


def _matrix(path: Path, day: str, speed: float) -> None:
    table = pd.DataFrame({"commune_code": ["94028"], "hub_id": ["chatelet"]})
    write_parquet(table, path, {"reference_day": day, "walking_speed_kmh": str(speed)})


def test_commute_reruns_only_when_day_or_speed_changes(tmp_path: Path) -> None:
    path = tmp_path / "travel_times_2026-12-08.parquet"
    assert not commute_is_up_to_date(path, "2026-12-08", 4.6)  # no file yet
    _matrix(path, "2026-12-08", 4.6)
    assert commute_is_up_to_date(path, "2026-12-08", 4.6)
    assert not commute_is_up_to_date(path, "2027-03-09", 4.6)  # new GTFS day
    assert not commute_is_up_to_date(path, "2026-12-08", 3.6)  # other walking speed


@pytest.fixture
def warehouse(tmp_path: Path) -> Path:
    path = tmp_path / "w.duckdb"
    con = duckdb.connect(str(path))
    con.execute("create schema marts")
    for table in (*EXPORT_TABLES, "fct_sales"):
        con.execute(f"create table marts.{table} as select '94028' as commune_code, 1 as n")
    con.close()
    return path


def test_export_writes_only_aggregated_marts(warehouse: Path, tmp_path: Path) -> None:
    out = tmp_path / "export"
    matrix = tmp_path / "travel_times_2026-12-08.parquet"
    _matrix(matrix, "2026-12-08", 4.6)
    counts = export_marts(warehouse, out, extra_files=(matrix,))

    assert counts == dict.fromkeys(EXPORT_TABLES, 1)
    written = {p.name for p in out.iterdir()}
    assert written == {f"{t}.parquet" for t in EXPORT_TABLES} | {
        "manifest.json",
        matrix.name,  # restored from the Release by the next refresh (D52)
    }
    assert "fct_sales.parquet" not in written  # one row per sale: never published (D58)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["tables"] == counts
    assert manifest["files"] == [matrix.name]
    assert "OpenStreetMap contributors" in manifest["licence_note"]  # ODbL attribution


def test_export_refuses_sale_level_table(warehouse: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="never exported"):
        export_marts(warehouse, tmp_path / "export", tables=("fct_sales",))


@pytest.mark.skipif(not MANIFEST.exists(), reason="run `dbt parse` first (CI does)")
def test_asset_graph_links_the_whole_pipeline() -> None:
    import dagster as dg

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from orchestration.definitions import defs

        graph = defs.resolve_asset_graph()

    def parents(*key: str) -> set[str]:
        return {"/".join(k.path) for k in graph.get(dg.AssetKey(list(key))).parent_keys}

    assert "raw/dvf_mutations" in parents("staging", "stg_dvf__mutations")
    assert parents("commute", "travel_times") == {
        "download/gtfs",
        "download/osm",
        "intermediate/int_commune__population_centre",
    }
    assert "commute/travel_times" in parents("marts", "mart_commute")
    assert parents("ml", "price_model") == {
        "marts/fct_sales",
        "marts/dim_commune",
        "intermediate/int_commune__population_centre",
    }
    assert parents("study", "line14") == {"marts/fct_sales", "download/gtfs"}
    assert parents("export", "parquet") == {f"marts/{t}" for t in EXPORT_TABLES} | {
        "commute/travel_times",
        "ml/price_model",
        "study/line14",
        "assistant/rules_corpus",
    }
    assert parents("assistant", "rules_corpus") == {"download/service_public"}
    # load_raw recreates the warehouse file: seeds must be built after it
    assert {f"raw/{t}" for t in RAW_TABLES} <= parents("reference", "job_hubs")
    assert defs.resolve_job_def("full_pipeline")  # resolves despite dbt -> commute -> dbt


def test_reference_day_is_a_date() -> None:
    from ingestion.download_gtfs import REFERENCE_DAY

    assert isinstance(REFERENCE_DAY, date)
