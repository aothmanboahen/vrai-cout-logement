# Le vrai coût d'un logement

[![ci](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml/badge.svg)](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml)
[![dbt docs](https://img.shields.io/badge/dbt-docs-FF694B)](https://aothmanboahen.github.io/vrai-cout-logement/)

**Enter your salary and where you work, and see where in Île-de-France you can really buy, ranked by the true 10-year cost of a home, not the sticker price.**

> Two flats cost the same. One is 35 minutes from your job, the other 70, and one needs a €30,000 energy renovation. This app shows the real price.

**Live app:** https://vrai-cout-logement.streamlit.app/ (French and English, works on a phone)

🇫🇷 [Lire en français](README.fr.md)

> **Status: in development.** Public launch planned for 26 February 2027. Progress and design decisions are logged in [PROGRESS.md](PROGRESS.md).

## What it does

The **true 10-year cost** of a home combines:

| Component | What it covers |
|---|---|
| Purchase | Price + buying costs (*frais de notaire*) |
| Commute | Transit pass cost, and travel time shown in **hours** (not converted to euros) |
| Energy | Energy bills from the home's energy class (DPE) |
| Renovation | Provision for poorly rated (F/G) homes, shown as a range |
| Climate risk | Flags only (flood zone, clay shrink-swell), no euro figure |

Every figure is an **estimate** with its assumptions visible and adjustable.

**Signature study:** did the June 2024 Line 14 extension raise prices near its new stations? (difference-in-differences with placebo tests.)

**Scope:** Île-de-France only (départements 75, 77, 78, 91, 92, 93, 94, 95), owner-occupiers, flats and houses.

## How to run

**Prerequisites:** [uv](https://docs.astral.sh/uv/), GNU make, Git. Java 21 is needed for the commute engine (`make commute`).

```bash
git clone https://github.com/aothmanboahen/vrai-cout-logement.git
cd vrai-cout-logement
make help    # list the commands
make all     # full pipeline: ingest → transform → commute → train → study
make app     # launch the app locally
```

`uv` installs the pinned Python (3.12) and the locked dependencies automatically on the first `uv run`. No manual virtual-environment setup.

**What a full `make all` costs** (measured on a fresh clone, Windows laptop, home connection, 6-7 December 2026): about **15 hours** end to end and **24 GB** of disk in `data/`. The downloads take about 10.5 hours, 6.5 of them for the energy labels (DPE): the ADEME API sends them page by page and sometimes drops the connection, and the download retries and resumes on its own. The commute calculation takes about 2 h 15. Re-runs skip downloads that are already finished.

**To use the app only, you need none of this:** `make app` reads the published data from the latest GitHub Release.

| Command | What it does | Available from |
|---|---|---|
| `make ingest` | Download the 7 open datasets and load them raw into DuckDB | Phase 1 |
| `make transform` | Build and test the dbt models | Phase 2 |
| `make commute` | Compute transit travel times to 5 job hubs | Phase 3 |
| `make orchestrate` | Open the Dagster UI: the whole pipeline as one asset graph | Phase 4 |
| `make app` | Launch the Streamlit app (FR/EN) on http://localhost:8501 | Phase 5 |
| `make train` | Train and evaluate the price model | Phase 6 |
| `make study` | Run the Line 14 study | Phase 7 |
| `make smoke` | Check the published data: every Parquet file loads with at least its minimum row count | Phase 9 |
| `make test` | Lint (ruff) and run the tests (pytest) | now |

**Contributing:** run `uv run pre-commit install` once so every commit is linted and checked for accidentally added data files or secrets.

## Pipeline, CI and data freshness

The pipeline is one [Dagster](orchestration/README.md) asset graph, from the downloads through dbt and the commute matrix to the public export. The [dbt docs](https://aothmanboahen.github.io/vrai-cout-logement/) show every model, column and test.

- **CI** (`ci.yml`): on every push, lint, then the real pipeline (download, load, `dbt build`, tests) on a small sample: Val-de-Marne and the 2024 sales.
- **Refresh** (`refresh.yml`): once a month, ask data.gouv.fr whether a new DVF delivery exists. If so, rebuild all of Île-de-France, retrain the price model, rerun the Line 14 study and publish the aggregated tables (Parquet), the model and the study results as a GitHub Release. Individual sales are never published.
- **Why not daily?** DVF, the main source, is published twice a year, in April and October ([DGFiP on data.gouv.fr](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/): *mise à jour semestrielle*). A daily run would rebuild the same data about 180 times a year for nothing. A monthly check costs one API call and picks up a new delivery within a month. The other sources are pinned snapshots that change only when we decide to update them.

## Price estimate: how good is it?

Page 3 estimates a home's price per m² with LightGBM, a range meant to hold 8 sales out of 10, and a SHAP explanation. Trained on 2021-2024 sales, **tested on all 2025 sales** (never seen in training), against the obvious baseline: last year's median price per m² of the commune.

| Area | 2025 sales | Model: median error | Baseline: median error | Sales inside the 10-90% range |
|---|---:|---:|---:|---:|
| Île-de-France | 120,909 | 579 €/m² (12.3%) | 747 €/m² (15.1%) | 81.5% |
| 75 | 28,600 | 1,278 €/m² (13.3%) | 1,314 €/m² (13.4%) | 81.7% |
| 77 | 13,385 | 354 €/m² (11.8%) | 498 €/m² (15.9%) | 81.2% |
| 78 | 13,606 | 452 €/m² (11.9%) | 628 €/m² (16.0%) | 81.9% |
| 91 | 12,236 | 339 €/m² (11.1%) | 497 €/m² (15.8%) | 83.1% |
| 92 | 17,679 | 809 €/m² (12.6%) | 934 €/m² (14.1%) | 81.6% |
| 93 | 11,707 | 498 €/m² (12.9%) | 714 €/m² (17.6%) | 81.0% |
| 94 | 12,886 | 564 €/m² (12.1%) | 732 €/m² (15.3%) | 80.1% |
| 95 | 10,810 | 377 €/m² (11.5%) | 550 €/m² (16.4%) | 80.6% |

Median absolute error in €/m² (and in % of the real price). The model beats the baseline everywhere, but **barely in Paris**: inside an arrondissement, what moves the price (floor, condition, light) is not in DVF. The range is calibrated on 2024 sales (conformal method); without it only 75.5% of sales fell inside. Data, method, green value and limits: [ml/MODEL_CARD.md](ml/MODEL_CARD.md).

## Line 14: did the metro raise prices?

The June 2024 Line 14 extension added 8 stations, from Saint-Denis Pleyel to Orly airport. Difference-in-differences on DVF sales: homes within 800 m of a new station vs homes 1.5-3 km away, before (July 2021-June 2023) and after the opening.

![Event study: near vs far price gap by half-year](docs/line14_event_study.png)

**Finding:** after the opening, homes near a new station sold for **+2.3% more per m²** than the far ring, compared with 2021-2023 (95% interval +0.2% to +5.8%, wild cluster bootstrap over 8 station areas). But a **placebo with a fake opening in July 2022 already finds +3.7%**: the gap was moving before any train ran. So this study finds **no opening effect it can demonstrate**. It measures the opening only: the stations were announced years before 2021. Design, placebos, robustness and limits: [study/README.md](study/README.md).

## Repository structure

```
ingestion/      download + load raw open data into DuckDB
transform/      dbt project: staging / intermediate / marts / tests
commute/        public-transport travel-time engine (r5py)
orchestration/  Dagster assets
ml/             price-per-m² model, evaluation, model card
study/          Line 14 difference-in-differences study
app/            Streamlit app (FR/EN)
docs/           screenshots, architecture diagram
tests/          Python tests
```

Data, DuckDB files, models and secrets are never committed: the pipeline is the product, not the files.

## Licence

[MIT](LICENSE). Each data source keeps its own licence; they are checked and listed per dataset in Phase 1.
