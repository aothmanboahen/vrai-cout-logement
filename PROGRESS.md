# PROGRESS

Read at the start of every working session (working rule 2).

## Current phase

**Phase 5 — The app** · started 2026-12-04 (planned 18–31 Jan 2027) · status: **in progress**

Phase 0 to Phase 4: done (Phase 4 accepted 2026-12-04).

### Phase 5 progress

- `mart_market_trends` (D69) built and tested (360 rows, all cells ≥ 10 sales, reconciles with `fct_sales`); added to the export.
- App (`app/`): 4 pages run locally on the export (`VCL_APP_DATA_DIR=data/export`), FR/EN; page 1 reproduces `mart_true_cost` exactly (test). EDA notebook `notebooks/01_eda.ipynb` (3 findings, recomputed live on page 2).
- Pushed with the user's OK (CI and docs green on `e035109`), then a **real `refresh.yml` run** (user, 2026-12-04, run 47413293699, green): `export-dvf-2026-10-20` now holds `mart_market_trends` (360 rows, 20 quarters, smallest cell 19 sales) and no DECIMAL column in any file (D72); D65 holds (1,224 small commune cells, none with its own median or quartiles); counts match the manifest.
- App checked **reading the GitHub Release** (no `VCL_APP_DATA_DIR`): pages 1 and 2 render, sidebar names the Release. Fixed on the way: English chart axes said "2021 T3" instead of "2021 Q3" (test added).
- Done-when check left to the user: a non-technical person explains page 1.

### Phase 5 brief (user, 2026-12-04)

Streamlit, FR/EN toggle, data loaded from the latest GitHub Release Parquet with st.cache_data. Page 1 "Où puis-je vraiment acheter ?": inputs salary, deposit, rate, job hub, size, max commute; map coloured by true 10-year cost; top-10 communes with a stacked cost-breakdown bar and risk flags; "How is this calculated?" expander listing every assumption. Page 2 "Le marché": median price/m2 over time by département, sales volume, flats vs houses, 3 headline findings from an EDA notebook. Page 3 "Estimer un bien": estimate with range + SHAP explanation (Phase 6). Page 4 "L'effet métro": Phase 7 results. **Done when:** all 4 pages run locally; a non-technical person can explain page 1.

### Phase 4 results

- Dagster graph (`orchestration/`): 9 downloads, 27 raw tables, every dbt seed/model, commute matrix (skipped when current), export. Sample run (94, 2024) green: 67 assets, export `mart_commute` 235 rows.
- `ci.yml` green (first run ~15 min; ~2.5 min with the raw cache). dbt docs live at https://aothmanboahen.github.io/vrai-cout-logement/ (37 models, 114 tests).
- First export Release `export-dvf-2026-10-20` (D58, D60, after removing the small-sample leak D65). Insee mirror Release `data-insee-2026-12` (D66).
- `refresh.yml` dry run on full IDF: **green in 1 h 21 min** (6 h limit); ~25 GB used, 62 GB left; final `dbt test` 114/114; nothing published. Its export matches the Release except: floating-point noise (~1e-11), 9,005 newer DPEs from the live ADEME API, and 2 boundary sales (fixed, D67).
- Dagster asset graph: `docs/dagster_asset_graph.png`.
- **Real refresh run (user, 2026-12-04)**: `force` on, `dry_run` off, green in 43 min; the workflow itself replaced the 7 files of `export-dvf-2026-10-20` (publish path proven). Checked after download: same row counts, D67 applied (94017: 639, 94034: 429 flats), no small-sample leak, commute matrix identical. Not yet proven: the monthly cron (first 2027-01-03) and a genuinely new delivery (~April 2027).

### Phase 4 brief (user, 2026-12-04)

Dagster assets for raw sources, all dbt models (dagster-dbt), commute matrix (reruns only when the GTFS date changes), model training, study, Parquet export. GitHub Actions: ci.yml (ruff, pytest, dbt build on a one-département one-year sample), refresh.yml (monthly + manual: if a new DVF release exists, rebuild, retrain, publish Parquet to a GitHub Release), docs.yml (dbt docs to GitHub Pages). DVF updates about twice a year: no daily runs, explained in the README. **Done when:** green CI badge; public dbt docs link; Dagster asset graph screenshot in docs/.

### Phase 3 results

- Every area has, for each of the 5 hubs, a median time (6,116 pairs) or the status `over_max_time` (309 pairs, 106 villages, 0.4% of the population): D51.
- Planner check at 08:15: **8/10 within ±5 min** (mean |diff| 5.4 min) after setting the walking speed from a cited source (D53, D54); the two misses are faster than the planner's first result.

### Phase 3 brief (user, 2026-12-02)

r5py network from GTFS + OSM; origins = population-weighted centre of each commune (Insee 200 m grid); destinations = 5 hubs (Châtelet, La Défense, Paris-Saclay, Marne-la-Vallée, Roissy-CDG); normal Tuesday, departures every minute 07:30–09:00, median; Parquet in commute/output/ + dbt source for mart_commute; 10 journeys checked by hand against the IDFM planner, table in the README; GTFS date as a parameter. **Done when:** every commune has times to all 5 hubs; the 10 checks are within a few minutes.

### Phase 2 results

- **`dbt build` green:** 117/117 (models + tests). Docs: 33 models, 377 columns, all described (`dbt docs generate`).
- **Why rows drop, in one sentence:** DVF has one row per lot or parcel, so we first collapse the 2,410,074 rows into 993,175 transactions, keep the 647,508 ordinary sales of exactly one flat or house, then remove 20,717 with implausible surfaces or price-per-m² outliers, leaving **626,791 sales in `fct_sales`** (626,789 before D67) (`marts.audit_row_funnel`).
- **DPE match rate: 58.4%** (57.6% exact, 0.8% building-level, 41.6% none → estimated). By sale year: 8.7% (2021), 48.8% (2022), 68.5% (2023), ~74% (2024–2026). 2021 is low by construction: only 2021-method DPEs exist from July 2021 (D32).
- **Estimator (layer 3), held-out DPEs:** accuracy 52.5% (majority baseline 33.6%), within one class 87.5%, F/G recall 18.6% (top-class predictions under-predict F/G: aggregates use `probability_f_or_g`). Deterministic: two builds give identical predictions (D43).
- **ONRE gap: −5.8 pp.** Our IDF F/G share 11.6% vs ONRE 17.4% (1 Jan 2025). Raw DPE 12.1%, reweighted 11.7%: reweighting by type × period barely moves it, so the gap is selection *within* strata (which homes get a DPE, and when: the F/G share of new DPEs fell from 23.5% in 2021 to 8.9% in 2024 with the rental bans and the 2024 small-dwelling reform). Our commune F/G shares are therefore probably **underestimates** (open question below).

### Phase 2 brief (user, 2026-12-02), summarised

Staging (DVF, Filosofi, COG, housing, DPE, BDNB, Géorisques); `int_sales__residential` one row per sale; `int_sales__cleaned` + audit; DPE fix in four layers (reframe, match, LightGBM estimate, census reweighting with shrinkage + ONRE comparison); marts `fct_sales`, `dim_commune`, `mart_commune_prices`, `mart_commute` (Phase 3), `mart_true_cost` with every assumption a var; listed tests; docs. **Done when:** `dbt build` green; one-sentence explanation of row drops; match rate and ONRE gap reported.

### Phase 1 brief (user, 2026-12-01)

- One download script per source in `ingestion/`, idempotent (skip files already present), saving to `data/raw/<source>/`.
- `load_raw.py`: load everything into DuckDB schema `raw.*`, all columns VARCHAR, plus `_loaded_at` and `_source_file`. Log row counts per file.
- pytest: each raw table exists and is non-empty; row counts logged to PROGRESS.md.
- **Done when:** `make ingest` rebuilds `data/dvf.duckdb` from scratch, and the total DVF row count can be quoted.

**Result:** `raw.dvf_mutations` holds **2,410,074 rows** (8 IDF départements, Jul 2021 – Jun 2026). These are DVF rows, one per lot/parcel: they group into 993,175 distinct `id_mutation`, of which 884,134 are sales (`nature_mutation = 'Vente'`). Full per-file counts in "Raw row counts" below.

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

| D14 | 2026-12-01 | Geo-DVF from the **national yearly files**, filtered to the 8 départements at load | The per-département tree is archived and scheduled for deletion (Etalab, Oct 2026). Coverage Jul 2021 – Jun 2026. |
| D15 | 2026-12-01 | URLs of dated releases are **pinned**; rolling feeds (GTFS, OSM) are snapshotted once | Reproducibility: a new release is a deliberate edit. The manifest records each file's SHA-256. |
| D16 | 2026-12-01 | DPE from the **ADEME API and** BDNB; climate risk from **Géorisques maps and** BDNB per-building hazards (user's choice) | ADEME and Géorisques are the primary sources; BDNB adds building/parcel links and a cross-check. TRI flood maps only cover TRI areas, BDNB fills the gaps. |
| D17 | 2026-12-01 | GTFS snapshot taken 2026-12-01; commute **reference day Tue 2026-12-08** (user approved) | The IDFM feed has no archive and holidays start 19 Dec. 8 Dec has 144,988 trips vs 126,456 on holiday Tuesday 22 Dec. |
| D18 | 2026-12-01 | Raw tables **all VARCHAR** (brief), shapefile attributes included; geometry stored as **WKT** text with `_crs` | Type inference would turn "01001" into 1001 and guess types from the first rows only. WKT is readable and standard; DuckDB spatial rebuilds it in dbt. |
| D19 | 2026-12-01 | Downloads are **verified and resumable**: `Accept-Encoding: identity`, size vs Content-Length, HTTP Range resume, zip check | Found live: the Insee gateway, when gzip is accepted, re-compresses on the fly without length and truncates silently (32 of 168 MB). |
| D20 | 2026-12-01 | Filosofi measure = `MED_SL`, median disposable income **per consumption unit** | That is what Insee publishes per commune; the brief's "median disposable income" is relabelled accordingly. |
| D22 | 2026-12-01 | `load_raw.py` **deletes and recreates** `data/dvf.duckdb` | Brief: "rebuilds from scratch". The database only depends on `data/raw`. Phase 2 dbt models in the same file are rebuilt by `make transform` after each ingest. |
| D23 | 2026-12-01 | `tests/test_raw_tables.py` runs against the real database and **skips** when it does not exist | `make test` must still pass on a fresh clone and in CI without 4 GB of data. |
| D24 | 2026-12-02 | CSV quoting **declared** (`quote='"'`, `escape='"'`), not sniffed | DuckDB sniffs a sample of the first rows; in DVF 2021-S2 the first quoted field is at line 1,274,086, so it guessed "no quotes" and a comma inside a street name split the row. |
| D25 | 2026-12-02 | DPE pages that break off mid-body are **retried** (6 attempts, exponential backoff) | data.ademe.fr cut a 200 response short after ~600k Paris rows; the session's retries only cover connection errors and 5xx statuses. Cursor URLs are idempotent, so a retry is safe. |
| D26 | 2026-12-02 | Add **IGN ADMIN EXPRESS COG 2026** (communes + Paris arrondissements) via IGN's WFS as GeoJSON (user: "what is best long term") | Only source of commune boundaries (maps, clipping risk maps, checking DVF points). WFS avoids IGN's .7z archives (new dependency). Completeness checked on content (`numberMatched`), since WFS answers have no Content-Length. |
| D27 | 2026-12-02 | **dbt-core 1.12.7 + dbt-duckdb 1.11.1 confirmed** (`dbt debug` OK against `data/dvf.duckdb`) | Closes the Phase 0 open question. 1.12.8 exists; no upgrade without a reason. |
| D28 | 2026-12-02 | GTFS snapshot may be **republished publicly** with its licence; **raw DVF must not be** | Licence Mobilités (03.02.2021) art. 3.1e allows public redistribution; art. 5.3 requires shipping the licence/URI. DVF's publisher (DGFiP) states it contains personal data: reuse must not allow re-identification nor indexing by search engines. |
| D29 | 2026-12-02 | Public repo `aothmanboahen/vrai-cout-logement`; commits use the GitHub **no-reply** email (history rewritten before the first push) | Portfolio repo; avoids publishing a personal email in commit metadata. |
| D30 | 2026-12-02 | GTFS snapshot backed up as release `data-gtfs-idfm-2026-12-01` (zip + licence + SHA-256), verified by re-download | The feed has no archive; Licence Mobilités art. 5.3 requires shipping the licence. |
| D31 | 2026-12-02 | Raw DVF (6 files, Oct 2026 delivery) backed up in the **private** repo `aothmanboahen/vrai-cout-logement-data`, release `data-dvf-2026-10`, verified by re-download (SHA-256) | Etalab's next delivery (~April 2027) replaces these files; DVF may not be republished publicly (D28). |
| D32 | 2026-12-02 | DPE matching uses **2021-method DPEs only** (user) | 2012-method classes use other thresholds; mixing them would make classes incomparable. Cost: low match rate for 2021 sales. |
| D33 | 2026-12-02 | Off-plan sales (VEFA) in **`int_sales__vefa`, out of `fct_sales`** (user) | New builds: different prices, ~2.5% buying costs, no DPE before sale. |
| D34 | 2026-12-02 | Price/m² percentiles per département × year **× property type** (brief: département × year), **confirmed by user** | With shared bounds houses were removed 59% more often (3.2% vs 2.0%); per-type bounds trim exactly 1% at each end of each type. |
| D35 | 2026-12-02 | Absolute price/m² bounds 500–30,000 applied **before** percentiles | Non-market transfers exceed 1% in some groups: with percentiles alone, Paris flats kept €63/m². Same bounds as the brief's test. |
| D36 | 2026-12-02 | **DuckDB spatial** extension (user), with `geometry_always_xy = true` | Distances and polygon intersections in SQL. DuckDB 2.0 requires the axis order to be explicit. |
| D37 | 2026-12-02 | Grain: **1,285 areas** = 1,265 communes outside Paris + 20 Paris arrondissements | The level at which DVF, census and Filosofi publish Paris. Commune 75056 removed everywhere to avoid double counting (it had doubled Paris in the census: 6.36 M → 5.27 M main residences). |
| D38 | 2026-12-02 | DPE values from ADEME, DPE → building link from BDNB (fallback RNB id); fallback sale match on **house number + 20 m** | 87% of ADEME DPEs are in BDNB; DVF abbreviates street names (AV, BD) while ADEME spells them out, so house numbers are the reliable address key. |
| D39 | 2026-12-02 | Census and DPE construction periods harmonised to 5 shared periods | Their boundaries differ (1919/45/70/90/2005 vs 1948/74/88/2000/05/12). |
| D40 | 2026-12-02 | Typical kWh/m² per class **measured on IDF DPEs** (median final energy per class × type) | Data-driven instead of a hand-made table. |
| D41 | 2026-12-02 | Merged-commune codes mapped to today's commune via COG `COMD`/`COMA` parents | Found by a relationships test: 2 DVF sales still coded 93059 (Pierrefitte-sur-Seine, merged into Saint-Denis 93066 on 2025-01-01). |
| D42 | 2026-12-02 | `.gitignore`: `models/` → `/models/` and `ml/models/`; guard test added | The bare pattern silently hid `transform/models/` (all dbt models) from git and ruff. |
| D43 | 2026-12-02 | Estimator made **deterministic**: rows sorted before sampling, LightGBM `deterministic=True` | Found in pre-push review: DuckDB returns rows in no guaranteed order, so the same seed could sample different rows and reported accuracy was not exactly reproducible. Verified: two builds, identical predictions. |
| D44 | 2026-12-02 | **ONRE gap, option C** (user): the app shows an F/G **range** per area, from our DPE-based estimate (low end) to the same estimate scaled to ONRE's regional level (high end, factor computed in SQL, currently ×1.50). Renovation provision uses that range. | Our shares are probably too low (selection of which homes get a DPE), but the regional ONRE level is not verified per area: a range states both without false precision (rule 8). Effect: renovation high end +50%, 10-year cost about +0.9%. |
| D45 | 2026-12-02 | **One energy price per heating energy** (electricity, gas, oil, district heating, wood, LPG), mixed per area by its DPE heating mix | One electricity price for every home overstated gas-heated homes. Area prices now range €0.113–0.189/kWh. |
| D46 | 2026-12-02 | Commute origins = **population-weighted centre** of each area from the Insee 200 m grid (Filosofi 2021, published Feb 2026); cells assigned to 2026 areas by point-in-polygon, not by their 2021 commune code | Brief. Point-in-polygon handles border cells (several 2021 codes) and communes merged since 2021. |
| D47 | 2026-12-02 | Hubs placed on GTFS stations; **Paris-Saclay = Moulon campus** (CentraleSupélec), **Marne-la-Vallée = Cité Descartes** (Noisy-Champs) (user) | Travel times depend on the exact point; both are core job clusters and future Grand Paris Express stations, keeping before/after comparisons meaningful. |
| D48 | 2026-12-03 | r5py routes on a **one-day GTFS** (trips running on the reference day only), JVM heap 6 GB, origins in **resumable batches of 100** | The full ~33-day feed did not fit 16 GB RAM: 11 GB heap paged to disk for 5.5 h, 6 GB ran out of memory. Trips of other days can never be used on that day, so results are unchanged. |
| D49 | 2026-12-03 | `max_time` raised to **4 h** (r5py default 2 h) | A slow rural trip to Roissy or Saclay must still get a time ("every commune has times to all 5 hubs"). |
| D50 | 2026-12-03 | Planner validation: I prepare 10 journeys (BAN reverse-geocoded addresses, departure 08:15), the **user looks them up** on the IDFM website (user); tolerance ±5 min | Brief says "by hand"; no API key involved. Our value is a median over 90 departures, so small gaps are expected. |
| D51 | 2026-12-03 | Trips longer than 4 h stay **empty with status `over_max_time`** (shown as "> 4 h"), not raised to 6 h nor recomputed by bike (user). Done-when amended: every area has, for each hub, a time or that status | 435 of 6,425 pairs, 133 small villages (rural Seine-et-Marne, far west Yvelines), 0.5% of the population. A 4-6 h one-way trip is not a commute; inventing a number would mislead the true cost. |
| D52 | 2026-12-03 | Travel times computed **once in a GitHub Codespace** (4 cores, 16 GB, 12 GB Java heap) instead of the laptop (user) | R5 ran out of memory building stop-to-street walking tables (35k stops x IDF streets) with 6 and 7 GB; the laptop has ~7.5 GB free. Inputs checked identical by SHA-256 (OSM Geofabrik 261201, GTFS release, one-day feed). Network ~7 min, 13 batches ~19 min. Codespace deleted after. |
| D53 | 2026-12-03 | Validation split in two (user): **A. engine check** = r5py for one departure at 08:15 vs planner arrival − 08:15 (pass/fail ±5 min); **B.** our median vs the planner's duration, information only. Planner = Bonjour RATP (IDFM data), first result | Comparing a median that includes waiting with a best-case duration measured two different things (2/10 passed). Result A: **6/10 within ±5 min**, mean |diff| 7.4 min. Journeys 4, 6, 8 too slow (+15, +12, +9), not yet explained; journey 5 −16 because the planner's first result is not its fastest. |
| D54 | 2026-12-04 | Walking speed **4.6 km/h** instead of r5py's default 3.6 (user, option A): slowest group mean of comfortable speed in Bohannon (1997), *Age and Ageing* 26:15-19 | Diagnosis (probe.csv): journeys 4, 6, 8 were 9-15 min too slow at 08:15 because of long walks at 3.6 km/h; the hub point was not the cause. Speed chosen from the source, not from the test. Full matrix recomputed in a Codespace: engine check **6/10 → 8/10** within ±5 min (mean |diff| 7.4 → 5.4); > 4 h pairs 435 → 309 (106 villages, 0.4% of population). Remaining misses (journeys 2, 5) are both faster than the planner's first result. 3.6 km/h matrix kept in commute/output/archive/. r5py DetailedItineraries ran out of a 10-12 GB heap even for one journey, so legs were not listed. |
| D55 | 2026-12-04 | **dagster-webserver==1.13.31** added as a dev dependency (user) | Gives the `dagster dev` web UI: asset graph (Phase 4 screenshot), run monitoring, partial reruns. Pinned to the same version as dagster (released together). Does not change pipeline results. |
| D56 | 2026-12-04 | Model training and the Line 14 study get their Dagster assets **in their own phases** (6 and 7), not as placeholders now (user) | The asset graph then shows only what exists; refresh.yml marks where retraining plugs in. |
| D57 | 2026-12-04 | CI sample = **Val-de-Marne (94), DVF 2024**, downloaded live and cached (user) | Raw DVF cannot be committed to a public repo (licence), so CI downloads it. 94 mixes flats and houses, dense and quieter areas, so every model gets rows; 2024 is the latest full year. |
| D58 | 2026-12-04 | The public Parquet release holds **aggregated tables only** (dim_commune, mart_commune_prices, mart_commute, mart_true_cost, mart_energy_benchmark); `fct_sales` is never published | DVF licence: no republication of individual sales. Aggregates per area are allowed. |
| D59 | 2026-12-04 | refresh.yml rebuilds all of IDF **on a GitHub runner**; a manual `dry_run` (default on) proves it works before anything is published (user) | Fully automatic refresh. The build needs ~26 GB (18 GB raw, 7 GB DuckDB). GitHub guarantees 14 GB, but the first dry run's runner had 87 GB free (145 GB disk), so the job checks for 40 GB instead of deleting preinstalled software. Risk: time, if BDNB downloads as slowly as locally (~1 MB/s for 2.5 GB of zips). |
| D60 | 2026-12-04 | The commute matrix (`travel_times_<day>.parquet`) ships **in each export Release**; refresh.yml restores it from the last one. The first Release is published from a machine that has it, with the user's OK (user) | A runner cannot recompute it (12 GB Java heap, D52). It holds the same per area x hub numbers mart_commute already publishes, no DVF. |
| D61 | 2026-12-04 | CI and refresh restore the **GTFS snapshot from the Release** `data-gtfs-idfm-2026-12-01` (SHA-256 checked) before `download_gtfs` | The live IDFM feed covers ~30 days and is not archived (D30): from about January 2027 a fresh download would no longer contain the reference day and `download_gtfs` would fail. |
| D62 | 2026-12-04 | A DVF delivery is **new when no Release `export-dvf-<date>` exists**; its file URLs come from the data.gouv.fr API (`ingestion/dvf_release.py`) and reach `download_dvf` through `VCL_DVF_FILES`. Normal runs keep the pinned URLs (D15) | Idempotent check (a published delivery is never rebuilt twice) without editing code for each delivery. data.gouv.fr: frequency `semiannual`, DGFiP "mise à jour semestrielle, en avril et en octobre". |
| D63 | 2026-12-04 | In Dagster, **dbt seeds depend on the raw tables** | `load_raw` deletes and recreates the DuckDB file; a seed built before it in the same run was wiped (`reference.job_hubs` missing). |
| D64 | 2026-12-04 | The export manifest credits **OpenStreetMap contributors (ODbL)** and the IDFM GTFS (Licence Mobilités) | Travel times are computed on the OSM walking network; ODbL requires attribution. |
| D65 | 2026-12-04 | In `mart_commune_prices`, areas under `min_sales_for_median` (10) sales publish **no** quartiles or median surface of their own (NULL), only the département median; dbt test `assert_no_small_sample_prices_published` | Found while checking the first public export: with 1-2 sales, p25/p75 and median surface gave back individual sale prices and surfaces (890 rows), against D28. |
| D66 | 2026-12-04 | The 4 Insee files are **mirrored unmodified in the public Release `data-insee-2026-12`** (Licence Ouverte 2.0 attribution, SHA-256 identical to our download manifest); CI and refresh restore them, with GTFS, through `.github/scripts/restore_unreachable_sources.sh` (user) | On GitHub runners www.insee.fr returned a non-zip for the 200 m grid and api.insee.fr cut the census zip 12 times (30 min); the same URLs work from the laptop. Licence Ouverte allows redistribution with attribution. |
| D67 | 2026-12-04 | The percentile outlier rule compares price/m² and its bounds **rounded to 6 decimals**; a sale on the bound is kept | The refresh dry run on Linux kept 2 sales (94017, 94034 flats 2025) that Windows removed: their price/m² equalled the 1st-percentile bound but differed in the last floating-point digit. `fct_sales` 626,789 -> 626,791. |
| D68 | 2026-12-04 | App pages 3 (price estimate) and 4 (metro effect) are **placeholders** in Phase 5, filled in Phases 6 and 7 (user) | They need the model and the study; "all 4 pages run" is met honestly, as with D56. |
| D69 | 2026-12-04 | New public mart **`mart_market_trends`**: département and IDF x quarter x flat/house, sales count + price/m2 quartiles, no price under 10 sales (user) | Page 2 needs prices over time; the Release only had current 24-month figures. Aggregated, same privacy rule as D65. |
| D70 | 2026-12-04 | **ipykernel + nbconvert** added to the dev group; EDA notebook at `notebooks/01_eda.ipynb`, outputs aggregated only (user) | Page 2's 3 findings come from a notebook. Not needed to run the app. Closes the open question on the notebook location. |
| D71 | 2026-12-04 | The app **recomputes the true cost** for the user's inputs from the published per-m² ingredients (`app/costs.py`), with assumptions read from `dbt_project.yml`; a test checks it reproduces `mart_true_cost` exactly on dbt's defaults | dbt computes one reference home, nearest hub, one salary; the user changes all of these. One source of assumptions, verified parity. Salary input is **net monthly** (what banks use; avoids a gross-to-net conversion). |
| D72 | 2026-12-04 | `commute_money_eur`, `max_monthly_payment_eur` and `onre_fg_share` are cast to **double** | Constant-only arithmetic is DECIMAL in DuckDB, which Parquet readers get as Python `Decimal`: awkward for anyone using the Release. |
| D73 | 2026-12-04 | App **light theme only**, chart colours from the dataviz reference palette (adjacent pairs colour-blind safe), a table view under each chart | Dark mode would need its own validated colours. Node is not installed, so the palette validator was not run: the documented, pre-validated palette is used unchanged. |
| D21 | 2026-12-01 | Live URL checks are pytest tests marked `network`, excluded from `make test` | `make test` must stay offline and deterministic (CI); `uv run pytest -m network` re-checks sources on demand. |

## Open questions

- **Install-time network dependency**: dbt-core 1.12 pulls `dbt-core-experimental-parser`, which downloads a wheel from GitHub during install. One install failed on a transient DNS error. CI caches uv downloads (`setup-uv` `enable-cache`); check it holds on the first runs.

- **Géorisques licence**: the files.georisques.fr download URLs don't state a licence; the DRIEAT data.gouv.fr page for the same TRI objects says Licence Ouverte 2.0. Confirm on georisques.gouv.fr before launch.

- **Public outputs and DVF (constraint for Phases 5 and 9)**: anything published (app, Parquet on GitHub Releases) must be aggregated, e.g. per commune, never DVF rows with addresses or parcel ids (D28).

- **Commute time**: 225 commuting days/year and 2 trips/day are placeholders until Phase 3 confirms them.

## Known limits

- DPE comes from the live ADEME API, not a dated file: every rebuild (e.g. refresh.yml) also picks up DPEs issued since the last one (+9,005 between 1 and 4 Dec 2026), so energy figures move slightly even without a new DVF delivery.
- Schedule: Phase 0 started 2026-12-01, about one week behind plan.
- DVF covers Jul 2021 – Jun 2026 only (5-year rolling window). For the Line 14 study (opened June 2024): ~3 years before, 2 after.
- TRI flood maps cover only TRI areas (Métropole francilienne, Meaux); elsewhere flood risk comes from BDNB per-building hazards.
- The GTFS snapshot reflects December 2026 timetables, applied to all years in the study.
- A full first `make ingest` takes many hours, mostly BDNB (S3 at ~0.3 MB/s) and the DPE API (3.4 M rows). This machine's DNS also drops briefly; downloads resume, and re-runs skip finished files.
- Energy cost applies the main heating energy's price to all of a home's energy (lighting and appliances are electric in reality). District-heating price dates from 2023.
- DPE samples describe homes that changed hands or were rented, not the whole stock (selection that census reweighting cannot fully correct, see ONRE gap).
- A dwelling with several DPEs over time counts several times in commune shares (no dwelling id across DPEs); only corrections (`numero_dpe_remplace`) are removed.
- TRI flood flags only exist inside TRI areas; elsewhere only the BDNB building share speaks.
- `raw.insee_rp_logement` (28.9 M rows) and Filosofi cover all of France; filtering to IDF happens in dbt staging.

## Environment (verified 2026-12-01)

uv 0.13.10 · GNU Make 4.4.1 · Temurin Java 21.0.13 · gh 2.106.0 · Python 3.12.16 (via uv). r5py 1.1.7 starts a Java 21 JVM successfully on Windows.

## Raw row counts

<!-- raw-row-counts:start -->
Last `make ingest`: 2026-12-02T22:57:49 UTC. Database: `data/dvf.duckdb`.

| Table | Rows | Rows per file |
|---|---:|---|
| `raw.dvf_mutations` | 2,410,074 | `dvf/full-2021-s2.csv.gz`: 311,530<br>`dvf/full-2022.csv.gz`: 563,163<br>`dvf/full-2023.csv.gz`: 456,657<br>`dvf/full-2024.csv.gz`: 421,790<br>`dvf/full-2025.csv.gz`: 453,364<br>`dvf/full-2026-s1.csv.gz`: 203,570 |
| `raw.dpe_logements` | 3,416,360 | `dpe/dpe_logements_existants_75.csv`: 869,129<br>`dpe/dpe_logements_existants_77.csv`: 282,958<br>`dpe/dpe_logements_existants_78.csv`: 347,061<br>`dpe/dpe_logements_existants_91.csv`: 306,024<br>`dpe/dpe_logements_existants_92.csv`: 506,005<br>`dpe/dpe_logements_existants_93.csv`: 421,339<br>`dpe/dpe_logements_existants_94.csv`: 410,135<br>`dpe/dpe_logements_existants_95.csv`: 273,709 |
| `raw.bdnb_batiment_groupe` | 2,251,815 | `bdnb/extracted/dep75/batiment_groupe.csv`: 74,212<br>`bdnb/extracted/dep77/batiment_groupe.csv`: 532,169<br>`bdnb/extracted/dep78/batiment_groupe.csv`: 380,801<br>`bdnb/extracted/dep91/batiment_groupe.csv`: 370,030<br>`bdnb/extracted/dep92/batiment_groupe.csv`: 143,450<br>`bdnb/extracted/dep93/batiment_groupe.csv`: 234,040<br>`bdnb/extracted/dep94/batiment_groupe.csv`: 201,947<br>`bdnb/extracted/dep95/batiment_groupe.csv`: 315,166 |
| `raw.bdnb_batiment_groupe_risques` | 2,251,815 | `bdnb/extracted/dep75/batiment_groupe_risques.csv`: 74,212<br>`bdnb/extracted/dep77/batiment_groupe_risques.csv`: 532,169<br>`bdnb/extracted/dep78/batiment_groupe_risques.csv`: 380,801<br>`bdnb/extracted/dep91/batiment_groupe_risques.csv`: 370,030<br>`bdnb/extracted/dep92/batiment_groupe_risques.csv`: 143,450<br>`bdnb/extracted/dep93/batiment_groupe_risques.csv`: 234,040<br>`bdnb/extracted/dep94/batiment_groupe_risques.csv`: 201,947<br>`bdnb/extracted/dep95/batiment_groupe_risques.csv`: 315,166 |
| `raw.bdnb_batiment_groupe_dpe_representatif_logement` | 643,391 | `bdnb/extracted/dep75/batiment_groupe_dpe_representatif_logement.csv`: 56,832<br>`bdnb/extracted/dep77/batiment_groupe_dpe_representatif_logement.csv`: 121,979<br>`bdnb/extracted/dep78/batiment_groupe_dpe_representatif_logement.csv`: 105,448<br>`bdnb/extracted/dep91/batiment_groupe_dpe_representatif_logement.csv`: 95,866<br>`bdnb/extracted/dep92/batiment_groupe_dpe_representatif_logement.csv`: 53,114<br>`bdnb/extracted/dep93/batiment_groupe_dpe_representatif_logement.csv`: 64,799<br>`bdnb/extracted/dep94/batiment_groupe_dpe_representatif_logement.csv`: 59,675<br>`bdnb/extracted/dep95/batiment_groupe_dpe_representatif_logement.csv`: 85,678 |
| `raw.bdnb_dpe_logement` | 4,453,169 | `bdnb/extracted/dep75/dpe_logement.csv`: 1,101,962<br>`bdnb/extracted/dep77/dpe_logement.csv`: 403,605<br>`bdnb/extracted/dep78/dpe_logement.csv`: 475,354<br>`bdnb/extracted/dep91/dpe_logement.csv`: 401,902<br>`bdnb/extracted/dep92/dpe_logement.csv`: 651,621<br>`bdnb/extracted/dep93/dpe_logement.csv`: 534,313<br>`bdnb/extracted/dep94/dpe_logement.csv`: 514,048<br>`bdnb/extracted/dep95/dpe_logement.csv`: 370,364 |
| `raw.bdnb_rel_batiment_groupe_dpe_logement` | 4,788,158 | `bdnb/extracted/dep75/rel_batiment_groupe_dpe_logement.csv`: 1,149,465<br>`bdnb/extracted/dep77/rel_batiment_groupe_dpe_logement.csv`: 433,846<br>`bdnb/extracted/dep78/rel_batiment_groupe_dpe_logement.csv`: 523,595<br>`bdnb/extracted/dep91/rel_batiment_groupe_dpe_logement.csv`: 447,861<br>`bdnb/extracted/dep92/rel_batiment_groupe_dpe_logement.csv`: 700,417<br>`bdnb/extracted/dep93/rel_batiment_groupe_dpe_logement.csv`: 575,556<br>`bdnb/extracted/dep94/rel_batiment_groupe_dpe_logement.csv`: 548,216<br>`bdnb/extracted/dep95/rel_batiment_groupe_dpe_logement.csv`: 409,202 |
| `raw.bdnb_parcelle` | 3,708,382 | `bdnb/extracted/dep75/parcelle.csv`: 78,141<br>`bdnb/extracted/dep77/parcelle.csv`: 1,267,587<br>`bdnb/extracted/dep78/parcelle.csv`: 668,473<br>`bdnb/extracted/dep91/parcelle.csv`: 582,341<br>`bdnb/extracted/dep92/parcelle.csv`: 160,824<br>`bdnb/extracted/dep93/parcelle.csv`: 232,363<br>`bdnb/extracted/dep94/parcelle.csv`: 212,288<br>`bdnb/extracted/dep95/parcelle.csv`: 506,365 |
| `raw.bdnb_rel_batiment_groupe_parcelle` | 2,255,211 | `bdnb/extracted/dep75/rel_batiment_groupe_parcelle.csv`: 76,780<br>`bdnb/extracted/dep77/rel_batiment_groupe_parcelle.csv`: 544,836<br>`bdnb/extracted/dep78/rel_batiment_groupe_parcelle.csv`: 386,036<br>`bdnb/extracted/dep91/rel_batiment_groupe_parcelle.csv`: 361,944<br>`bdnb/extracted/dep92/rel_batiment_groupe_parcelle.csv`: 146,305<br>`bdnb/extracted/dep93/rel_batiment_groupe_parcelle.csv`: 227,281<br>`bdnb/extracted/dep94/rel_batiment_groupe_parcelle.csv`: 197,023<br>`bdnb/extracted/dep95/rel_batiment_groupe_parcelle.csv`: 315,006 |
| `raw.bdnb_batiment_construction` | 3,009,519 | `bdnb/extracted/dep75/batiment_construction.csv`: 110,308<br>`bdnb/extracted/dep77/batiment_construction.csv`: 721,750<br>`bdnb/extracted/dep78/batiment_construction.csv`: 510,021<br>`bdnb/extracted/dep91/batiment_construction.csv`: 485,671<br>`bdnb/extracted/dep92/batiment_construction.csv`: 195,028<br>`bdnb/extracted/dep93/batiment_construction.csv`: 314,251<br>`bdnb/extracted/dep94/batiment_construction.csv`: 264,959<br>`bdnb/extracted/dep95/batiment_construction.csv`: 407,531 |
| `raw.bdnb_rel_batiment_construction_rnb` | 2,769,801 | `bdnb/extracted/dep75/rel_batiment_construction_rnb.csv`: 110,029<br>`bdnb/extracted/dep77/rel_batiment_construction_rnb.csv`: 656,409<br>`bdnb/extracted/dep78/rel_batiment_construction_rnb.csv`: 469,828<br>`bdnb/extracted/dep91/rel_batiment_construction_rnb.csv`: 447,683<br>`bdnb/extracted/dep92/rel_batiment_construction_rnb.csv`: 180,716<br>`bdnb/extracted/dep93/rel_batiment_construction_rnb.csv`: 285,707<br>`bdnb/extracted/dep94/rel_batiment_construction_rnb.csv`: 244,499<br>`bdnb/extracted/dep95/rel_batiment_construction_rnb.csv`: 374,930 |
| `raw.insee_cog_communes` | 37,496 | `insee/v_commune_2026.csv`: 37,496 |
| `raw.insee_grid_200m` | 2,298,582 | `insee_grid/extracted/carreaux_200m_met.csv`: 2,298,582 |
| `raw.insee_filosofi` | 1,123,173 | `insee/extracted/DS_FILOSOFI_CC_2023_CSV_FR/DS_FILOSOFI_CC_2023_data.csv`: 1,123,173 |
| `raw.insee_filosofi_metadata` | 41,647 | `insee/extracted/DS_FILOSOFI_CC_2023_CSV_FR/DS_FILOSOFI_CC_2023_metadata.csv`: 41,647 |
| `raw.insee_rp_logement` | 28,904,148 | `insee/extracted/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_data.csv`: 28,904,148 |
| `raw.insee_rp_logement_metadata` | 41,831 | `insee/extracted/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_metadata.csv`: 41,831 |
| `raw.gtfs_agency` | 65 | `gtfs/extracted/agency.txt`: 65 |
| `raw.gtfs_routes` | 2,029 | `gtfs/extracted/routes.txt`: 2,029 |
| `raw.gtfs_trips` | 551,826 | `gtfs/extracted/trips.txt`: 551,826 |
| `raw.gtfs_stops` | 53,512 | `gtfs/extracted/stops.txt`: 53,512 |
| `raw.gtfs_calendar` | 886 | `gtfs/extracted/calendar.txt`: 886 |
| `raw.gtfs_calendar_dates` | 1,953 | `gtfs/extracted/calendar_dates.txt`: 1,953 |
| `raw.georisques_argiles` | 6,155 | `georisques/AleaRG_Fxx_L93.zip!ExpoArgile_Fxx_L93.shp`: 6,155 |
| `raw.georisques_tri` | 84,230 | `georisques/tri_2020_sig_di_75.zip!tri_2020_sig_di_75/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_075.shp`: 5,607<br>`georisques/tri_2020_sig_di_75.zip!tri_2020_sig_di_75/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_075.shp`: 2,536<br>`georisques/tri_2020_sig_di_75.zip!tri_2020_sig_di_75/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_075.shp`: 2,381<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_MEAUX/n_tri_meaux_inondable_01_01for_s_077.shp`: 6<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_MEAUX/n_tri_meaux_inondable_01_02moy_s_077.shp`: 16<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_MEAUX/n_tri_meaux_inondable_01_04fai_s_077.shp`: 16<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_077.shp`: 5,607<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_077.shp`: 2,536<br>`georisques/tri_2020_sig_di_77.zip!tri_2020_sig_di_77/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_077.shp`: 2,381<br>`georisques/tri_2020_sig_di_78.zip!tri_2020_sig_di_78/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_078.shp`: 5,607<br>`georisques/tri_2020_sig_di_78.zip!tri_2020_sig_di_78/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_078.shp`: 2,536<br>`georisques/tri_2020_sig_di_78.zip!tri_2020_sig_di_78/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_078.shp`: 2,381<br>`georisques/tri_2020_sig_di_91.zip!tri_2020_sig_di_91/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_091.shp`: 5,607<br>`georisques/tri_2020_sig_di_91.zip!tri_2020_sig_di_91/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_091.shp`: 2,536<br>`georisques/tri_2020_sig_di_91.zip!tri_2020_sig_di_91/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_091.shp`: 2,381<br>`georisques/tri_2020_sig_di_92.zip!tri_2020_sig_di_92/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_092.shp`: 5,607<br>`georisques/tri_2020_sig_di_92.zip!tri_2020_sig_di_92/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_092.shp`: 2,536<br>`georisques/tri_2020_sig_di_92.zip!tri_2020_sig_di_92/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_092.shp`: 2,381<br>`georisques/tri_2020_sig_di_93.zip!tri_2020_sig_di_93/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_093.shp`: 5,607<br>`georisques/tri_2020_sig_di_93.zip!tri_2020_sig_di_93/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_093.shp`: 2,536<br>`georisques/tri_2020_sig_di_93.zip!tri_2020_sig_di_93/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_093.shp`: 2,381<br>`georisques/tri_2020_sig_di_94.zip!tri_2020_sig_di_94/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_094.shp`: 5,607<br>`georisques/tri_2020_sig_di_94.zip!tri_2020_sig_di_94/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_094.shp`: 2,536<br>`georisques/tri_2020_sig_di_94.zip!tri_2020_sig_di_94/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_094.shp`: 2,381<br>`georisques/tri_2020_sig_di_95.zip!tri_2020_sig_di_95/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_01for_s_095.shp`: 5,607<br>`georisques/tri_2020_sig_di_95.zip!tri_2020_sig_di_95/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_02moy_s_095.shp`: 2,536<br>`georisques/tri_2020_sig_di_95.zip!tri_2020_sig_di_95/FRH_TRI_METROPOLEFRANCILIENNE/n_tri_metropolefrancilienne_inondable_01_04fai_s_095.shp`: 2,381 |
| `raw.admin_express_communes` | 1,266 | `admin_express/communes_idf_2026.geojson`: 1,266 |
| `raw.admin_express_arrondissements` | 20 | `admin_express/arrondissements_paris_2026.geojson`: 20 |
<!-- raw-row-counts:end -->
