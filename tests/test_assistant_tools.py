"""The assistant's 4 tools on toy tables: same numbers as the app, rounded, read-only."""

import pandas as pd
import pytest

from app.costs import Assumptions, Inputs, dbt_vars, top_areas, true_costs
from assistant.tools import (
    MAX_OPTIONS,
    MIN_SIMILARITY,
    TOOL_SPECS,
    TOOLS,
    AssistantData,
    resolve_commune,
    run_tool,
)
from ml.train import predict
from tests.test_app import _tiny_price_model

CODES = ["75101", "94017", "77058", "77059"]
NAMES = ["Paris 1er", "Champigny-sur-Marne", "Bussy-Saint-Georges", "Bussy-Saint-Martin"]
PROFILE = {
    "net_salary_eur_month": 2600,
    "deposit_eur": 30000,
    "hub_id": "chatelet",
    "surface_m2": 53,
    "max_commute_minutes": 60,
    "property_type": "flat",
}


def _true_cost() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "commune_code": CODES,
            "property_type": "flat",
            "median_price_m2": [11000.0, 3000.0, 3500.0, 3100.0],
            "expected_kwh_m2_year": [180.0, 200.0, 150.0, 210.0],
            "expected_price_eur_per_kwh": [0.17, 0.17, 0.18, 0.17],
            "fg_share": [0.20, 0.10, 0.004, 0.15],
            "fg_range_low": [0.19, 0.09, 0.003, 0.14],
            "fg_range_high": [0.30, 0.15, 0.006, 0.22],
            "dpe_count": [5000.0, 3000.0, 2000.0, 50.0],
            "clay_high_flag": [False, True, False, True],
            "flood_zone_flag": [True, False, False, False],
            "flood_high_probability_flag": [False, False, False, False],
            "price_source": ["commune", "commune", "commune", "department"],
            "sales_count": [900, 400, 478, 3],
        }
    )


def _commute() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "commune_code": CODES,
            "hub_id": "chatelet",
            "hub_name": "Châtelet",
            "travel_time_minutes": [10.0, 40.0, 46.0, 75.0],
        }
    )


def toy_data() -> AssistantData:
    """Toy tables, the tiny price model and 3 passages with 3-dimension embeddings."""
    models, inputs = _tiny_price_model()
    passages = pd.DataFrame(
        {
            "passage_id": ["F17701-01-0", "F10871-02-0", "F59-03-0"],
            "fiche_id": ["F17701", "F10871", "F59"],
            "title": ["Frais de notaire", "PTZ", "Taxe foncière"],
            "heading": ["Métropole > Émolument", "Conditions", "Calcul"],
            "url": [
                f"https://www.service-public.gouv.fr/particuliers/vosdroits/{i}" for i in "ABC"
            ],
            "source_modified": ["2026-08-05", "2026-09-15", "2026-09-25"],
            "fetched_at_utc": ["2026-12-12T10:00:00+00:00"] * 3,
            "text": ["Émoluments: 3,870 %", "Le PTZ finance une partie", "La taxe foncière"],
            "embedding": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        }
    )
    vectors = {"notaire": [1.0, 0.1, 0.0], "ptz": [0.0, 1.0, 0.1], "météo": [-1.0, -1.0, -1.0]}
    return AssistantData(
        true_cost=_true_cost(),
        commute=_commute(),
        communes=pd.DataFrame(
            {
                "commune_code": CODES,
                "commune_name": NAMES,
                "department_code": ["75", "94", "77", "77"],
            }
        ),
        price_models=models,
        price_inputs=inputs,
        price_meta={
            "range_margin_log": 0.04,
            "app_prediction_date": {"year": 2026, "month": 6},
            "test_commune_centre": {"median_pct_error": 13.21, "range_coverage_pct": 81.44},
        },
        passages=passages,
        embed_query=lambda q: vectors[q],
        release={"tag": "export-dvf-2026-10-20", "exported": "2026-12-06"},
    )


@pytest.fixture(scope="module")
def data() -> AssistantData:
    return toy_data()


def _numbers(value) -> list[float]:
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    if isinstance(value, bool):
        return []
    return [value] if isinstance(value, int | float) else []


def test_find_options_is_page_1_ranking_rounded(data) -> None:
    result, error = run_tool(data, "find_options", PROFILE)
    assert not error
    inputs = Inputs(2600, 30000, dbt_vars()["loan_rate_annual"], "chatelet", 53, 60, "flat")
    expected = top_areas(true_costs(_true_cost(), _commute(), inputs, Assumptions.from_dbt()))
    got = [o["commune_code"] for o in result["options"]]
    assert got == expected["commune_code"].head(MAX_OPTIONS).tolist() == ["94017", "77058"]
    first = result["options"][0]["costs_10y_eur"]
    assert first["total_low"] == round(expected["total_low_eur"].iloc[0], -2)
    euros = _numbers(result["options"][0]["costs_10y_eur"]) + [result["budget_eur"]]
    assert all(e % 100 == 0 for e in euros)  # euros to the hundred, as the app shows them
    assert result["inputs"]["surface_m2"] == 53 and result["inputs"]["horizon_years"] == 10


def test_find_options_says_when_nothing_fits(data) -> None:
    result, error = run_tool(data, "find_options", {**PROFILE, "max_commute_minutes": 5})
    assert not error and result["options"] == [] and result["areas_matching"] == 0


def test_compare_resolves_names_and_refuses_to_guess(data) -> None:
    result, _ = run_tool(data, "compare_communes", {**PROFILE, "communes": ["paris 1ER", "Bussy"]})
    assert [c["commune_name"] for c in result["communes"]] == ["Paris 1er"]
    assert len(result["unresolved"][0]["ambiguous"]) == 2
    _, error = run_tool(data, "compare_communes", {**PROFILE, "communes": NAMES})
    assert error  # at most 3


def test_resolve_commune_by_code_accent_and_partial() -> None:
    communes = pd.DataFrame({"commune_code": CODES, "commune_name": NAMES, "department_code": "x"})
    assert resolve_commune(communes, "94017")["commune_name"] == "Champigny-sur-Marne"
    assert resolve_commune(communes, "champigny")["commune_code"] == "94017"
    assert resolve_commune(communes, "Bussy Saint Georges")["commune_code"] == "77058"
    assert resolve_commune(communes, "Lyon") == {"not_found": "Lyon"}


def test_estimate_price_is_page_3(data) -> None:
    args = {"commune": "Champigny", "property_type": "flat", "surface_m2": 50, "main_rooms": 2,
            "energy_class": "D"}  # fmt: skip
    result, error = run_tool(data, "estimate_price", args)
    assert not error
    from app.views.estimate import home_row

    row = home_row(data.price_inputs, "94017", "flat", 50, 2, "D")
    pred = predict(data.price_models, row, 0.04).iloc[0]
    assert result["estimate_eur"] == round(pred["estimate"] * 50, -2)
    low, high = result["range_eur"]
    assert low <= result["estimate_eur"] <= high
    assert result["measured_median_error_pct"] == 13.2
    unknown, _ = run_tool(data, "estimate_price", {**args, "commune": "Lyon"})
    assert unknown["estimate"] is None


def test_explain_rules_returns_cited_passages_or_nothing(data) -> None:
    result, error = run_tool(data, "explain_rules", {"question": "notaire"})
    assert not error
    top = result["passages"][0]
    assert top["passage_id"] == "F17701-01-0"
    assert top["url"].startswith("https://www.service-public.gouv.fr/")
    assert top["source_updated"] == "2026-08-05" and top["fetched"] == "2026-12-12"
    empty, _ = run_tool(data, "explain_rules", {"question": "météo"})
    assert empty["passages"] == []  # nothing above MIN_SIMILARITY: the assistant must say so
    assert 0 < MIN_SIMILARITY < 1


def test_bad_calls_come_back_as_errors(data) -> None:
    assert run_tool(data, "run_sql", {"sql": "drop table x"})[1]
    assert run_tool(data, "find_options", {**PROFILE, "hub_id": "mars"})[1]
    assert run_tool(data, "find_options", {**PROFILE, "surface_m2": 2})[1]
    assert run_tool(data, "explain_rules", {"question": " "})[1]


def test_exactly_four_strict_tools() -> None:
    assert (
        [s["name"] for s in TOOL_SPECS]
        == list(TOOLS)
        == [
            "find_options",
            "compare_communes",
            "estimate_price",
            "explain_rules",
        ]
    )
    for spec in TOOL_SPECS:
        schema = spec["input_schema"]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
