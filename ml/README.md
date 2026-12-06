# ml/

Price-per-m² model behind page 3 of the app. Read [MODEL_CARD.md](MODEL_CARD.md) for the data, method, results and limits.

| File | What it does |
|---|---|
| `features.py` | Builds the model's features from `marts.fct_sales` and `marts.dim_commune`; the same functions build page 3's input row |
| `train.py` | Chooses rounds on 2024, tests on 2025 against the baseline, calibrates the range, measures the green value, refits on every year for the app |
| `results/` | Aggregated results (committed): `metrics.json`, `errors.md` (the README table) |
| `models/` | The app's 3 LightGBM models + per-commune inputs + metadata (git-ignored, published in the export Release, D74) |

Run with `make train` (about 20 minutes on a laptop; needs the warehouse from `make transform`). Dagster runs it as the `ml/price_model` asset before the export.
