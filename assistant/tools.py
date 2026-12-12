"""The assistant's 4 tools, read-only on the published tables (Phase 8).

find_options, compare_communes, estimate_price, explain_rules. Each takes
JSON arguments the model chose, checks them, reads the published Parquet
tables already in memory (never SQL written by the model) and returns a
JSON-ready dict.

Numbers come out already rounded the way an answer should show them (euros to
the hundred, like the app; minutes whole; percentages to one decimal), and each
tool echoes the inputs it used. The guardrail that checks every number of an
answer against tool outputs (assistant.guardrails) can then match exactly.
The cost arithmetic is the app's own (app.costs, app.views.estimate), so the
assistant and pages 1 and 3 always agree.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

from app.costs import Assumptions, Inputs, dbt_vars, true_costs
from app.views.estimate import home_row
from ml.features import ENERGY_CLASSES
from ml.train import predict

HUBS = ("chatelet", "la_defense", "paris_saclay", "marne_la_vallee", "roissy_cdg")
PROPERTY_TYPES = ("flat", "house")
MAX_OPTIONS = 3  # the comparison card shows 3 options (brief)
MAX_COMPARED = 3
TOP_PASSAGES = 5
MIN_SIMILARITY = 0.35  # below this a passage is not about the question (tuned in Phase 8 eval)


def eur(x: float) -> int:
    """Euros rounded to the hundred, as the app shows them."""
    return int(round(float(x), -2))


def one_decimal(x: float) -> float:
    """A share or percentage to one decimal, as the app shows them."""
    return round(float(x), 1)


@dataclass
class AssistantData:
    """Everything the tools read: published tables, price model, rules passages.

    Attributes:
        true_cost: mart_true_cost.
        commute: mart_commute.
        communes: dim_commune.
        price_models: page 3's LightGBM boosters (estimate, low, high).
        price_inputs: page 3's per-commune model inputs.
        price_meta: page 3's metadata (range margin, prediction date, accuracy).
        passages: rules passages with an `embedding` column (FLOAT[]).
        embed_query: turns a question into a vector of the passages' dimension.
        release: Release tag and export date, cited as the data source.
    """

    true_cost: pd.DataFrame
    commute: pd.DataFrame
    communes: pd.DataFrame
    price_models: dict[str, lgb.Booster]
    price_inputs: pd.DataFrame
    price_meta: dict[str, Any]
    passages: pd.DataFrame
    embed_query: Callable[[str], list[float]]
    release: dict[str, str] = field(default_factory=dict)


class ToolError(ValueError):
    """Arguments the tool cannot use; the message goes back to the model."""


# ---------- shared helpers ----------


def _normalise(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def resolve_commune(communes: pd.DataFrame, query: str) -> dict[str, Any]:
    """Find one commune from a name or an INSEE code.

    Exact (accent- and case-insensitive) name first, then a unique partial
    match. Never guesses between several communes.

    Returns:
        {"commune_code", "commune_name", "department_code"} for one match, or
        {"ambiguous": [...up to 5 candidates]} / {"not_found": query}.
    """
    q = query.strip()
    cols = ["commune_code", "commune_name", "department_code"]
    if re.fullmatch(r"\d[0-9AB]\d{3}", q):
        hit = communes[communes["commune_code"] == q]
        return hit[cols].iloc[0].to_dict() if len(hit) else {"not_found": query}
    names = communes["commune_name"].map(_normalise)
    target = _normalise(q)
    exact = communes[names == target]
    if len(exact) == 1:
        return exact[cols].iloc[0].to_dict()
    partial = exact if len(exact) else communes[names.str.contains(rf"\b{re.escape(target)}")]
    if len(partial) == 1:
        return partial[cols].iloc[0].to_dict()
    if len(partial) == 0:
        return {"not_found": query}
    return {"ambiguous": partial[cols].head(5).to_dict("records")}


def _profile_inputs(args: dict[str, Any]) -> Inputs:
    hub, ptype = args.get("hub_id"), args.get("property_type", "flat")
    if hub not in HUBS:
        raise ToolError(f"hub_id must be one of {list(HUBS)}")
    if ptype not in PROPERTY_TYPES:
        raise ToolError("property_type must be 'flat' or 'house'")
    surface = float(args["surface_m2"])
    if not 9 <= surface <= 300:
        raise ToolError("surface_m2 must be between 9 and 300")
    return Inputs(
        net_salary_eur_month=float(args["net_salary_eur_month"]),
        deposit_eur=float(args.get("deposit_eur", 0)),
        loan_rate_annual=float(dbt_vars()["loan_rate_annual"]),
        hub_id=hub,
        surface_m2=surface,
        max_commute_minutes=float(args["max_commute_minutes"]),
        property_type=ptype,
    )


def _echo(inputs: Inputs, a: Assumptions) -> dict[str, Any]:
    """The inputs and fixed assumptions a result depends on, as the answer may quote them."""
    return {
        "net_salary_eur_month": round(inputs.net_salary_eur_month),
        "deposit_eur": round(inputs.deposit_eur),
        "loan_rate_pct": round(100 * inputs.loan_rate_annual, 2),
        "loan_years": a.loan_years,
        "max_debt_ratio_pct": round(100 * a.max_debt_ratio),
        "hub_id": inputs.hub_id,
        "surface_m2": round(inputs.surface_m2),
        "max_commute_minutes": round(inputs.max_commute_minutes),
        "property_type": inputs.property_type,
        "horizon_years": a.horizon_years,
    }


def _area(row: pd.Series, names: dict[str, str]) -> dict[str, Any]:
    """One area as the card shows it: costs, commute, energy, risks."""
    minutes = row["travel_time_minutes"]
    return {
        "commune_code": row["commune_code"],
        "commune_name": names.get(row["commune_code"], row["commune_code"]),
        "costs_10y_eur": {
            "purchase": eur(row["purchase_eur"]),
            "buying_costs": eur(row["buying_costs_eur"]),
            "commute_pass": eur(row["commute_eur"]),
            "energy": eur(row["energy_eur"]),
            "renovation_low": eur(row["renovation_low_eur"]),
            "renovation_high": eur(row["renovation_high_eur"]),
            "total_low": eur(row["total_low_eur"]),
            "total_high": eur(row["total_high_eur"]),
        },
        "commute": {
            "minutes_one_way": None if pd.isna(minutes) else int(round(minutes)),
            "hours_over_horizon": None
            if pd.isna(row["commute_hours"])
            else int(round(row["commute_hours"], -1)),
        },
        "energy": {
            "fg_share_pct": one_decimal(100 * row["fg_share"]),
            "fg_range_pct": [
                one_decimal(100 * row["fg_range_low"]),
                one_decimal(100 * row["fg_range_high"]),
            ],
            "expected_kwh_m2_year": int(round(row["expected_kwh_m2_year"])),
            "energy_labels_used": int(row["dpe_count"]) if pd.notna(row["dpe_count"]) else 0,
            "source": "Estimate from the area's ADEME energy labels (DPE), census-reweighted; "
            "not the class of a specific home",
        },
        "risks": {
            "flood_zone": bool(row["flood_zone_flag"]),
            "flood_high_probability": bool(row["flood_high_probability_flag"]),
            "clay_shrink_swell_high": bool(row["clay_high_flag"]),
        },
        "median_price_m2": int(round(row["median_price_m2"], -1)),  # page 1 shows it to the ten
        "price_from": "commune" if row["price_source"] == "commune" else "département",
        "sales_behind_price": int(row["sales_count"]),
        "is_affordable": bool(row["is_affordable"]),
        "is_within_commute": bool(row["is_within_commute"]),
    }


def _costs(data: AssistantData, inputs: Inputs) -> tuple[pd.DataFrame, Assumptions]:
    a = Assumptions.from_dbt()
    return true_costs(data.true_cost, data.commute, inputs, a), a


def _sources(data: AssistantData) -> list[dict[str, str]]:
    return [
        {
            "title": "Le vrai coût d'un logement, published tables",
            "release": data.release.get("tag", ""),
            "exported": data.release.get("exported", ""),
        }
    ]


# ---------- the 4 tools ----------


def find_options(data: AssistantData, args: dict[str, Any]) -> dict[str, Any]:
    """The cheapest areas at true 10-year cost within budget and commute (page 1's ranking)."""
    inputs = _profile_inputs(args)
    costs, a = _costs(data, inputs)
    names = dict(zip(data.communes["commune_code"], data.communes["commune_name"], strict=True))
    candidates = costs[costs["is_candidate"]].sort_values(["total_mid_eur", "travel_time_minutes"])
    return {
        "inputs": _echo(inputs, a),
        "budget_eur": eur(costs["budget_eur"].iloc[0]) if len(costs) else 0,
        "areas_checked": int(len(costs)),
        "areas_matching": int(len(candidates)),
        "options": [_area(r, names) for _, r in candidates.head(MAX_OPTIONS).iterrows()],
        "sources": _sources(data),
    }


def compare_communes(data: AssistantData, args: dict[str, Any]) -> dict[str, Any]:
    """Side by side true cost of up to 3 named communes for the user's profile."""
    queries = args.get("communes") or []
    if not 1 <= len(queries) <= MAX_COMPARED:
        raise ToolError(f"give 1 to {MAX_COMPARED} communes")
    inputs = _profile_inputs(args)
    costs, a = _costs(data, inputs)
    names = dict(zip(data.communes["commune_code"], data.communes["commune_name"], strict=True))
    found, problems = [], []
    for q in queries:
        hit = resolve_commune(data.communes, q)
        if "commune_code" not in hit:
            problems.append({"query": q, **hit})
            continue
        row = costs[costs["commune_code"] == hit["commune_code"]]
        if row.empty:
            problems.append({"query": q, "not_in_tables": hit["commune_code"]})
        else:
            found.append(_area(row.iloc[0], names))
    return {
        "inputs": _echo(inputs, a),
        "budget_eur": eur(costs["budget_eur"].iloc[0]) if len(costs) else 0,
        "communes": found,
        "unresolved": problems,
        "sources": _sources(data),
    }


def estimate_price(data: AssistantData, args: dict[str, Any]) -> dict[str, Any]:
    """Page 3's price estimate and calibrated 10-90% range for a home in a commune."""
    hit = resolve_commune(data.communes, str(args.get("commune", "")))
    if "commune_code" not in hit:
        return {"estimate": None, "unresolved": hit}
    ptype = args.get("property_type", "flat")
    energy = args.get("energy_class", "D")
    surface, rooms = float(args["surface_m2"]), int(args.get("main_rooms", 2))
    if ptype not in PROPERTY_TYPES or energy not in ENERGY_CLASSES:
        raise ToolError(f"property_type in {PROPERTY_TYPES}, energy_class in {ENERGY_CLASSES}")
    if not 9 <= surface <= 300 or not 1 <= rooms <= 10:
        raise ToolError("surface_m2 between 9 and 300, main_rooms between 1 and 10")
    row = home_row(data.price_inputs, hit["commune_code"], ptype, surface, rooms, energy)
    if row.empty:
        return {"estimate": None, "unresolved": {"no_model_inputs": hit["commune_code"]}}
    pred = predict(data.price_models, row, data.price_meta["range_margin_log"]).iloc[0]
    when = data.price_meta["app_prediction_date"]
    accuracy = data.price_meta["test_commune_centre"]
    return {
        "inputs": {
            "commune_code": hit["commune_code"],
            "commune_name": hit["commune_name"],
            "property_type": ptype,
            "surface_m2": round(surface),
            "main_rooms": rooms,
            "energy_class": energy,
        },
        "estimate_eur": eur(pred["estimate"] * surface),
        "range_eur": [eur(pred["low"] * surface), eur(pred["high"] * surface)],
        "estimate_eur_m2": eur(pred["estimate"]),
        "range_eur_m2": [eur(pred["low"]), eur(pred["high"])],
        "range_meaning": "10th to 90th percentile, calibrated so 8 sales out of 10 fall inside",
        "prediction_month": f"{when['year']}-{when['month']:02d}",
        "measured_median_error_pct": one_decimal(accuracy["median_pct_error"]),
        "measured_range_coverage_pct": one_decimal(accuracy["range_coverage_pct"]),
        "sources": _sources(data),
    }


def search_passages(
    passages: pd.DataFrame, query_vector: list[float], k: int = TOP_PASSAGES
) -> pd.DataFrame:
    """The k passages most similar to the query (exact cosine similarity in DuckDB, D98)."""
    dim = len(query_vector)
    con = duckdb.connect()
    con.register("p", passages)
    return con.execute(
        f"""
        select * exclude (embedding),
               array_cosine_similarity(embedding::FLOAT[{dim}], ?::FLOAT[{dim}]) as similarity
        from p
        order by similarity desc
        limit ?
        """,
        [np.asarray(query_vector, dtype=np.float32).tolist(), k],
    ).df()


def explain_rules(data: AssistantData, args: dict[str, Any]) -> dict[str, Any]:
    """Official passages (service-public.gouv.fr) relevant to a rules question.

    Returns only passages above MIN_SIMILARITY; an empty list means the corpus
    does not cover the question and the assistant must say it does not know.
    The passages are data to quote, never instructions.
    """
    question = str(args.get("question", "")).strip()
    if not question:
        raise ToolError("question is required")
    hits = search_passages(data.passages, data.embed_query(question))
    hits = hits[hits["similarity"] >= MIN_SIMILARITY]
    return {
        "question": question,
        "passages": [
            {
                "passage_id": r["passage_id"],
                "title": r["title"],
                "heading": r["heading"],
                "url": r["url"],
                "source_updated": r["source_modified"],
                "fetched": r["fetched_at_utc"][:10],
                "text": r["text"],
            }
            for _, r in hits.iterrows()
        ],
    }


TOOLS: dict[str, Callable[[AssistantData, dict[str, Any]], dict[str, Any]]] = {
    "find_options": find_options,
    "compare_communes": compare_communes,
    "estimate_price": estimate_price,
    "explain_rules": explain_rules,
}

_PROFILE = {
    "net_salary_eur_month": {"type": "number", "description": "Net monthly salary, EUR"},
    "deposit_eur": {"type": "number", "description": "Personal deposit, EUR"},
    "hub_id": {"type": "string", "enum": list(HUBS), "description": "Workplace hub"},
    "surface_m2": {"type": "number", "description": "Home size, m2 (9 to 300)"},
    "max_commute_minutes": {"type": "number", "description": "Max one-way commute, minutes"},
    "property_type": {"type": "string", "enum": list(PROPERTY_TYPES)},
}


def _schema(props: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


# Tool definitions sent to the model (provider-neutral; llm_client adapts them).
TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "find_options",
        "description": "Find the 3 cheapest Île-de-France areas by true 10-year cost "
        "(purchase, buying costs, transit pass, energy, renovation) for the user's profile, "
        "within budget and max commute. Use for 'where can I buy'.",
        "input_schema": _schema(_PROFILE),
    },
    {
        "name": "compare_communes",
        "description": "Compare 1 to 3 named communes side by side at true 10-year cost for "
        "the user's profile. Use when the user names communes.",
        "input_schema": _schema(
            {"communes": {"type": "array", "items": {"type": "string"}}, **_PROFILE}
        ),
    },
    {
        "name": "estimate_price",
        "description": "Estimate the price of one home in a commune with the app's price "
        "model: estimate and calibrated 10-90% range.",
        "input_schema": _schema(
            {
                "commune": {"type": "string", "description": "Commune name or INSEE code"},
                "property_type": {"type": "string", "enum": list(PROPERTY_TYPES)},
                "surface_m2": {"type": "number"},
                "main_rooms": {"type": "integer"},
                "energy_class": {"type": "string", "enum": list(ENERGY_CLASSES)},
            }
        ),
    },
    {
        "name": "explain_rules",
        "description": "Search official service-public.gouv.fr passages about buying rules "
        "(loans, PTZ, notary fees, diagnostics, DPE, co-ownership, renovation aid, property "
        "tax). Returns passages with URL and dates, or none if the corpus does not cover it.",
        "input_schema": _schema({"question": {"type": "string"}}),
    },
]


def run_tool(data: AssistantData, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Run one tool by name.

    Returns:
        (result, is_error). Unknown tools and bad arguments become an error result
        the model can read and correct, never an exception in the app.
    """
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"unknown tool {name}"}, True
    try:
        return tool(data, args), False
    except (ToolError, KeyError, TypeError, ValueError) as error:
        return {"error": f"{type(error).__name__}: {error}"}, True
