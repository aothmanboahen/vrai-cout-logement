# Le vrai coût d'un logement

[![ci](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml/badge.svg)](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml)
[![dbt docs](https://img.shields.io/badge/dbt-docs-FF694B)](https://aothmanboahen.github.io/vrai-cout-logement/)
[![app](https://img.shields.io/badge/app-live-2a6ebb)](https://vrai-cout-logement.streamlit.app/)

**Enter your salary and where you work, and see where in Île-de-France you can really buy, ranked by the true 10-year cost of a home, not the sticker price.**

> Two flats cost the same. One is 35 minutes from your job, the other 70, and one needs a €30,000 energy renovation. This app shows the real price.

**Live app:** https://vrai-cout-logement.streamlit.app/ (French and English, works on a phone)

![Page 1: raise the maximum commute, and the map and the 10 cheapest areas at true cost update](docs/page1_en.gif)

🇫🇷 [Lire en français](README.fr.md)

> **Status:** the app is live; public launch planned for 26 February 2027. Progress and every design decision are logged in [PROGRESS.md](PROGRESS.md).

## The question, and three findings

**Where in Île-de-France can a buyer really afford to live, once the commute, the energy bills and the renovation are counted, and not just the price?**

The data: every home sold in the 8 départements from July 2021 to June 2026 (626,791 clean sales from DVF), energy labels, travel times by public transport to 5 job hubs, flood and clay risk. Three things it shows:

**1. Same price doesn't mean same cost.** A 53 m² flat costs about €230,000 in both Bussy-Saint-Georges and Fontainebleau (0.5% apart). From Fontainebleau, Châtelet is 84 minutes away instead of 46: 2,850 more hours on public transport over 10 years. And an estimated 17% of its homes are rated F or G, against 0.4% in Bussy, so energy plus renovation comes to about €11,000 more. It isn't one lucky pair. Of the 13,118 pairs of communes whose flats are within 5% in price, a quarter differ by 30 minutes or more on the trip to Châtelet. ([notebook](notebooks/02_true_cost.ipynb))

**2. The regional median hides an 8.6% fall.** The median price of a flat in Île-de-France moved +0.9% between mid-2021 and mid-2026, yet every département is below its peak (-3.1% to -19.1%). The reason is the mix: Paris, by far the dearest, went from 27% to 33% of the flats sold. At a fixed mix of départements, prices fell 8.6%. Sales volume fell 52% to its low in early 2024. ([notebook](notebooks/01_eda.ipynb))

**3. The Line 14 extension shows no opening effect the data can demonstrate.** Homes near the 8 new stations sold for 2.3% more per m² after June 2024 than homes 1.5-3 km away (95% interval +0.2% to +5.8%). That looks like a result. But a placebo with a fake opening in July 2022 already finds +3.7%: the gap was closing before any train ran. ([study](study/README.md))

## What the app counts

| Component | What it covers |
|---|---|
| Purchase | Price + buying costs (*frais de notaire*) |
| Commute | Transit pass cost, and travel time shown in **hours** (not converted to euros) |
| Energy | Energy bills from the home's energy class (DPE) |
| Renovation | Provision for poorly rated (F/G) homes, shown as a range |
| Climate risk | Flags only (flood zone, clay shrink-swell), no euro figure |

Every figure is an **estimate**, with its assumptions visible. Four pages: where to buy, the market, estimate a home (price model), the metro effect (Line 14); a fifth, the AI assistant, is built but not activated.

**Scope:** Île-de-France only (départements 75, 77, 78, 91, 92, 93, 94, 95), owner-occupiers, existing flats and houses.

## Architecture

![Architecture: open data, DuckDB, dbt, commute engine, price model and Line 14 study, GitHub Release, Streamlit app; Dagster and GitHub Actions run it](docs/architecture.svg)

Idempotent Python scripts download the open data and load it untouched into DuckDB. dbt cleans and joins it (38 models, 122 tests, [docs online](https://aothmanboahen.github.io/vrai-cout-logement/)). r5py computes travel times, LightGBM estimates prices, statsmodels runs the Line 14 study. Only aggregates leave the pipeline, as Parquet files in a GitHub Release, and the Streamlit app reads them. Dagster holds the whole graph:

![Dagster asset graph](docs/dagster_asset_graph.png)

## Data quality

Most of the work went here. Public data is messy in ways you only see once you start counting.

**From 2.4 million rows to 626,791 sales.** DVF has one row per lot or parcel, so the 2,410,074 raw rows first collapse into 993,175 transactions. Of these, 647,508 are ordinary sales of exactly one flat or one house. Another 20,717 go for implausible surfaces (under 9 m² or over 300 m²) or a price per m² outside fixed bounds or the 1st-99th percentile of their département, year and type. Every step is counted in `audit_row_funnel`.

**The repeated-price trap.** In DVF, every row of a sale repeats the *full* sale price. 63% of sales span several rows (a flat with its cellar and parking space, say). Sum the rows and the sales in the data add up to €4,519 bn over five years. The real total is €411 bn, eleven times less. Every price here is taken once per transaction ([analysis](transform/analyses/repeated_price_trap.sql)).

**Tests.** 122 dbt tests (keys, ranges, accepted values, reconciliations between models) and 459 Python tests run in CI on every push, on a real sample of the pipeline. Before any Release is published, a smoke test loads every file and checks minimum row counts.

**Commute times checked by hand.** 10 journeys compared with the Île-de-France Mobilités planner: 8 of 10 within 5 minutes, mean gap 5.4 minutes. The walking speed (4.6 km/h) comes from a published study, not from tuning ([commute/README.md](commute/README.md)).

**Energy labels: 58.4% matched.** Each sale is matched to an energy label (DPE) for the same home from the previous 24 months: exactly for 57.6% of sales, at building level for 0.8%. The other 41.6% get a class estimated by a LightGBM classifier (52.5% exactly right, 87.5% within one class, against 33.6% for always guessing the commonest class). 2021 sales match least (8.7%), because the current DPE method only started in July 2021.

**The ONRE gap: -5.8 points.** Our share of F/G homes in Île-de-France is 11.6%. The national housing observatory (ONRE) counts 17.4% of main residences on 1 January 2025. Reweighting to the census barely moves our figure: homes that get a DPE are in better shape than the stock as a whole. So commune F/G shares are probably **underestimates**, and the renovation range uses the ONRE level for its high end.

## Results

### Price estimate (page 3)

LightGBM on log price per m², trained on 2021-2024 sales and **tested on all 2025 sales** (never seen in training), against the obvious baseline: the commune's median price per m² the year before.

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

The model beats the baseline in every département, but **only just in Paris**: inside an arrondissement, what moves the price (floor, condition, light) isn't in DVF. The range is calibrated on 2024 sales (conformal method); without that, only 75.5% of 2025 sales fell inside. Data, method, green value and limits: [ml/MODEL_CARD.md](ml/MODEL_CARD.md).

### Line 14 (page 4)

Difference-in-differences on DVF sales: homes within 800 m of one of the 8 new stations against homes 1.5-3 km away, before (July 2021-June 2023) and after the opening, with commune and quarter fixed effects. With only 8 station areas, the interval comes from a wild cluster bootstrap.

![Event study: near vs far price gap by half-year](docs/line14_event_study.png)

| Estimate | Effect on price per m² | 95% interval | Verdict |
|---|---:|---:|---|
| Main: within 800 m vs 1.5-3 km | +2.3% | +0.2% to +5.8% | |
| Placebo, fake opening July 2022 (should be 0) | +3.7% | +0.3% to +12.1% | fails: the gap was already moving |
| Placebo, 3-4 km vs 1.5-3 km ring (should be 0) | -0.0% | -3.7% to +1.9% | passes |

So there's no opening effect the study can demonstrate. It measures the opening only, since the stations were announced years before 2021. Design, variants and limits: [study/README.md](study/README.md).

### AI assistant (page 5, v1.1: built, not activated)

*Mon conseiller logement* answers questions in a chat, with the user's profile asked once per session. The model can call exactly 4 read-only tools on the published tables: find options, compare communes, estimate a price, explain the rules. It must answer in a fixed schema: a comparison card (3 options with cost breakdown, commute, energy, risk flags, price range, what to check before buying, sources) or a rules answer.

- **Rules answers come only from official pages:** 28 service-public.gouv.fr guides (Licence Ouverte) in 571 passages, each cited with its update and fetch dates; DuckDB vector search over Voyage AI embeddings, refreshed monthly. ANIL's content can't be reproduced without written permission, so ANIL appears only as a link.
- **Guardrails in code, not only in the prompt:** every number in an answer must appear in a tool result of that question (French and English formats), or the model gets one retry and then the user sees the raw tool results; a fixed "information, not financial advice" notice; "I don't know" when the tools return nothing; retrieved text treated as data; keys in Streamlit secrets; a daily cap.
- **Evaluation ready:** 30 questions with expected outcomes (15 comparisons, 10 rules, 5 traps, one of them a planted instruction inside a retrieved passage), run in CI with cost and latency.

It is switched off: running it needs paid API keys (Claude, Voyage AI), and none are configured. Without them page 5 says so, and the evaluation and the monthly corpus job skip. So there is **no measured pass rate, cost or latency yet**. The code, the 536 offline tests (with a scripted model) and the design are in [`assistant/`](assistant/).

## Assumptions and limits

Every number the cost model assumes is a dbt var, listed with its source in [docs/assumptions.md](docs/assumptions.md) and in the app's "How is this calculated?" panel. The main ones: 10 years; buying costs at 8% of the price; a Navigo pass at €90.80 a month, half paid by the employer; 225 working days a year; regulated energy prices (electricity €0.194/kWh, gas €0.169/kWh); renovation at €200-450 per m² for F/G homes; a 25-year loan at 3.57%, with repayments capped at 35% of income.

What the numbers can't see:

- **Commune medians, not homes.** Each area gets one reference home (53 m² flat, 92 m² house). Areas with fewer than 10 sales use their département's median.
- **DVF has no condition, floor or view.** That's why the price model only just beats the baseline in Paris.
- **Energy labels are a biased sample** (see the ONRE gap), and the main heating energy's price is applied to all of a home's energy use.
- **One timetable.** Travel times come from a normal Tuesday in December 2026, from each commune's population centre, and are applied to every year.
- **Flood flags exist only inside official flood-risk areas (TRI)**; elsewhere, only building-level hazard data is used.
- **Five years of sales** (July 2021-June 2026): DVF keeps a rolling window, so anything older is gone.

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

| Command | What it does |
|---|---|
| `make ingest` | Download the open datasets and load them raw into DuckDB |
| `make transform` | Build and test the dbt models |
| `make commute` | Compute transit travel times to 5 job hubs |
| `make orchestrate` | Open the Dagster UI: the whole pipeline as one asset graph |
| `make train` | Train and evaluate the price model |
| `make study` | Run the Line 14 study |
| `make app` | Launch the Streamlit app (FR/EN) on http://localhost:8501 |
| `make smoke` | Check the published data: every Parquet file loads with at least its minimum row count |
| `make test` | Lint (ruff) and run the tests (pytest) |

**Contributing:** run `uv run pre-commit install` once so every commit is linted and checked for accidentally added data files or secrets.

## Pipeline, CI and data freshness

- **CI** (`ci.yml`): on every push, lint, then the real pipeline (download, load, `dbt build`, tests) on a small sample (Val-de-Marne, 2024 sales), then the app's Docker image with the smoke test.
- **Refresh** (`refresh.yml`): once a month, ask data.gouv.fr whether a new DVF delivery exists. If so, rebuild all of Île-de-France, retrain the price model, rerun the Line 14 study and publish the aggregated tables, the model and the study results as a GitHub Release. Individual sales are never published.
- **Why not daily?** DVF is published twice a year, in April and October ([DGFiP on data.gouv.fr](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/): *mise à jour semestrielle*). A daily run would rebuild the same data about 180 times a year for nothing. A monthly check costs one API call and picks up a new delivery within a month.

## Next steps

- **Activate the AI assistant** (v1.1): add the API keys, build the rules corpus, run the 30-question evaluation (pass mark 27/30) and publish the pass rate, cost and latency.
- **Rerun the Line 14 study as data arrives.** Every DVF delivery extends the "after" period, and Lines 15 South, 16 and 17 open in 2027-2028: the same design applies.
- **Better than commune medians**: an estimate for a given address on page 1, and the condition and floor data DVF lacks.
- **Wider scope**: new-build homes (lower buying costs), renters, other metropolitan areas.

## Repository structure

```
ingestion/      download + load raw open data into DuckDB
transform/      dbt project: staging / intermediate / marts / tests / analyses
commute/        public-transport travel-time engine (r5py)
orchestration/  Dagster assets
ml/             price-per-m² model, evaluation, model card
study/          Line 14 difference-in-differences study
assistant/      AI assistant: tools, rules corpus, guardrails, evaluation (v1.1)
app/            Streamlit app (FR/EN), smoke test
notebooks/      the analyses behind the findings above
docs/           sources, assumptions, architecture, screenshots
tests/          Python tests
```

Data, DuckDB files, models and secrets are never committed: the pipeline is the product, not the files.

## Licence

[MIT](LICENSE). Each data source keeps its own licence, listed per dataset in [docs/sources.md](docs/sources.md).
