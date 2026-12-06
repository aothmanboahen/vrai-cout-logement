"""Train and evaluate the price-per-m² model: `make train` (= uv run python -m ml.train).

Steps:
1. Number of boosting rounds: fit on 2021-2023, early-stop on 2024 (the 2025
   test year is never used to choose anything).
2. Hold-out test: fit on 2021-2024 with those rounds, predict 2025. Compare
   with the baseline (last year's commune median) and check the 10-90% range.
3. Green value: on 2025 sales with a real DPE, the estimate with the label set
   to A-B vs F-G, all other features unchanged.
4. App model: same settings, refit on every year (July 2021 - June 2026).

Writes the models to ml/models/ (git-ignored, published in the export Release,
D74) and the aggregated results to ml/results/ (committed).
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

from ml.features import (
    CATEGORICAL,
    FEATURES,
    REPO_ROOT,
    TARGET,
    as_categories,
    at_commune_centre,
    build_features,
    load_communes,
    load_sales,
    min_sales_for_median,
    previous_year_median,
    yearly_medians,
)

log = logging.getLogger(__name__)

WAREHOUSE = REPO_ROOT / "data" / "dvf.duckdb"
MODEL_DIR = REPO_ROOT / "ml" / "models"
RESULTS_DIR = REPO_ROOT / "ml" / "results"

TRAIN_YEARS = (2021, 2022, 2023, 2024)
TEST_YEAR = 2025
QUANTILES = {"low": 0.1, "high": 0.9}  # the range should hold ~80% of sales
TARGET_COVERAGE = 0.8
MODEL_FILES = {"estimate": "price_model_estimate.txt", "low": "price_model_low.txt",
               "high": "price_model_high.txt"}  # fmt: skip
COMMUNES_FILE = "price_model_communes.parquet"
META_FILE = "price_model.json"

# Fixed, not tuned on the test year. min_data_in_leaf: every leaf value is an
# average over at least 20 sales, so the published model holds no single sale (D74).
PARAMS: dict[str, Any] = {
    "learning_rate": 0.05,
    "num_leaves": 127,
    "min_data_in_leaf": 20,
    "feature_fraction": 0.9,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "cat_smooth": 10.0,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 4,
    "seed": 42,
    "verbose": -1,
}
MAX_ROUNDS = 1000  # D80: beyond this the 90% model gained <1% and grew 5x
EARLY_STOPPING = 100


def objective(kind: str) -> dict[str, Any]:
    """LightGBM objective for the estimate (squared error on the log) or a quantile."""
    if kind == "estimate":
        return {"objective": "regression", "metric": "l2"}
    return {"objective": "quantile", "alpha": QUANTILES[kind], "metric": "quantile"}


def fit(
    kind: str,
    train: pd.DataFrame,
    *,
    valid: pd.DataFrame | None = None,
    rounds: int | None = None,
    params: dict[str, Any] | None = None,
) -> lgb.Booster:
    """Fit one model on log(€/m²). With `valid`: early stopping; else exactly `rounds`."""
    p = {**(params or PARAMS), **objective(kind)}
    data = lgb.Dataset(train[FEATURES], train[TARGET], categorical_feature=CATEGORICAL)
    if valid is None:
        return lgb.train(p, data, num_boost_round=rounds or 100)
    vdata = lgb.Dataset(valid[FEATURES], valid[TARGET], reference=data)
    history: dict[str, Any] = {}
    model = lgb.train(
        p,
        data,
        num_boost_round=MAX_ROUNDS,
        valid_sets=[vdata],
        callbacks=[
            lgb.early_stopping(EARLY_STOPPING, verbose=False),
            lgb.record_evaluation(history),
        ],
    )
    curve = next(iter(history["valid_0"].values()))  # validation loss per round
    marks = sorted({r for r in (100, 250, 500, 1000) if r <= len(curve)} | {len(curve)})
    log.info(
        "%s validation loss: %s",
        kind,
        ", ".join(f"{r}: {curve[r - 1]:.5f}" for r in marks),
    )
    return model


def predict(
    models: dict[str, lgb.Booster], frame: pd.DataFrame, margin: float = 0.0
) -> pd.DataFrame:
    """Estimate and range in €/m².

    The range is the 10th-90th percentile models widened by `margin` (in log
    units, from `conformal_margin`). Quantile models are fitted separately and
    can cross: the range is also widened to always contain the estimate.
    """
    log_pred = {kind: m.predict(frame[FEATURES]) for kind, m in models.items()}
    estimate = np.exp(log_pred["estimate"])
    low = np.minimum(np.exp(log_pred["low"] - margin), estimate)
    high = np.maximum(np.exp(log_pred["high"] + margin), estimate)
    return pd.DataFrame({"estimate": estimate, "low": low, "high": high}, index=frame.index)


def conformal_margin(
    actual: pd.Series, low: pd.Series, high: pd.Series, coverage: float = TARGET_COVERAGE
) -> float:
    """How far (log units) to widen [low, high] so that `coverage` of these sales fall inside.

    Conformalized quantile regression (Romano, Patterson and Candès, 2019): the
    score of a sale is how far it lies outside its range (negative when inside);
    the margin is the finite-sample `coverage` quantile of the scores. Negative
    when the range was too wide. Computed on 2024, never on the 2025 test.
    """
    log_y, log_low, log_high = np.log(actual), np.log(low), np.log(high)
    scores = np.maximum(log_low - log_y, log_y - log_high)
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)
    return float(np.quantile(scores, level, method="higher"))


def baseline(test: pd.DataFrame, history: pd.DataFrame, min_sales: int) -> pd.Series:
    """Last year's median €/m² of the commune (and type); the département's when too few sales.

    `history` holds only the sales the model may see (training years).
    """
    commune = previous_year_median(test, yearly_medians(history, min_sales))
    dept = (
        history.groupby(["department_code", "property_type", "sale_year"], observed=True)[
            "price_per_m2"
        ]
        .median()
        .rename("dept_m2")
        .reset_index()
    )
    dept["sale_year"] += 1
    keys = test[["department_code", "property_type", "sale_year"]].astype(
        {"department_code": str, "property_type": str}
    )
    fallback = keys.merge(dept, on=["department_code", "property_type", "sale_year"], how="left")
    return commune.fillna(pd.Series(fallback["dept_m2"].to_numpy(), index=test.index))


def errors(actual: pd.Series, predicted: pd.Series) -> dict[str, float]:
    """Median absolute error (€/m²) and median absolute % error, with the row count."""
    gap = (predicted - actual).abs()
    return {
        "sales": int(len(actual)),
        "median_abs_error_m2": float(gap.median()),
        "median_pct_error": float(100 * (gap / actual).median()),
    }


def coverage(actual: pd.Series, low: pd.Series, high: pd.Series) -> float:
    """Share (%) of sales whose real price/m² falls inside [low, high]."""
    return float(100 * ((actual >= low) & (actual <= high)).mean())


def error_table(test: pd.DataFrame, pred: pd.DataFrame, base: pd.Series) -> list[dict[str, Any]]:
    """Model vs baseline per département and overall, with range coverage."""
    rows = []
    groups = [("Île-de-France", test.index)] + [
        (code, idx) for code, idx in test.groupby("department_code", observed=True).groups.items()
    ]
    for area, idx in groups:
        actual = test.loc[idx, "price_per_m2"]
        model = errors(actual, pred.loc[idx, "estimate"])
        base_err = errors(actual, base.loc[idx])
        rows.append(
            {
                "area": str(area),
                "sales": model["sales"],
                "model_median_abs_error_m2": model["median_abs_error_m2"],
                "model_median_pct_error": model["median_pct_error"],
                "baseline_median_abs_error_m2": base_err["median_abs_error_m2"],
                "baseline_median_pct_error": base_err["median_pct_error"],
                "range_coverage_pct": coverage(actual, pred.loc[idx, "low"], pred.loc[idx, "high"]),
            }
        )
    return rows


def green_value(model: lgb.Booster, test: pd.DataFrame) -> list[dict[str, Any]]:
    """Estimated premium of an A-B label over F-G, everything else unchanged.

    Only sales whose label comes from a real DPE (not the estimate). For each
    sale: mean estimate with A and B over mean estimate with F and G. Reported
    per property type as the median and the 25-75% spread across sales. It is
    an association learned by the model, not a proven cause: the label also
    tracks things DVF does not record (renovation, condition).
    """
    real = test[test["energy_source"].astype(str) != "estimated"]
    out = []
    for ptype, rows in real.groupby("property_type", observed=True):
        by_class = {}
        for label in ("A", "B", "F", "G"):
            variant = rows.copy()
            variant["energy_class"] = pd.Categorical(
                [label] * len(rows), categories=rows["energy_class"].cat.categories
            )
            by_class[label] = np.exp(model.predict(variant[FEATURES]))
        premium = 100 * ((by_class["A"] + by_class["B"]) / (by_class["F"] + by_class["G"]) - 1)
        out.append(
            {
                "property_type": str(ptype),
                "sales": int(len(rows)),
                "median_premium_pct": float(np.median(premium)),
                "p25_premium_pct": float(np.percentile(premium, 25)),
                "p75_premium_pct": float(np.percentile(premium, 75)),
            }
        )
    return out


@dataclass
class Holdout:
    """Everything measured on the 2025 test year."""

    rounds: dict[str, int]
    margins: dict[str, float]  # D81: range calibration on 2024, exact location / commune centre
    raw_coverage: dict[str, float]  # 2025 coverage before calibration
    table: list[dict[str, Any]]
    centre: dict[str, float]
    green: list[dict[str, Any]]
    importance: dict[str, float]


def holdout(sales: pd.DataFrame, communes: pd.DataFrame, min_sales: int) -> Holdout:
    """Choose rounds on 2024, fit 2021-2024, evaluate on 2025 (nothing from 2025 is seen)."""
    history = sales[sales["sale_year"].isin(TRAIN_YEARS)]
    medians = yearly_medians(history, min_sales)  # training years only
    train = build_features(history, communes, medians)
    test = build_features(sales[sales["sale_year"] == TEST_YEAR], communes, medians)

    tune_fit = train[train["sale_year"] < TRAIN_YEARS[-1]]
    tune_valid = train[train["sale_year"] == TRAIN_YEARS[-1]]
    rounds, tuned = {}, {}
    for kind in MODEL_FILES:
        tuned[kind] = fit(kind, tune_fit, valid=tune_valid)
        rounds[kind] = tuned[kind].best_iteration or MAX_ROUNDS
        log.info("%s: %d rounds (early stopping on %d)", kind, rounds[kind], TRAIN_YEARS[-1])

    # range calibration on 2024 (models fitted on 2021-2023), per location mode
    actual_2024 = tune_valid["price_per_m2"]
    margins = {}
    for mode, frame in (("exact", tune_valid), ("centre", at_commune_centre(tune_valid))):
        raw = predict(tuned, frame)
        margins[mode] = conformal_margin(actual_2024, raw["low"], raw["high"])
        log.info("range margin (%s location): %.4f log units", mode, margins[mode])

    models = {kind: fit(kind, train, rounds=rounds[kind]) for kind in MODEL_FILES}
    raw_pred = predict(models, test)
    test_centre = at_commune_centre(test)
    raw_centre = predict(models, test_centre)
    raw_coverage = {
        "exact": coverage(test["price_per_m2"], raw_pred["low"], raw_pred["high"]),
        "centre": coverage(test["price_per_m2"], raw_centre["low"], raw_centre["high"]),
    }
    pred = predict(models, test, margins["exact"])
    base = baseline(test, history, min_sales)
    table = error_table(test, pred, base)

    centre_pred = predict(models, test_centre, margins["centre"])
    centre = {
        **errors(test["price_per_m2"], centre_pred["estimate"]),
        "range_coverage_pct": coverage(
            test["price_per_m2"], centre_pred["low"], centre_pred["high"]
        ),
    }
    gain = models["estimate"].feature_importance("gain")
    importance = dict(
        sorted(zip(FEATURES, 100 * gain / gain.sum(), strict=True), key=lambda kv: -kv[1])
    )
    green = green_value(models["estimate"], test)
    return Holdout(rounds, margins, raw_coverage, table, centre, green, importance)


def commune_inputs(
    sales: pd.DataFrame, communes: pd.DataFrame, min_sales: int, year: int
) -> pd.DataFrame:
    """Per commune x type: what page 3 feeds the model besides the user's answers.

    Aggregates only (Insee data, population centre, and a yearly median over at
    least `min_sales` sales, D65): published with the model.
    """
    grid = communes.merge(pd.DataFrame({"property_type": ["flat", "house"]}), how="cross")
    grid["commune_prev_year_median_m2"] = previous_year_median(
        grid.assign(sale_year=year), yearly_medians(sales, min_sales), prediction_year=year
    )
    return grid


def write_results(meta: dict[str, Any], result: Holdout) -> None:
    """Aggregated hold-out results to ml/results/ (committed), as soon as they exist."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    results = {
        **meta,
        "rounds": result.rounds,
        "range_margin_log": result.margins,
        "range_coverage_before_calibration_pct": result.raw_coverage,
        "errors": result.table,
        "commune_centre_mode": result.centre,
        "green_value": result.green,
        "feature_importance_gain_pct": result.importance,
    }
    (RESULTS_DIR / "metrics.json").write_text(json.dumps(results, indent=2) + "\n", "utf-8")
    (RESULTS_DIR / "errors.md").write_text(markdown_table(result.table), encoding="utf-8")


def write_models(
    models: dict[str, lgb.Booster],
    inputs: pd.DataFrame,
    meta: dict[str, Any],
    result: Holdout,
) -> None:
    """App models, their per-commune inputs and metadata to ml/models/ (published, D74)."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for kind, model in models.items():
        model.save_model(str(MODEL_DIR / MODEL_FILES[kind]))
    inputs.to_parquet(MODEL_DIR / COMMUNES_FILE, index=False)
    # page 3 quotes the measured accuracy of its own mode (commune centre)
    app_meta = {
        **meta,
        "range_margin_log": result.margins["centre"],  # page 3 places homes at the centre
        "test_overall": result.table[0],
        "test_commune_centre": result.centre,
    }
    (MODEL_DIR / META_FILE).write_text(json.dumps(app_meta, indent=2) + "\n", encoding="utf-8")


def app_inputs(
    sales: pd.DataFrame, communes: pd.DataFrame, min_sales: int
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Page 3's per-commune inputs, dated at the latest sale (the app model's 'now')."""
    last = pd.Timestamp(sales["sale_date"].max())
    inputs = commune_inputs(sales, communes, min_sales, last.year).assign(
        sale_year=last.year, sale_month=last.month
    )
    return as_categories(inputs, communes), last


def published_files() -> tuple[Path, ...]:
    """What the export Release carries for page 3: the 3 models, their inputs, the metadata."""
    names = (*MODEL_FILES.values(), COMMUNES_FILE, META_FILE)
    return tuple(MODEL_DIR / name for name in names)


def markdown_table(table: list[dict[str, Any]]) -> str:
    """The README error table: model vs baseline on 2025 sales, per département."""
    lines = [
        "| Area | 2025 sales | Model: median error | Baseline: median error "
        "| Sales inside the 10-90% range |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in table:
        lines.append(
            f"| {r['area']} | {r['sales']:,} "
            f"| {r['model_median_abs_error_m2']:,.0f} €/m² ({r['model_median_pct_error']:.1f}%) "
            f"| {r['baseline_median_abs_error_m2']:,.0f} €/m² "
            f"({r['baseline_median_pct_error']:.1f}%) "
            f"| {r['range_coverage_pct']:.1f}% |"
        )
    return "\n".join(lines) + "\n"


def main(warehouse: Path = WAREHOUSE) -> dict[str, Any]:
    """Train, evaluate, refit for the app and write every output. Returns the metadata."""
    con = duckdb.connect(str(warehouse), read_only=True)
    try:
        sales, communes = load_sales(con), load_communes(con)
    finally:
        con.close()
    min_sales = min_sales_for_median()
    last = pd.Timestamp(sales["sale_date"].max())
    meta = {
        "trained_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "holdout": {"train_years": list(TRAIN_YEARS), "test_year": TEST_YEAR},
        "app_model_sales": f"{sales['sale_date'].min():%Y-%m-%d} to {last:%Y-%m-%d}",
        "app_prediction_date": {"year": int(last.year), "month": int(last.month)},
        "sales_used": {
            "holdout_train": int(sales["sale_year"].isin(TRAIN_YEARS).sum()),
            "holdout_test": int((sales["sale_year"] == TEST_YEAR).sum()),
            "app_model": int(len(sales)),
        },
        "quantiles": QUANTILES,
        "features": FEATURES,
        "params": PARAMS,
        "min_sales_for_median": min_sales,
    }
    result = holdout(sales, communes, min_sales)
    write_results(meta, result)

    # app model: every year, same rounds (D76)
    everything = build_features(sales, communes, yearly_medians(sales, min_sales))
    models = {kind: fit(kind, everything, rounds=result.rounds[kind]) for kind in MODEL_FILES}
    inputs, _ = app_inputs(sales, communes, min_sales)
    write_models(models, inputs, meta, result)
    return meta


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    main()
    print((RESULTS_DIR / "errors.md").read_text(encoding="utf-8"))
