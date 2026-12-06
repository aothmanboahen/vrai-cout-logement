"""App logic: costs (vs dbt mart_true_cost), budget, ranking, Release choice, strings."""

import re
import string
from pathlib import Path

import pandas as pd
import pytest

from app.costs import Assumptions, Inputs, dbt_vars, max_loan, top_areas, true_costs
from app.data import boundaries_geojson, latest_release
from app.i18n import STRINGS

EXPORT = Path("data/export")
A = Assumptions.from_dbt()


def _inputs(**overrides) -> Inputs:
    v = dbt_vars()
    base = {
        "net_salary_eur_month": v["net_salary_eur_month"],
        "deposit_eur": 0,
        "loan_rate_annual": v["loan_rate_annual"],
        "hub_id": "chatelet",
        "surface_m2": 50,
        "max_commute_minutes": 60,
        "property_type": "flat",
    }
    return Inputs(**{**base, **overrides})


@pytest.mark.skipif(not (EXPORT / "mart_true_cost.parquet").exists(), reason="no local export")
@pytest.mark.parametrize("ptype", ["flat", "house"])
def test_app_reproduces_dbt_true_cost_on_its_defaults(ptype: str) -> None:
    # same home (reference surface), same hub rule (nearest), same salary and rate
    tc = pd.read_parquet(EXPORT / "mart_true_cost.parquet")
    commute = pd.read_parquet(EXPORT / "mart_commute.parquet")
    dbt = tc[tc["property_type"] == ptype].set_index("commune_code").sort_index()
    surface = dbt["reference_surface_m2"].iloc[0]
    app = (
        true_costs(
            tc, commute, _inputs(surface_m2=surface, property_type=ptype), A, nearest_hub=True
        )
        .set_index("commune_code")
        .sort_index()
    )
    pairs = {
        "purchase_eur": "purchase_price_eur",
        "buying_costs_eur": "buying_costs_eur",
        "commute_eur": "commute_money_eur",
        "commute_hours": "commute_time_hours",
        "energy_eur": "energy_cost_eur",
        "renovation_low_eur": "renovation_provision_low_eur",
        "renovation_high_eur": "renovation_provision_high_eur",
        "total_low_eur": "true_cost_low_eur",
        "total_high_eur": "true_cost_high_eur",
    }
    for mine, theirs in pairs.items():
        pd.testing.assert_series_equal(app[mine], dbt[theirs], check_names=False, rtol=1e-9)
    assert app["budget_eur"].iloc[0] == pytest.approx(dbt["max_loan_eur"].iloc[0])
    assert (app["is_affordable"] == dbt["is_affordable_without_deposit"]).all()


def test_max_loan_is_the_annuity_formula() -> None:
    # 2,600 x 35% = 910 a month, 25 years at 3.57%: standard annuity present value
    r, n = 0.0357 / 12, 300
    assert max_loan(2600, 0.0357, A) == pytest.approx(910 * (1 - (1 + r) ** -n) / r)
    assert max_loan(2600, 0.0, A) == pytest.approx(910 * 300)  # zero rate: no interest


def _toy() -> tuple[pd.DataFrame, pd.DataFrame]:
    tc = pd.DataFrame(
        {
            "commune_code": ["A", "B", "C"],
            "property_type": "flat",
            "median_price_m2": [3000.0, 5000.0, 2000.0],
            "expected_kwh_m2_year": 150.0,
            "expected_price_eur_per_kwh": 0.15,
            "fg_range_low": 0.1,
            "fg_range_high": 0.2,
        }
    )
    commute = pd.DataFrame(
        {
            "commune_code": ["A", "B", "C", "A", "B", "C"],
            "hub_id": ["chatelet"] * 3 + ["la_defense"] * 3,
            "travel_time_minutes": [40.0, 20.0, None, 90.0, 30.0, 50.0],
        }
    )
    return tc, commute


def test_deposit_raises_the_budget_and_commute_filters() -> None:
    tc, commute = _toy()
    poor = true_costs(tc, commute, _inputs(net_salary_eur_month=1500, deposit_eur=0), A)
    rich = true_costs(tc, commute, _inputs(net_salary_eur_month=1500, deposit_eur=200_000), A)
    assert rich["is_affordable"].sum() > poor["is_affordable"].sum()
    # C has no trip under 4 h to Châtelet: never a candidate, whatever the budget
    assert not rich.set_index("commune_code").loc["C", "is_within_commute"]


def test_hub_changes_the_commute_not_the_price() -> None:
    tc, commute = _toy()
    chatelet = true_costs(tc, commute, _inputs(hub_id="chatelet"), A).set_index("commune_code")
    defense = true_costs(tc, commute, _inputs(hub_id="la_defense"), A).set_index("commune_code")
    assert (
        chatelet.loc["A", "travel_time_minutes"] == 40
        and defense.loc["A", "travel_time_minutes"] == 90
    )
    assert chatelet.loc["A", "purchase_eur"] == defense.loc["A", "purchase_eur"]


def test_renovation_range_brackets_and_top_is_cheapest_first() -> None:
    tc, commute = _toy()
    costs = true_costs(tc, commute, _inputs(deposit_eur=1_000_000, max_commute_minutes=60), A)
    assert (costs["total_low_eur"] <= costs["total_high_eur"]).all()
    assert list(top_areas(costs)["commune_code"]) == ["A", "B"]  # C excluded (no trip), A cheaper


def test_latest_release_ignores_other_releases() -> None:
    releases = [
        {"tag_name": "data-gtfs-idfm-2026-12-01"},
        {"tag_name": "export-dvf-2026-10-20"},
        {"tag_name": "export-dvf-2027-04-15", "draft": True},  # not published yet
        {"tag_name": "data-insee-2026-12"},
        {"tag_name": "export-dvf-2025-04-14"},
    ]
    assert latest_release(releases)["tag_name"] == "export-dvf-2026-10-20"
    with pytest.raises(LookupError):
        latest_release([{"tag_name": "data-insee-2026-12"}])


def test_boundaries_become_geojson() -> None:
    communes = pd.DataFrame(
        {
            "commune_code": ["94028"],
            "boundary_wkt_wgs84": ["POLYGON((2.4 48.7, 2.5 48.7, 2.5 48.8, 2.4 48.7))"],
        }
    )
    geojson = boundaries_geojson(communes)
    assert geojson["features"][0]["properties"] == {"commune_code": "94028"}
    assert geojson["features"][0]["geometry"]["type"] == "Polygon"


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("key", STRINGS)
def test_every_string_exists_in_both_languages_with_the_same_placeholders(key: str) -> None:
    assert set(STRINGS[key]) == {"fr", "en"}
    assert _fields(STRINGS[key]["fr"]) == _fields(STRINGS[key]["en"])


def test_every_t_key_used_in_the_app_exists() -> None:
    used: set[str] = set()
    for path in Path("app").rglob("*.py"):
        used |= set(
            re.findall(r"""\bt\(\s*["']([a-z0-9_]+)["']""", path.read_text(encoding="utf-8"))
        )
    assert used - set(STRINGS) == set()


@pytest.mark.skipif(not (EXPORT / "mart_market_trends.parquet").exists(), reason="no local export")
def test_page2_findings_match_the_eda_notebook() -> None:
    from app.views.market import market_findings

    f = market_findings(pd.read_parquet(EXPORT / "mart_market_trends.parquet"))
    # notebooks/01_eda.ipynb, Release export-dvf-2026-10-20 (D67 build)
    assert f["all_below_peak"]
    assert (round(f["peak_drop_min"], 1), round(f["peak_drop_max"], 1)) == (3.1, 19.1)
    assert (f["sales_first"], f["sales_low"], f["sales_last"]) == (45819, 21842, 29571)
    assert (round(f["idf_change"], 1), round(f["fixed_change"], 1)) == (0.9, -8.6)
    assert (round(f["paris_first"], 1), round(f["paris_last"], 1)) == (27.2, 33.2)


def test_quarter_labels_follow_the_language() -> None:
    from app.views.market import _quarter_label

    q = pd.Series(["2021-07-01", "2026-04-01"])
    assert _quarter_label(q, "fr").tolist() == ["2021 T3", "2026 T2"]
    assert _quarter_label(q, "en").tolist() == ["2021 Q3", "2026 Q2"]


def _tiny_price_model():
    """A small model on synthetic sales, with page 3's per-commune inputs."""
    import numpy as np

    from ml import train
    from ml.features import build_features, yearly_medians
    from tests.test_ml import COMMUNES, _sales

    rng = np.random.default_rng(1)
    rows = []
    for commune, level in (("75101", 10000.0), ("94017", 4000.0)):
        surface = rng.uniform(20, 120, 400)
        price = level * (1.3 - surface / 200) * rng.lognormal(0, 0.05, 400)
        rows.append(_sales([(commune, "flat", 2024, p) for p in price]).assign(surface_m2=surface))
    sales = pd.concat(rows, ignore_index=True)
    frame = build_features(sales, COMMUNES, yearly_medians(sales, 10))
    params = {**train.PARAMS, "num_threads": 1}
    models = {k: train.fit(k, frame, rounds=100, params=params) for k in train.MODEL_FILES}
    inputs, _ = train.app_inputs(sales, COMMUNES, 10)  # the path main() takes
    return models, inputs


def test_page3_estimate_range_and_shap_add_up() -> None:
    import numpy as np

    from app.views.estimate import GROUPS, explain, home_row
    from ml.features import FEATURES
    from ml.train import predict

    models, inputs = _tiny_price_model()
    assert sorted(f for g in GROUPS.values() for f in g) == sorted(FEATURES)  # nothing left out

    paris = home_row(inputs, "75101", "flat", 50, 2, "D")
    champigny = home_row(inputs, "94017", "flat", 50, 2, "D")
    assert len(paris) == 1 and paris["energy_source"].iloc[0] == "dpe_exact"
    assert paris["latitude"].iloc[0] == 48.8620  # placed at the population centre (D75)
    p, c = predict(models, paris).iloc[0], predict(models, champigny).iloc[0]
    assert p["estimate"] > 2 * c["estimate"]
    assert p["low"] <= p["estimate"] <= p["high"]

    start, effects = explain(models["estimate"], paris)
    rebuilt = start * np.prod([1 + e / 100 for e in effects.values()])
    assert rebuilt == pytest.approx(p["estimate"], rel=1e-6)  # SHAP effects multiply out exactly


def _study_result() -> dict:
    from study import line14
    from tests.test_study import _synthetic_sales

    sample, new = _synthetic_sales(n_per_cell=50)
    return line14.analyse(sample, new)


def _with(main: list, fake_opening: list, fake_ring: list) -> dict:
    return {
        "main": {"ci95_pct": main},
        "placebos": {
            "fake_opening_2022": {"ci95_pct": fake_opening},
            "fake_ring_3_4km": {"ci95_pct": fake_ring},
        },
    }


@pytest.mark.parametrize(
    ("main", "fake_opening", "fake_ring", "expected"),
    [
        ([0.5, 4.0], [-1.0, 1.0], [-2.0, 2.0], "effect"),
        ([-0.5, 4.0], [-1.0, 1.0], [-2.0, 2.0], "null"),  # zero inside: no claim
        ([0.2, 5.8], [0.3, 12.1], [-3.7, 1.9], "pretrend"),  # the July 2022 fake opening fails
        ([0.5, 4.0], [-1.0, 1.0], [0.4, 2.0], "ring"),
        ([0.5, None], [None, 1.0], [-2.0, 2.0], "effect"),  # unbounded side reaches 0
    ],
)
def test_page4_verdict_needs_the_placebos_to_pass(
    main: list, fake_opening: list, fake_ring: list, expected: str
) -> None:
    from app.views.metro import verdict

    assert verdict(_with(main, fake_opening, fake_ring)) == expected


@pytest.mark.parametrize("language", ["fr", "en"])
def test_page4_charts_and_tables_build_from_the_study(language: str) -> None:
    import streamlit as st

    from app.views import metro

    st.session_state["lang"] = language
    result = _study_result()
    event = metro._event_chart(result["event_study"]["points"])
    assert len(event.data[0].x) == len(result["event_study"]["points"])
    assert event.layout.shapes  # the left-out half-years are shaded
    assert len(metro._trend_chart(result["trends"]).data) == 2  # near and far
    table = metro._estimate_rows(result)
    assert len(table) == 6
    stations = metro._station_rows(result["stations"])
    assert len(stations) == 4
    assert metro.verdict(result) == "effect"  # the synthetic data has a real +10.5% effect
    assert metro._half_label("2024H2") == ("2024 S2" if language == "fr" else "2024 H2")
    del st.session_state["lang"]


def test_percent_format_follows_the_language() -> None:
    import streamlit as st

    from app.i18n import pct

    st.session_state["lang"] = "fr"
    assert pct(2.345) == "+2,3 %" and pct(-1.0) == "−1,0 %"
    st.session_state["lang"] = "en"
    assert pct(2.345) == "+2.3%"
    del st.session_state["lang"]


def test_effect_chart_leaves_room_for_labels() -> None:
    """Page 3: labels outside the bars must fit on a phone (Phase 9 check)."""
    from app.views.estimate import _effect_chart, effect_range

    low, high = effect_range([59.0, 21.0, -3.0, -1.0, 2.0])
    assert low < -3.0 - 10 and high > 59.0 + 10  # room beyond the extreme bars
    low, high = effect_range([5.0, 1.0])
    assert -1.0 < low < 0 and high > 5.0  # no negative bar: 0 stays near the edge
    assert effect_range([0.0]) == [-0.05, 0.2]

    fig = _effect_chart(5_100, {"grp_location": 59.0, "grp_type": -3.0})
    assert fig.data[0].cliponaxis is False
    assert list(fig.layout.xaxis.range) == effect_range([-3.0, 59.0])
    assert "−3" in " ".join(fig.data[0].text)  # a real minus sign, as in the other pages
