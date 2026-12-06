"""Price model (ml/): features, no look-ahead, metrics, baseline, range, training smoke test."""

import numpy as np
import pandas as pd
import pytest

from ml import train
from ml.features import (
    FEATURES,
    PARIS_CENTRE_LAT,
    PARIS_CENTRE_LON,
    TARGET,
    as_categories,
    at_commune_centre,
    build_features,
    distance_km,
    previous_year_median,
    yearly_medians,
)

COMMUNES = pd.DataFrame(
    {
        "commune_code": ["75101", "94017"],
        "commune_name": ["Paris 1er", "Champigny-sur-Marne"],
        "department_code": ["75", "94"],
        "median_living_standard_eur": [40000.0, 22000.0],
        "centre_longitude": [2.3400, 2.5150],
        "centre_latitude": [48.8620, 48.8170],
    }
)


def _sales(rows: list[tuple[str, str, int, float]]) -> pd.DataFrame:
    """Sales from (commune, type, year, €/m²) tuples, other columns filled in."""
    df = pd.DataFrame(rows, columns=["commune_code", "property_type", "sale_year", "price_per_m2"])
    n = len(df)
    return df.assign(
        mutation_id=[f"m{i}" for i in range(n)],
        sale_date=pd.to_datetime(df["sale_year"].astype(str) + "-06-15"),
        sale_month=6,
        department_code=df["commune_code"].str[:2],
        surface_m2=50.0,
        main_rooms=2,
        energy_class="D",
        energy_source="dpe_exact",
        longitude=np.nan,
        latitude=np.nan,
    )


def test_distance_to_paris_centre() -> None:
    # 0 at the Point zéro; Paris -> Champigny centre is about 13 km
    assert distance_km(
        pd.Series([PARIS_CENTRE_LON]), pd.Series([PARIS_CENTRE_LAT]), PARIS_CENTRE_LON,
        PARIS_CENTRE_LAT,
    ).iloc[0] == pytest.approx(0)  # fmt: skip
    km = distance_km(pd.Series([2.5150]), pd.Series([48.8170]), PARIS_CENTRE_LON, PARIS_CENTRE_LAT)
    assert 12 < km.iloc[0] < 14


def test_yearly_medians_hide_small_samples() -> None:
    sales = _sales([("94017", "flat", 2024, 4000.0)] * 9 + [("75101", "flat", 2024, 10000.0)] * 10)
    med = yearly_medians(sales, min_sales=10).set_index("commune_code")["median_m2"]
    assert np.isnan(med["94017"])  # 9 sales: not published (D65)
    assert med["75101"] == 10000.0


def test_previous_year_median_only_looks_back() -> None:
    sales = _sales(
        [("75101", "flat", 2024, 10000.0)] * 10 + [("75101", "flat", 2025, 99999.0)] * 10
    )
    med = yearly_medians(sales, min_sales=10)
    prev = previous_year_median(sales, med)
    # 2025 sales see 2024's median, never their own year's
    assert (prev[sales["sale_year"] == 2025] == 10000.0).all()
    assert prev[sales["sale_year"] == 2024].isna().all()  # no 2023 data
    # app mode: a prediction year picks the year before it
    assert previous_year_median(sales.head(1), med, prediction_year=2025).iloc[0] == 10000.0


def test_build_features_fills_location_and_types() -> None:
    sales = _sales([("94017", "house", 2024, 3500.0)] * 3)
    frame = build_features(sales, COMMUNES, yearly_medians(sales, 10))
    assert list(frame[FEATURES].columns) == FEATURES
    assert frame["latitude"].eq(48.8170).all()  # missing coordinates -> population centre
    assert frame[TARGET].iloc[0] == pytest.approx(np.log(3500.0))
    assert frame["commune_code"].dtype == "category"
    assert list(frame["energy_class"].cat.categories) == list("ABCDEFG")
    moved = at_commune_centre(frame.assign(latitude=49.0))
    assert moved["latitude"].eq(48.8170).all()


def test_errors_and_coverage() -> None:
    actual = pd.Series([1000.0, 2000.0, 4000.0])
    pred = pd.Series([1100.0, 1800.0, 4000.0])
    e = train.errors(actual, pred)
    assert e["median_abs_error_m2"] == 100.0
    assert e["median_pct_error"] == pytest.approx(10.0)
    low, high = pred * 0.95, pred * 1.05
    assert train.coverage(actual, low, high) == pytest.approx(100 / 3)


def test_baseline_falls_back_to_departement() -> None:
    history = _sales(
        [("75101", "flat", 2024, 10000.0)] * 10 + [("94017", "flat", 2024, 4000.0)] * 3
    )
    test = as_categories(_sales([("75101", "flat", 2025, 0.0), ("94017", "flat", 2025, 0.0)]),
                         COMMUNES)  # fmt: skip
    base = train.baseline(test, history, min_sales=10)
    assert base.tolist() == [10000.0, 4000.0]  # 94017: 3 sales, département median instead


def test_predict_range_always_contains_estimate() -> None:
    class Fixed:
        def __init__(self, value: float) -> None:
            self.value = value

        def predict(self, frame: pd.DataFrame) -> np.ndarray:
            return np.full(len(frame), np.log(self.value))

    frame = pd.DataFrame({f: [0] for f in FEATURES})
    # crossed quantiles (low above the estimate) are widened around it
    out = train.predict({"estimate": Fixed(5000), "low": Fixed(5200), "high": Fixed(4900)}, frame)
    assert out.iloc[0].tolist() == pytest.approx([5000, 5000, 5000])


def test_training_learns_and_beats_baseline_on_synthetic_data() -> None:
    """Smoke test: a tiny market where price depends on surface; the model must find it."""
    rng = np.random.default_rng(0)
    rows = []
    for year in (2023, 2024, 2025):
        for commune, level in (("75101", 10000.0), ("94017", 4000.0)):
            surface = rng.uniform(20, 120, 300)
            price = level * (1.3 - surface / 200) * rng.lognormal(0, 0.05, 300)
            rows.append(
                _sales([(commune, "flat", year, p) for p in price]).assign(surface_m2=surface)
            )
    sales = pd.concat(rows, ignore_index=True)
    sales["mutation_id"] = [f"m{i}" for i in range(len(sales))]
    history = sales[sales["sale_year"] < 2025]
    med = yearly_medians(history, 10)
    fit_frame = build_features(history, COMMUNES, med)
    test = build_features(sales[sales["sale_year"] == 2025], COMMUNES, med)
    params = {**train.PARAMS, "num_threads": 1, "min_data_in_leaf": 20}
    models = {k: train.fit(k, fit_frame, rounds=200, params=params) for k in train.MODEL_FILES}
    pred = train.predict(models, test)
    table = train.error_table(test, pred, train.baseline(test, history, 10))
    overall = table[0]
    assert overall["area"] == "Île-de-France"
    assert overall["model_median_pct_error"] < overall["baseline_median_pct_error"]
    assert 60 < overall["range_coverage_pct"] < 98
    green = train.green_value(models["estimate"], test)
    assert green[0]["property_type"] == "flat" and green[0]["sales"] == 600
    assert "| Île-de-France | 600 |" in train.markdown_table(table)


def test_conformal_margin_reaches_the_target_coverage() -> None:
    rng = np.random.default_rng(3)
    actual = pd.Series(np.exp(rng.normal(8, 0.3, 5000)))
    centre = np.exp(8.0)
    # a range far too narrow: the margin must widen it to ~80%, and only that much
    low, high = pd.Series(np.full(5000, centre * 0.95)), pd.Series(np.full(5000, centre * 1.05))
    margin = train.conformal_margin(actual, low, high, coverage=0.8)
    assert margin > 0
    widened_low, widened_high = low * np.exp(-margin), high * np.exp(margin)
    assert 80 <= train.coverage(actual, widened_low, widened_high) < 81
    # a range far too wide gets a negative margin (narrowed)
    assert train.conformal_margin(actual, low / 10, high * 10, coverage=0.8) < 0
