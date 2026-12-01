# Le vrai coût d'un logement

**Enter your salary and where you work, and see where in Île-de-France you can really buy, ranked by the true 10-year cost of a home, not the sticker price.**

> Two flats cost the same. One is 35 minutes from your job, the other 70, and one needs a €30,000 energy renovation. This app shows the real price.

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
git clone https://github.com/<your-username>/vrai-cout-logement.git
cd vrai-cout-logement
make help    # list the commands
make all     # full pipeline: ingest → transform → commute → train → study
make app     # launch the app locally
```

`uv` installs the pinned Python (3.12) and the locked dependencies automatically on the first `uv run`. No manual virtual-environment setup.

| Command | What it does | Available from |
|---|---|---|
| `make ingest` | Download the 7 open datasets and load them raw into DuckDB | Phase 1 |
| `make transform` | Build and test the dbt models | Phase 2 |
| `make commute` | Compute transit travel times to 5 job hubs | Phase 3 |
| `make app` | Launch the Streamlit app | Phase 5 |
| `make train` | Train and evaluate the price model | Phase 6 |
| `make study` | Run the Line 14 study | Phase 7 |
| `make test` | Lint (ruff) and run the tests (pytest) | now |

Steps not built yet exit with an error that names their phase, so `make all` never pretends the pipeline ran.

**Contributing:** run `uv run pre-commit install` once so every commit is linted and checked for accidentally added data files or secrets.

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
