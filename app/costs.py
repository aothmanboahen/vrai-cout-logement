"""The true 10-year cost, recomputed for the user's own inputs (page 1).

dbt's mart_true_cost computes it once, for a reference home, the nearest hub
and a reference salary. The app lets the user change the size, the hub, the
salary, the deposit and the rate, so it redoes the same arithmetic here from
the published per-m2 ingredients. The assumptions are read from
transform/dbt_project.yml, so dbt and the app cannot drift apart, and a test
checks that the defaults reproduce mart_true_cost exactly.

Not in the cost: loan interest (the rate only sets how much one can borrow),
and climate risk (flags, never a euro figure).
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

DBT_PROJECT = Path(__file__).resolve().parents[1] / "transform" / "dbt_project.yml"


@cache
def dbt_vars() -> dict[str, Any]:
    """The `vars` block of transform/dbt_project.yml (every assumption, with its source)."""
    return yaml.safe_load(DBT_PROJECT.read_text(encoding="utf-8"))["vars"]


@dataclass(frozen=True)
class Inputs:
    """What the user chooses on page 1."""

    net_salary_eur_month: float
    deposit_eur: float
    loan_rate_annual: float
    hub_id: str
    surface_m2: float
    max_commute_minutes: float
    property_type: str = "flat"


@dataclass(frozen=True)
class Assumptions:
    """Fixed hypotheses, defaults from dbt_project.yml (shown in the page 1 expander)."""

    horizon_years: int
    buying_costs_share: float
    navigo_monthly_eur: float
    navigo_paid_months_per_year: int
    employer_transit_reimbursement_share: float
    commute_days_per_year: int
    renovation_cost_eur_m2_low: float
    renovation_cost_eur_m2_high: float
    max_debt_ratio: float
    loan_years: int

    @classmethod
    def from_dbt(cls) -> "Assumptions":
        """The assumptions dbt used to build the published tables."""
        v = dbt_vars()
        return cls(
            horizon_years=v["horizon_years"],
            buying_costs_share=v["buying_costs_share_existing"],
            navigo_monthly_eur=v["navigo_monthly_eur"],
            navigo_paid_months_per_year=v["navigo_paid_months_per_year"],
            employer_transit_reimbursement_share=v["employer_transit_reimbursement_share"],
            commute_days_per_year=v["commute_days_per_year"],
            renovation_cost_eur_m2_low=v["renovation_cost_eur_m2_low"],
            renovation_cost_eur_m2_high=v["renovation_cost_eur_m2_high"],
            max_debt_ratio=v["max_debt_ratio"],
            loan_years=v["loan_years"],
        )


def max_loan(net_salary_eur_month: float, rate_annual: float, a: Assumptions) -> float:
    """Largest loan whose monthly payment stays within the debt ratio (annuity formula).

    payment = salary x max_debt_ratio; loan = payment x (1 - (1 + r)^-n) / r,
    with r the monthly rate and n the number of months.
    """
    payment = net_salary_eur_month * a.max_debt_ratio
    n = 12 * a.loan_years
    r = rate_annual / 12
    if r == 0:
        return payment * n
    return payment * (1 - (1 + r) ** -n) / r


def true_costs(
    true_cost: pd.DataFrame,
    commute: pd.DataFrame,
    inputs: Inputs,
    a: Assumptions,
    *,
    nearest_hub: bool = False,
) -> pd.DataFrame:
    """Every area's 10-year cost for the user's home, hub and budget.

    Args:
        true_cost: The published mart_true_cost (per-m2 ingredients per area and type).
        commute: The published mart_commute (minutes to each hub).
        inputs: The user's choices.
        a: Fixed assumptions.
        nearest_hub: Use each area's nearest hub instead of inputs.hub_id (this is
            what mart_true_cost does; used to check the two agree).

    Returns:
        One row per area of inputs.property_type: cost components (EUR), the
        low/high total, commute minutes and hours, budget checks and risk flags.
    """
    df = true_cost[true_cost["property_type"] == inputs.property_type].copy()
    if nearest_hub:
        minutes = commute.groupby("commune_code", as_index=False)["travel_time_minutes"].min()
    else:
        minutes = commute.loc[
            commute["hub_id"] == inputs.hub_id, ["commune_code", "travel_time_minutes"]
        ]
    df = df.merge(minutes, on="commune_code", how="left")

    s, h = inputs.surface_m2, a.horizon_years
    df["surface_m2"] = s
    df["purchase_eur"] = s * df["median_price_m2"]
    df["buying_costs_eur"] = df["purchase_eur"] * a.buying_costs_share
    df["commute_eur"] = (
        h * a.navigo_monthly_eur * a.navigo_paid_months_per_year
        * (1 - a.employer_transit_reimbursement_share)
    )  # fmt: skip
    df["commute_hours"] = h * a.commute_days_per_year * 2 * df["travel_time_minutes"] / 60
    df["energy_eur"] = s * df["expected_kwh_m2_year"] * df["expected_price_eur_per_kwh"] * h
    df["renovation_low_eur"] = s * df["fg_range_low"] * a.renovation_cost_eur_m2_low
    df["renovation_high_eur"] = s * df["fg_range_high"] * a.renovation_cost_eur_m2_high
    fixed = df["purchase_eur"] + df["buying_costs_eur"] + df["commute_eur"] + df["energy_eur"]
    df["total_low_eur"] = fixed + df["renovation_low_eur"]
    df["total_high_eur"] = fixed + df["renovation_high_eur"]
    df["total_mid_eur"] = (df["total_low_eur"] + df["total_high_eur"]) / 2

    budget = max_loan(inputs.net_salary_eur_month, inputs.loan_rate_annual, a) + inputs.deposit_eur
    df["budget_eur"] = budget
    df["is_affordable"] = df["purchase_eur"] + df["buying_costs_eur"] <= budget
    # NULL minutes = no public-transport trip under 4 h (D51): never "within reach"
    df["is_within_commute"] = df["travel_time_minutes"] <= inputs.max_commute_minutes
    df["is_candidate"] = df["is_affordable"] & df["is_within_commute"]
    return df


def top_areas(costs: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """The n cheapest candidates by central 10-year cost (ties: shorter commute first)."""
    candidates = costs[costs["is_candidate"]]
    return candidates.sort_values(["total_mid_eur", "travel_time_minutes"]).head(n)
