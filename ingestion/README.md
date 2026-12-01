# ingestion/

Python scripts that download the seven open datasets (Geo-DVF, Insee Filosofi, Insee COG + census housing, ADEME DPE, BDNB, Géorisques, IDFM GTFS + OpenStreetMap) into `data/raw/` and load them **untouched** into DuckDB as `raw.*` tables, with `_source_file` and `_loaded_at` lineage columns. No cleaning happens here: that is dbt's job.

Built in Phase 1. Run with `make ingest`.
