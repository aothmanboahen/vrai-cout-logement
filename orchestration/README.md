# orchestration/

Dagster definitions: one lineage graph from the downloads to the public export.

```bash
make orchestrate   # = uv run dagster dev -m orchestration.definitions, UI on http://localhost:3000
```

![Dagster asset graph](../docs/dagster_asset_graph.png)

## The graph

| Group | Assets | What runs |
|---|---|---|
| `ingestion` | `download/<source>` (9) | `ingestion/download_<source>.py`; idempotent, skips files already on disk |
| `raw` | `raw/<table>` (27) | `ingestion/load_raw.py`, which rebuilds the whole DuckDB file at once (one multi-asset) |
| `reference`, `staging`, `intermediate`, `marts` | every dbt seed and model | `dbt build` through dagster-dbt; dbt sources link each model to its `raw/*` asset |
| `commute` | `commute/travel_times` | `commute/travel_times.py` (r5py), **only if** the matrix for the GTFS reference day and walking speed is missing |
| `ml` | `ml/price_model` | `ml/train.py`: the price model, retrained on every run (D74) |
| `study` | `study/line14` | `study/line14.py`: the Line 14 difference-in-differences study (D85) |
| `export` | `export/parquet` | `orchestration/export.py`: the aggregated marts, the commute matrix, the model and the study results to `data/export/` |

The price model (Phase 6) and the Line 14 study (Phase 7) run after dbt and before the export, which publishes their results (D74, D85).

## Choices worth knowing

- **Commute matrix reruns only when the GTFS day changes.** It takes ~12 GB of Java heap and ~30 minutes (D52) and depends on the timetable, not on DVF. The asset reads the Parquet's metadata (`reference_day`, `walking_speed_kmh`) and skips when they match.
- **Seeds come after `raw/*`.** `load_raw` deletes and recreates the DuckDB file; a seed built earlier in the same run would be wiped, so the translator adds that dependency.
- **One step at a time** (`in_process_executor`): DuckDB allows a single writer per file.
- **dbt runs in several steps** (dbt → commute → dbt). Each step only runs the tests whose parents are all inside it (`--indirect-selection cautious`); `refresh.yml` runs a final `dbt test` on the finished warehouse.
- **No schedule in Dagster.** DVF is published about twice a year; the monthly check is in [`.github/workflows/refresh.yml`](../.github/workflows/refresh.yml).
- **What is published** (D58): `dim_commune`, `mart_commune_prices`, `mart_commute`, `mart_true_cost`, `mart_energy_benchmark`, `mart_market_trends` and `travel_times_<day>.parquet`, all per area, plus the price model files and `line14_study.json` (estimates and counts of at least 10 sales). `fct_sales` (one row per sale) is never exported: the DVF licence forbids republishing individual sales.

## GitHub Actions

| Workflow | When | What |
|---|---|---|
| `ci.yml` | every push and PR | ruff; dbt build + pytest on a real sample, Val-de-Marne (94) and DVF 2024 (D57) |
| `docs.yml` | push to `main` touching `transform/` | dbt docs, built on the sample, to GitHub Pages |
| `refresh.yml` | 3rd of each month + manual | if the latest Geo-DVF delivery has no `export-dvf-<date>` Release: full IDF rebuild, then Release |

The sample run and the refresh restore two sources from this repo's Releases, SHA-256 checked (`.github/scripts/restore_unreachable_sources.sh`): the GTFS snapshot `data-gtfs-idfm-2026-12-01`, because the live IDFM feed only covers the next ~30 days and has no archive (D30), and the Insee files `data-insee-2026-12`, because Insee blocks or throttles GitHub's servers (D66).

### refresh.yml in practice

- **Manual run**: *Actions → refresh → Run workflow*. `dry_run` (on by default) builds everything and keeps `data/export` as a workflow artifact without publishing; `force` rebuilds even if the Release exists.
- **Commute matrix**: a GitHub runner cannot recompute it, so each export Release carries `travel_times_<day>.parquet` and the next refresh downloads it from there. The **first** Release must therefore be published from a machine that has `commute/output/`:

  ```bash
  uv run dagster job execute -m orchestration.definitions -j full_pipeline
  gh release create export-dvf-<delivery date> data/export/* --title "..." --notes "..."
  ```

- **Disk**: the full build needs ~26 GB. GitHub guarantees 14 GB, but the runner of the first dry run had 87 GB free; the job stops early if less than 40 GB is free.
