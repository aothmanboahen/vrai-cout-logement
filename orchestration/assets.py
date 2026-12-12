"""Dagster assets: one lineage graph from the downloads to the public export.

Groups, in pipeline order:
- ingestion : one asset per download script (files under data/raw/);
- raw       : the raw.* DuckDB tables, all rebuilt together by load_raw;
- staging / intermediate / marts / reference : every dbt model and seed
  (dagster-dbt), linked to raw.* through the dbt sources;
- commute   : the r5py travel-time matrix, the dbt source of mart_commute;
- ml        : the price-per-m² model (ml/train.py), retrained on every refresh;
- study     : the Line 14 difference-in-differences study (study/line14.py);
- export    : the aggregated Parquet files, the model and the study results,
              published by refresh.yml.
"""

import json
import os
import subprocess
import sys
from collections.abc import Iterator, Mapping
from importlib import import_module
from pathlib import Path
from typing import Any

import dagster as dg
import pyarrow.parquet as pq
from dagster_dbt import (
    DagsterDbtTranslator,
    DbtCliResource,
    DbtProject,
    dbt_assets,
    get_asset_key_for_model,
)

from assistant.rag import build as rules
from commute.travel_times import OUTPUT_DIR, WALKING_SPEED_KMH
from ingestion.config import DATA_DIR, REPO_ROOT, WAREHOUSE_PATH
from ingestion.download_gtfs import REFERENCE_DAY
from ingestion.download_service_public import latest_archive
from ingestion.load_raw import CSV_TABLES, GEO_TABLES
from ml import train
from orchestration.export import EXPORT_TABLES, export_marts
from study import line14

TRANSFORM_DIR = REPO_ROOT / "transform"
EXPORT_DIR = DATA_DIR / "export"

# Download script per source (module ingestion.download_<source>).
SOURCES: tuple[str, ...] = (
    "dvf",
    "dpe",
    "bdnb",
    "georisques",
    "insee",
    "insee_grid",
    "admin_express",
    "gtfs",
    "osm",
)


def source_of_raw_table(table: str) -> str:
    """Name the download a raw table comes from, from its prefix ("bdnb_parcelle" -> "bdnb").

    Raises:
        ValueError: No download produces this table.
    """
    # longest prefix first, so "insee_grid_200m" maps to insee_grid, not insee
    for source in sorted(SOURCES, key=len, reverse=True):
        if table.startswith(f"{source}_"):
            return source
    raise ValueError(f"no download produces raw table {table}")


def _download_asset(source: str) -> dg.AssetsDefinition:
    @dg.asset(
        key=["download", source],
        group_name="ingestion",
        description=f"Files of ingestion/download_{source}.py under data/raw/ (idempotent).",
        kinds={"python"},
    )
    def _download() -> None:
        import_module(f"ingestion.download_{source}").main()

    return _download


download_assets = [_download_asset(source) for source in SOURCES]

RAW_TABLES: tuple[str, ...] = tuple(t.name for t in (*CSV_TABLES, *GEO_TABLES))


@dg.multi_asset(
    specs=[
        dg.AssetSpec(
            ["raw", table],
            deps=[["download", source_of_raw_table(table)]],
            group_name="raw",
            kinds={"duckdb"},
        )
        for table in RAW_TABLES
    ],
    can_subset=False,  # load_raw rebuilds the whole database at once
)
def raw_tables() -> Iterator[dg.MaterializeResult]:
    """Rebuild data/dvf.duckdb raw.* from data/raw (ingestion/load_raw.py)."""
    counts = import_module("ingestion.load_raw").main()
    for table in RAW_TABLES:
        yield dg.MaterializeResult(
            asset_key=["raw", table], metadata={"rows": sum(counts.get(table, {}).values())}
        )


# dagster-dbt runs dbt from inside transform/, where the relative defaults
# ("data", "commute/output") would point inside transform/: hand dbt absolute paths.
os.environ["VCL_DATA_DIR"] = str(DATA_DIR.resolve())
# same for the commute Parquet that mart_commute reads (var commute_output_dir)
os.environ["VCL_COMMUTE_OUTPUT_DIR"] = OUTPUT_DIR.resolve().as_posix()

dbt_project = DbtProject(project_dir=TRANSFORM_DIR, profiles_dir=TRANSFORM_DIR)
dbt_project.prepare_if_dev()  # `dagster dev` re-parses the project; elsewhere run `dbt parse`


class LayerTranslator(DagsterDbtTranslator):
    """Group dbt models by layer folder (staging, intermediate, marts) and seeds as reference."""

    def get_group_name(self, dbt_resource_props: dict) -> str:  # noqa: D102
        if dbt_resource_props["resource_type"] == "seed":
            return "reference"
        fqn = dbt_resource_props.get("fqn", [])
        return fqn[1] if len(fqn) > 2 else "dbt"

    def get_asset_spec(  # noqa: D102
        self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
    ) -> dg.AssetSpec:
        spec = super().get_asset_spec(manifest, unique_id, project)
        if manifest["nodes"].get(unique_id, {}).get("resource_type") == "seed":
            # load_raw deletes and recreates the whole warehouse file: a seed
            # built before it would be wiped, so seeds come after the raw tables.
            spec = spec.merge_attributes(deps=[["raw", table] for table in RAW_TABLES])
        return spec


@dbt_assets(manifest=dbt_project.manifest_path, dagster_dbt_translator=LayerTranslator())
def dbt_models(context: dg.AssetExecutionContext, dbt: DbtCliResource) -> Iterator:
    """Build and test every dbt model, seed and test (`dbt build`).

    Dagster runs dbt in several steps (dbt -> commute matrix -> dbt), so each
    step only runs the tests whose parents are all in that step ("cautious").
    Tests that span steps (mart_commute vs dim_commune) run in CI's full
    `dbt build` and in refresh.yml's final `dbt test`.
    """
    yield from dbt.cli(["build", "--indirect-selection", "cautious"], context=context).stream()


def commute_is_up_to_date(path: Path, day: str, walking_speed_kmh: float) -> bool:
    """True when the matrix for this GTFS day and walking speed already exists.

    The matrix depends on the timetable day (and walking speed), not on DVF:
    a monthly DVF refresh must not recompute it (brief: rerun only when the
    GTFS date changes).
    """
    if not path.exists():
        return False
    meta = {k.decode(): v.decode() for k, v in (pq.read_metadata(path).metadata or {}).items()}
    return meta.get("reference_day") == day and meta.get("walking_speed_kmh") == str(
        walking_speed_kmh
    )


@dg.asset(
    key=["commute", "travel_times"],
    deps=[
        ["download", "gtfs"],
        ["download", "osm"],
        get_asset_key_for_model([dbt_models], "int_commune__population_centre"),
    ],
    group_name="commute",
    code_version=f"walk{WALKING_SPEED_KMH}",
    kinds={"python", "parquet"},
)
def commute_travel_times(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """Median travel time, every area x 5 hubs (commute/travel_times.py).

    Skipped when the Parquet for the current GTFS reference day already exists.
    The run needs ~12 GB of Java heap (D52): set VCL_COMMUTE_MAX_MEMORY.
    """
    day = REFERENCE_DAY.isoformat()
    path = OUTPUT_DIR / f"travel_times_{day}.parquet"
    if commute_is_up_to_date(path, day, WALKING_SPEED_KMH):
        context.log.info("matrix for %s at %s km/h exists: not recomputed", day, WALKING_SPEED_KMH)
        return dg.MaterializeResult(metadata={"reference_day": day, "recomputed": False})
    command = [sys.executable, "-m", "commute.travel_times", "--day", day]
    if memory := os.environ.get("VCL_COMMUTE_MAX_MEMORY"):
        command.append(f"--max-memory={memory}")
    subprocess.run(command, check=True, cwd=REPO_ROOT)  # own process: r5py starts a JVM
    return dg.MaterializeResult(metadata={"reference_day": day, "recomputed": True})


@dg.asset(
    key=["ml", "price_model"],
    deps=[
        get_asset_key_for_model([dbt_models], model)
        for model in ("fct_sales", "dim_commune", "int_commune__population_centre")
    ],
    group_name="ml",
    kinds={"lightgbm"},
)
def price_model() -> dg.MaterializeResult:
    """Train on 2021-2024, test on 2025, refit on every year for the app (ml/train.py)."""
    meta = train.main(WAREHOUSE_PATH)
    overall = json.loads((train.RESULTS_DIR / "metrics.json").read_text("utf-8"))["errors"][0]
    return dg.MaterializeResult(
        metadata={
            "app_model_sales": meta["sales_used"]["app_model"],
            "test_median_pct_error": round(overall["model_median_pct_error"], 2),
            "baseline_median_pct_error": round(overall["baseline_median_pct_error"], 2),
            "test_range_coverage_pct": round(overall["range_coverage_pct"], 1),
        }
    )


@dg.asset(
    key=["study", "line14"],
    deps=[get_asset_key_for_model([dbt_models], "fct_sales"), ["download", "gtfs"]],
    group_name="study",
    kinds={"statsmodels"},
)
def line14_study() -> dg.MaterializeResult:
    """Line 14 opening effect: difference-in-differences, event study, placebos."""
    result = line14.main(WAREHOUSE_PATH)
    main, placebos = result["main"], result["placebos"]
    return dg.MaterializeResult(
        metadata={
            "effect_pct": round(main["effect_pct"], 2),
            "ci95_pct": str([round(b, 2) if b is not None else None for b in main["ci95_pct"]]),
            "p_value": round(main["p_value"], 3),
            "placebo_fake_opening_p": round(placebos["fake_opening_2022"]["p_value"], 3),
            "placebo_fake_ring_p": round(placebos["fake_ring_3_4km"]["p_value"], 3),
            "sales": main["sales"],
        }
    )


# Not in SOURCES: the assistant's corpus feeds no raw table (Phase 8, D95)
download_service_public = _download_asset("service_public")


@dg.asset(
    key=["assistant", "rules_corpus"],
    deps=[["download", "service_public"]],
    group_name="assistant",
    kinds={"python"},
)
def rules_corpus() -> dg.MaterializeResult:
    """Official passages + embeddings for explain_rules (assistant/rag/build.py).

    Needs VOYAGE_API_KEY (a GitHub secret in refresh.yml). Without it the step is
    skipped and the export simply has no passages: the assistant stays off (D104).
    """
    key = os.environ.get("VOYAGE_API_KEY")
    if not key:
        return dg.MaterializeResult(metadata={"skipped": "VOYAGE_API_KEY is not set"})
    meta = rules.build(latest_archive(), key)
    return dg.MaterializeResult(
        metadata={
            "passages": meta["passages"],
            "guides": len(meta["fiches"]),
            "fetched_at_utc": meta["fetched_at_utc"],
            "embedding_tokens": meta["embedding_tokens"],
        }
    )


@dg.asset(
    key=["export", "parquet"],
    deps=[
        *(get_asset_key_for_model([dbt_models], table) for table in EXPORT_TABLES),
        ["commute", "travel_times"],
        ["ml", "price_model"],
        ["study", "line14"],
        ["assistant", "rules_corpus"],
    ],
    group_name="export",
    kinds={"parquet"},
)
def export_parquet() -> dg.MaterializeResult:
    """Aggregated marts, commute matrix, price model, study, rules corpus (D58, D74, D85, D95)."""
    matrix = OUTPUT_DIR / f"travel_times_{REFERENCE_DAY.isoformat()}.parquet"
    corpus = tuple(p for p in rules.published_files() if p.exists())  # optional (D104)
    extra = (matrix, *train.published_files(), *line14.published_files(), *corpus)
    counts = export_marts(WAREHOUSE_PATH, EXPORT_DIR, extra_files=extra)
    return dg.MaterializeResult(metadata={f"rows_{t}": n for t, n in counts.items()})
