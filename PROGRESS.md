# PROGRESS

Read at the start of every working session (working rule 2).

## Current phase

**Phase 0 — Setup** · started 2026-12-01 (planned 23–24 Nov 2026, so about one week late) · status: **in review**

Next: Phase 1 — Ingestion (planned 23 Nov – 9 Dec 2026).

## Key dates

| Date | Milestone |
|---|---|
| 2027-01-15 | Checkpoint: if Phase 2 is not done, Phase 7 shrinks to a short notebook; launch date holds |
| 2027-02-26 | Public launch |
| 2027-03-12 | AI advisor v1.1 |

## Decisions

| # | Date | Decision | Reason |
|---|---|---|---|
| D1 | 2026-12-01 | Python pinned to **3.12** (`.python-version`, `requires-python = ">=3.12,<3.13"`) | Meets the 3.11+ brief; newest version with reliable Windows wheels for LightGBM, r5py, Dagster. System Python 3.15 is too new for the stack. |
| D2 | 2026-12-01 | **uv** manages Python and dependencies; `[tool.uv] package = false` | One tool for interpreter + lockfile. The repo is a set of pipeline folders, not an installable library. |
| D3 | 2026-12-01 | Exact pins (`==`) for direct dependencies in `pyproject.toml`; `uv.lock` pins the full tree incl. transitive deps | Phase 0 spec asks for pinned versions. Right for an application (not a library): nothing changes unless we upgrade on purpose (`uv add pkg==new`). A pinned `requirements.txt` is exported from the lock for Streamlit Cloud in Phase 9. |
| D4 | 2026-12-01 | Repo at `C:\dev\vrai-cout-logement` (short ASCII path, outside OneDrive-synced Documents) | Spaces/accents/apostrophes in paths break Java, dbt and Makefile quoting; long paths hit Windows' 260-char limit. |
| D5 | 2026-12-01 | **pandas**, not polars | geopandas, statsmodels, SHAP and Streamlit are all pandas-native; one dataframe library keeps the code simple. Heavy lifting happens in DuckDB SQL anyway. |
| D6 | 2026-12-01 | **pydeck**, not folium | Native in Streamlit (`st.pydeck_chart`); folium would need the extra, unlisted `streamlit-folium` dependency. |
| D7 | 2026-12-01 | **pyarrow** as an explicit dependency (approved by user) | Our code reads/writes Parquet through pandas/geopandas; relying on Streamlit to pull it in transitively is fragile. |
| D8 | 2026-12-01 | GNU make on Windows (winget `ezwinports.make`); recipes are **shell-neutral** | Windows make uses `cmd.exe`, CI uses `sh`: recipes only use `uv run`, `echo`, `exit`, and avoid `( ) ' " & \| < >` in echoed text. `make help` is not column-aligned because sh collapses repeated spaces and cmd doesn't. Verified: identical output and 24/24 tests in both shells. |
| D9 | 2026-12-01 | Unbuilt `make` targets **exit 1** with their phase number | `make all` must never report success for a pipeline that didn't run. Tested. |
| D10 | 2026-12-01 | Python tests in `tests/` at repo root; dbt tests live in `transform/` | Conventional pytest layout; each tool keeps its own tests. |
| D11 | 2026-12-01 | `.gitignore` + pre-commit `check-added-large-files` (1 MB) + `detect-private-key` | Two independent layers for rule 4; the ignore rules themselves are tested (`git check-ignore`). |
| D12 | 2026-12-01 | `.gitattributes` forces LF line endings | A CRLF Makefile or shell script fails on Linux CI. |
| D13 | 2026-12-01 | ruff rules E, W, F, I, B, UP, SIM, N, D (Google docstrings), line length 100 | Rule 6: enforces docstrings on public functions and import order automatically. |

## Open questions

- **dagster-webserver**: `dagster dev` (Phase 4 asset-graph screenshot) needs it, and it is not in the approved stack. Ask before Phase 4.
- **dbt-duckdb 1.11.1 with dbt-core 1.12.7**: adapters are no longer version-locked to core, but confirm with `dbt debug` at the start of Phase 2.
- **Install-time network dependency**: dbt-core 1.12 pulls `dbt-core-experimental-parser`, which downloads a wheel from GitHub during install. One install failed on a transient DNS error. CI (Phase 4) should cache uv downloads.
- **Notebook location**: `notebooks/01_eda.ipynb` (Phase 5) per the brief; not in the agreed top-level structure. Confirm when we get there.

## Known limits

- Schedule: Phase 0 started 2026-12-01, about one week behind plan.

## Environment (verified 2026-12-01)

uv 0.13.10 · GNU Make 4.4.1 · Temurin Java 21.0.13 · gh 2.106.0 · Python 3.12.16 (via uv). r5py 1.1.7 starts a Java 21 JVM successfully on Windows.
