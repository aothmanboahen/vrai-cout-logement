# app/

Streamlit app, French and English, four pages:

| Page | What it does |
|---|---|
| **Où puis-je vraiment acheter ?** | Salary, deposit, rate, job hub, type, size, maximum commute → map of the true 10-year cost, the 10 cheapest areas with a cost breakdown and risk flags, and every assumption in "How is this calculated?" |
| **Le marché** | Price per m² by département over time, sales volume, flats vs houses, and 3 findings from [`notebooks/01_eda.ipynb`](../notebooks/01_eda.ipynb) |
| **Estimer un bien** | Price estimate for a described home (commune, type, size, rooms, energy label): estimate, 10-90% range calibrated on 2024, the 2025 test accuracy, and a SHAP chart of what pushes the price up or down. Model files from the same Release (D74-D76); see `ml/MODEL_CARD.md` |
| **L'effet métro** | The Line 14 study: finding sentence chosen from the numbers (effect, or no demonstrable effect when a placebo fails), event-study chart, raw near/far prices, placebo and robustness table, the 8 stations, method and limits. Results from the same Release (D85); see `study/README.md` |

```bash
make app                                          # data from the latest export Release on GitHub, then open the URL below
VCL_APP_DATA_DIR=data/export make app             # data from a local export (offline)
```

Open http://localhost:8501 (add `?lang=en` for English).

## How it works

- **Data**: only the aggregated Parquet files of the Release marked Latest, always the newest `export-dvf-*` (`data.py`), downloaded through github.com links, not the rate-limited GitHub API (D106), cached for 6 hours with `st.cache_data`. The app never reads the warehouse, so it shows exactly what anyone can download (D58).
- **Costs** (`costs.py`): dbt's `mart_true_cost` is computed for one reference home, the nearest hub and one salary. The app redoes the same arithmetic for the user's choices from the published per-m² ingredients. Assumptions are read from `transform/dbt_project.yml`, and `tests/test_app.py` checks that the app reproduces `mart_true_cost` exactly on dbt's defaults.
- **Not in the cost**: loan interest (the rate only sets how much one can borrow) and climate risk (flags only, never a euro figure). Commute time is shown in hours, never in euros.
- **Strings** (`i18n.py`): every visible text in both languages; a test checks they have the same keys and placeholders.
- **Charts** (`style.py`): colours from a validated colour-blind-safe palette, light theme only; every chart has a table view.
