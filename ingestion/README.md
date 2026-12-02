# ingestion/

Phase 1: download the open datasets and load them **untouched** into DuckDB.

| Script | Saves to | Source |
|---|---|---|
| `download_dvf.py` | `data/raw/dvf/` | Geo-DVF national yearly files, Jul 2021 – Jun 2026 |
| `download_dpe.py` | `data/raw/dpe/` | ADEME DPE API, one CSV per IDF département |
| `download_bdnb.py` | `data/raw/bdnb/` | BDNB per-département zips (9 tables extracted) |
| `download_georisques.py` | `data/raw/georisques/` | Clay exposure map, TRI flood maps |
| `download_insee.py` | `data/raw/insee/` | COG 2026, Filosofi 2023, census 2023 housing |
| `download_gtfs.py` | `data/raw/gtfs/` | IDFM GTFS snapshot + reference-day check |
| `download_osm.py` | `data/raw/osm/` | Geofabrik Île-de-France .osm.pbf |
| `load_raw.py` | `data/dvf.duckdb`, schema `raw` | Rebuilt from scratch; all columns VARCHAR + `_source_file`, `_loaded_at` (UTC); row counts per file logged and written to PROGRESS.md |

Shared helpers: `fetch.py` (idempotent, verified, resumable downloads and the `data/raw/_manifest.json` provenance file), `archive.py` (safe zip extraction), `config.py` (paths, scope).

Every download script skips files already on disk, so re-running is cheap. Run everything with `make ingest`, or one script with `uv run python -m ingestion.download_dvf`. Sources and their quirks: [docs/sources.md](../docs/sources.md).
