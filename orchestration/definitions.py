"""Dagster entry point: `uv run dagster dev -m orchestration.definitions`.

No schedule here on purpose: DVF is published about twice a year, so a daily
run would rebuild the same data. The monthly check lives in
.github/workflows/refresh.yml (see the README).
"""

import dagster as dg
from dagster_dbt import DbtCliResource

from orchestration.assets import (
    commute_travel_times,
    dbt_models,
    dbt_project,
    download_assets,
    download_service_public,
    export_parquet,
    line14_study,
    price_model,
    raw_tables,
    rules_corpus,
)

full_pipeline = dg.define_asset_job(
    "full_pipeline",
    selection=dg.AssetSelection.all(),
    description=(
        "Downloads, raw tables, dbt, commute matrix (skipped if current), price model, "
        "Line 14 study, assistant rules corpus, export."
    ),
    # one step at a time: DuckDB allows a single writer per database file
    executor_def=dg.in_process_executor,
)

defs = dg.Definitions(
    assets=[
        *download_assets,
        raw_tables,
        dbt_models,
        commute_travel_times,
        price_model,
        line14_study,
        download_service_public,
        rules_corpus,
        export_parquet,
    ],
    jobs=[full_pipeline],
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
