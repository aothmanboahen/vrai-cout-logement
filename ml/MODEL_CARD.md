# Model card: price per m² in Île-de-France

Numbers below come from `ml/results/metrics.json`, written by `make train` (run of 2026-12-06). Decisions D74-D81 in [PROGRESS.md](../PROGRESS.md) explain each choice.

## What it does

Estimates the price per m² of an existing flat or house in Île-de-France, with a range meant to hold 8 sales out of 10, and explains the estimate with SHAP values. It powers page 3 of the app ("Estimer un bien").

**It is not a valuation.** It knows what DVF records about a sale (place, size, rooms, type, date) plus the energy label, and nothing about condition, floor, view or works.

## Data

| | |
|---|---|
| Sales | `marts.fct_sales`: cleaned sales of existing homes from DVF (DGFiP, Etalab), July 2021 - June 2026, 626,791 sales. Cleaning rules: [dbt docs](https://aothmanboahen.github.io/vrai-cout-logement/) |
| Energy label | The home's own DPE or its building's (361,256 + 4,830 sales), otherwise a LightGBM estimate (260,705 sales); a feature says which |
| Area data | Insee Filosofi median living standard; population centre from the Insee 200 m grid |
| Split | **Train 2021-2024** (448,920 sales; 2021 starts in July), **test 2025** (120,909 sales) |

## Features

Surface, main rooms, flat/house, commune (1,285 areas: communes and Paris arrondissements), département, latitude and longitude, sale year and month, distance to Paris centre (Point zéro, parvis Notre-Dame), commune median living standard, energy class and its source (own DPE / building DPE / estimated), and the **commune's median price per m² of the previous year only** (same commune and type, at least 10 sales, otherwise empty).

Nothing from the test year reaches the features: a 2025 sale sees 2024 medians computed from training sales only.

## Method

- Target: log(price per m²). Three LightGBM models: the estimate (squared error) and the 10th and 90th percentiles (quantile loss).
- Fixed hyperparameters (`ml/train.py`), no search. Rounds per model chosen by early stopping on 2024 with models fitted on 2021-2023, capped at 1,000 (D78, D80): estimate 998, 10th percentile 221, 90th percentile 1,000.
- **Range calibration (D81).** The quantile models alone put only 75.5% of 2025 sales inside their range: trained on past years, they are over-confident about a new one. The range is widened by a margin measured on 2024 (conformalized quantile regression, Romano, Patterson and Candès, 2019): +0.031 in log units (about 3%) on each side with exact locations, +0.044 at the commune centre.
- **Baseline to beat:** last year's median price per m² of the commune and type; the département's when the commune had fewer than 10 sales.
- SHAP: LightGBM's built-in TreeSHAP (D79). Page 3 groups the 14 features into 8 readable factors.

## Results on 2025 (never seen in training)

Median absolute error, in €/m² and in % of the real price; range coverage after calibration.

| Area | 2025 sales | Model: median error | Baseline: median error | Sales inside the 10-90% range |
|---|---:|---:|---:|---:|
| Île-de-France | 120,909 | 579 €/m² (12.3%) | 747 €/m² (15.1%) | 81.5% |
| 75 Paris | 28,600 | 1,278 €/m² (13.3%) | 1,314 €/m² (13.4%) | 81.7% |
| 77 Seine-et-Marne | 13,385 | 354 €/m² (11.8%) | 498 €/m² (15.9%) | 81.2% |
| 78 Yvelines | 13,606 | 452 €/m² (11.9%) | 628 €/m² (16.0%) | 81.9% |
| 91 Essonne | 12,236 | 339 €/m² (11.1%) | 497 €/m² (15.8%) | 83.1% |
| 92 Hauts-de-Seine | 17,679 | 809 €/m² (12.6%) | 934 €/m² (14.1%) | 81.6% |
| 93 Seine-Saint-Denis | 11,707 | 498 €/m² (12.9%) | 714 €/m² (17.6%) | 81.0% |
| 94 Val-de-Marne | 12,886 | 564 €/m² (12.1%) | 732 €/m² (15.3%) | 80.1% |
| 95 Val-d'Oise | 10,810 | 377 €/m² (11.5%) | 550 €/m² (16.4%) | 80.6% |

- The model **beats the baseline in every département**: by 3.2 to 4.9 points in the outer départements (77, 78, 91, 93, 94, 95), by 1.5 in Hauts-de-Seine (92).
- **In Paris it barely does** (13.3% vs 13.4%). Within an arrondissement, what moves the price (floor, light, condition, building quality) is not in DVF, so knowing last year's median already gets most of what these features can say.
- **Page 3's mode (home placed at the commune's population centre, D75):** median error 13.2% (628 €/m²), 81.4% of sales inside the range. This is the accuracy the page quotes.
- Half of the sales are estimated within about 12%; the other half are further off. The range is the honest answer for a single home.

Most of the model's gain comes from where the home is: commune 61%, last year's commune median 18%, département 6%, distance to Paris 5%, surface 4% (share of total split gain).

## Green value (D77)

On 2025 sales whose label comes from a real DPE, the estimate with the label set to A or B compared with F or G, everything else unchanged:

| Type | Sales | Median premium A-B vs F-G | 25-75% of sales |
|---|---:|---:|---:|
| Flats | 62,707 | +18.4% | +12.9% to +25.1% |
| Houses | 27,135 | +24.6% | +19.3% to +30.9% |

**Read this as an association, not the effect of the label alone.** The model has no construction year or condition: a well-rated home is often a newer or renovated one, and the premium includes that. It is an upper bound on what the label itself is worth rather than a measure of it.

## Limits

- **No condition, floor, view, parking, outdoor space or works**: DVF does not record them. Two homes identical for the model can sell at very different prices.
- **Location at commune level on page 3**: inside a large commune or an arrondissement, streets differ more than the model can see in that mode.
- **Nominal prices**, not adjusted for inflation. Trees cannot extrapolate: the estimate for a date after the training data uses the latest year's level.
- **Sales, not listings**: DVF has the agreed price; it lags the market by a few months.
- **Small markets**: communes with few sales get no previous-year median; the model leans on the département and location, and the range is wider.
- **The app model is refit on every sale up to June 2026** (D76) with the same settings and rounds. It was not itself tested on unseen data; the 2025 figures above measure the same recipe trained one year earlier.
- **Estimated energy labels** (42% of sales) are themselves estimates; their uncertainty is not carried into the price range.

## Privacy

The model files are published in the export Release (D74). Each leaf of each tree is an average over at least 20 sales (`min_data_in_leaf`), so no file holds a single sale. The per-commune inputs published with them are aggregates with the same small-sample rule as the public marts (D65). Individual sales (`fct_sales`) are never published (D58).

## Reproduce

`make train` (needs the warehouse built by `make transform`). Deterministic: fixed seed, `deterministic=True`, 4 threads. It also runs in the Dagster graph (`ml/price_model`) before the export, so every refresh retrains it.
