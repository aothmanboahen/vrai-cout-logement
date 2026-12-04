# Le vrai coût d'un logement: one entry point for every pipeline step.
#
# Portability: on Windows, GNU make runs recipes with cmd.exe; on Linux/macOS
# (and GitHub Actions) with sh. Recipes therefore use only commands that behave
# the same in both (`uv run ...`, `echo`, `exit`) and echo text without the
# characters the two shells treat differently: ( ) ' " & | < >
# Help text is not column-aligned on purpose: sh's echo collapses repeated
# spaces while cmd's keeps them, so alignment would differ between the two.
#
# Targets for phases not built yet fail loudly (exit 1) instead of silently
# succeeding, so `make all` can never pretend the pipeline ran.

UV ?= uv

.DEFAULT_GOAL := help
.PHONY: help ingest transform commute orchestrate train study app test all

help:
	@echo vrai-cout-logement - available commands:
	@echo make help - Show this list
	@echo make ingest - Download the open datasets and rebuild data/dvf.duckdb raw tables [Phase 1]
	@echo make transform - Build and test the dbt models: staging, intermediate, marts [Phase 2]
	@echo make commute - Compute public-transport travel times to the 5 job hubs [Phase 3]
	@echo make orchestrate - Open the Dagster UI: asset graph, runs, partial reruns [Phase 4]
	@echo make train - Train and evaluate the price-per-m2 model [Phase 6]
	@echo make study - Run the Line 14 difference-in-differences study [Phase 7]
	@echo make app - Launch the Streamlit app locally [Phase 5]
	@echo make test - Lint with ruff and run the Python tests with pytest
	@echo make all - Run the full pipeline: ingest, transform, commute, train, study

ingest:
	$(UV) run python -m ingestion.download_dvf
	$(UV) run python -m ingestion.download_insee
	$(UV) run python -m ingestion.download_georisques
	$(UV) run python -m ingestion.download_bdnb
	$(UV) run python -m ingestion.download_gtfs
	$(UV) run python -m ingestion.download_osm
	$(UV) run python -m ingestion.download_dpe
	$(UV) run python -m ingestion.download_admin_express
	$(UV) run python -m ingestion.download_insee_grid
	$(UV) run python -m ingestion.load_raw

transform:
	$(UV) run dbt deps --project-dir transform --profiles-dir transform
	$(UV) run dbt build --project-dir transform --profiles-dir transform
	$(UV) run dbt docs generate --project-dir transform --profiles-dir transform

commute:
	$(UV) run python -m commute.travel_times
	$(UV) run dbt build --project-dir transform --profiles-dir transform --select mart_commute+

orchestrate:
	$(UV) run dagster dev -m orchestration.definitions

train:
	@echo make train: not implemented yet, see Phase 6 && exit 1

study:
	@echo make study: not implemented yet, see Phase 7 && exit 1

app:
	$(UV) run streamlit run app/main.py --server.address localhost --server.headless true

test:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run pytest

# Full pipeline in dependency order. `app` is excluded: it is a server, not a step.
all: ingest transform commute train study
