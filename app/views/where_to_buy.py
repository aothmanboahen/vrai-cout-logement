"""Page 1 — Où puis-je vraiment acheter ? (inputs, map, top 10, assumptions)."""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.costs import Assumptions, Inputs, dbt_vars, max_loan, top_areas, true_costs
from app.data import boundaries_geojson
from app.i18n import eur, lang, t
from app.style import BLUE_RAMP, COMPONENT_COLOURS, NEUTRAL, TEXT_SECONDARY, base_layout
from commute.travel_times import WALKING_SPEED_KMH

IDF_CENTRE = {"lat": 48.80, "lon": 2.45}
COMPONENTS = ("purchase_eur", "buying_costs_eur", "commute_eur", "energy_eur", "renovation_low_eur")
COMPONENT_LABELS = {
    "purchase_eur": "c_purchase",
    "buying_costs_eur": "c_buying",
    "commute_eur": "c_commute",
    "energy_eur": "c_energy",
    "renovation_low_eur": "c_renovation",
    "renovation_range_eur": "c_renovation_range",
}


@st.cache_data(show_spinner=False)
def _geojson(communes: pd.DataFrame) -> dict[str, Any]:
    return boundaries_geojson(communes)


def _inputs(true_cost: pd.DataFrame, hubs: pd.DataFrame) -> Inputs:
    v = dbt_vars()
    c1, c2, c3 = st.columns(3)
    salary = c1.number_input(
        t("in_salary"), 1000, 30000, int(v["net_salary_eur_month"]), 100, help=t("in_salary_help")
    )
    deposit = c2.number_input(t("in_deposit"), 0, 2_000_000, 30_000, 5_000)
    rate = c3.number_input(
        t("in_rate"), 0.0, 10.0, float(v["loan_rate_annual"]) * 100, 0.05, format="%.2f"
    )

    c4, c5, c6, c7 = st.columns(4)
    hub_names = dict(zip(hubs["hub_id"], hubs["hub_name"], strict=True))
    hub = c4.selectbox(t("in_hub"), list(hub_names), format_func=hub_names.get)
    ptype = c5.radio(t("in_type"), ["flat", "house"], format_func=t, horizontal=True)
    reference = true_cost.loc[true_cost["property_type"] == ptype, "reference_surface_m2"].iloc[0]
    surface = c6.number_input(t("in_surface"), 9, 300, int(round(reference)), 1)
    commute = c7.slider(t("in_commute"), 15, 120, 60, 5)
    return Inputs(salary, deposit, rate / 100, hub, surface, commute, ptype)


def _map(costs: pd.DataFrame, communes: pd.DataFrame, years: int) -> None:
    st.subheader(t("map_title", years=years))
    st.caption(t("map_caption"))
    df = costs.merge(communes[["commune_code", "commune_name"]], on="commune_code")
    geojson = _geojson(communes)
    hover = "<b>%{customdata[0]}</b><br>%{customdata[1]}<br>%{customdata[2]}"
    out = df[~df["is_candidate"]]
    inside = df[df["is_candidate"]]

    fig = go.Figure()
    fig.add_trace(
        go.Choroplethmap(
            geojson=geojson,
            featureidkey="properties.commune_code",
            locations=out["commune_code"],
            z=[0] * len(out),
            colorscale=[[0, NEUTRAL], [1, NEUTRAL]],
            showscale=False,
            marker={"opacity": 0.45, "line": {"width": 0.3, "color": "#ffffff"}},
            customdata=list(
                zip(out["commune_name"], [t("map_out")] * len(out), [""] * len(out), strict=True)
            ),
            hovertemplate=hover + "<extra></extra>",
        )
    )
    if len(inside):
        ranges = [
            f"{eur(lo)} – {eur(hi)}"
            for lo, hi in zip(inside["total_low_eur"], inside["total_high_eur"], strict=True)
        ]
        minutes = [f"{m:.0f} min" for m in inside["travel_time_minutes"]]
        n = len(BLUE_RAMP) - 1
        fig.add_trace(
            go.Choroplethmap(
                geojson=geojson,
                featureidkey="properties.commune_code",
                locations=inside["commune_code"],
                z=inside["total_mid_eur"],
                colorscale=[[i / n, c] for i, c in enumerate(BLUE_RAMP)],
                marker={"opacity": 0.85, "line": {"width": 0.3, "color": "#ffffff"}},
                colorbar={
                    "title": {"text": "€", "font": {"color": TEXT_SECONDARY}},
                    "thickness": 12,
                    "tickformat": ",.0f",
                },
                customdata=list(zip(inside["commune_name"], ranges, minutes, strict=True)),
                hovertemplate=hover + "<extra></extra>",
            )
        )
    fig.update_layout(
        map={"style": "carto-positron", "center": IDF_CENTRE, "zoom": 8.2},
        height=520,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        separators=", " if lang() == "fr" else ".,",
    )
    st.plotly_chart(fig, width="stretch")


def _flags(row: pd.Series) -> str:
    flags = [
        t(key)
        for key, column in (
            ("flag_clay", "clay_high_flag"),
            ("flag_flood", "flood_zone_flag"),
            ("flag_flood_high", "flood_high_probability_flag"),
        )
        if bool(row[column])
    ]
    return " · ".join(flags) if flags else t("flag_none")


def _top10(costs: pd.DataFrame, communes: pd.DataFrame, years: int) -> None:
    top = top_areas(costs).merge(communes[["commune_code", "commune_name"]], on="commune_code")
    st.subheader(t("top_title"))
    st.caption(t("top_caption") + " " + t("hours_note"))
    top = top.assign(renovation_range_eur=top["renovation_high_eur"] - top["renovation_low_eur"])
    names = top["commune_name"][::-1]  # cheapest at the top of a horizontal bar chart

    fig = go.Figure()
    for column in (*COMPONENTS, "renovation_range_eur"):
        hatched = column == "renovation_range_eur"
        fig.add_trace(
            go.Bar(
                y=names,
                x=top[column][::-1],
                orientation="h",
                name=t(COMPONENT_LABELS[column]),
                marker={
                    "color": "#ffffff" if hatched else COMPONENT_COLOURS[column],
                    "line": {"color": "#ffffff", "width": 2},  # 2px surface gap between segments
                    "pattern": {"shape": "/", "fgcolor": COMPONENT_COLOURS[column], "solidity": 0.5}
                    if hatched
                    else None,
                },
                hovertemplate="%{y}<br>"
                + t(COMPONENT_LABELS[column])
                + " : %{x:,.0f} €<extra></extra>",
            )
        )
    fig.update_layout(
        barmode="stack", bargap=0.35, xaxis={"tickformat": ",.0f", "ticksuffix": " €"}
    )
    st.plotly_chart(base_layout(fig, height=460), width="stretch")

    table = pd.DataFrame(
        {
            t("col_area"): top["commune_name"],
            t("col_total", years=years): [
                f"{eur(lo)} – {eur(hi)}"
                for lo, hi in zip(top["total_low_eur"], top["total_high_eur"], strict=True)
            ],
            t("col_minutes"): top["travel_time_minutes"].round().astype(int),
            t("col_hours", years=years): top["commute_hours"].round(-1).astype(int),
            t("col_price_m2"): top["median_price_m2"].round(-1).astype(int),
            t("col_price_source"): [t(f"src_{s}") for s in top["price_source"]],
            t("col_flags"): top.apply(_flags, axis=1),
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")


def _how(a: Assumptions) -> None:
    v = dbt_vars()
    with st.expander(t("how_title")):
        st.markdown(
            t(
                "how_body",
                years=a.horizon_years,
                window=v["price_window_months"],
                min_sales=v["min_sales_for_median"],
                buying=round(a.buying_costs_share * 100),
                navigo=f"{a.navigo_monthly_eur:.2f}",
                navigo_months=a.navigo_paid_months_per_year,
                reimb=round(a.employer_transit_reimbursement_share * 100),
                day=v["commute_reference_day"],
                walk=WALKING_SPEED_KMH,
                days=a.commute_days_per_year,
                reno_low=int(a.renovation_cost_eur_m2_low),
                reno_high=int(a.renovation_cost_eur_m2_high),
                debt=round(a.max_debt_ratio * 100),
                loan_years=a.loan_years,
            )
        )


def render(tables: dict[str, pd.DataFrame]) -> None:
    """Draw page 1."""
    a = Assumptions.from_dbt()
    st.title(t("page_where"))
    st.markdown(t("where_intro", years=a.horizon_years))
    hubs = tables["mart_commute"][["hub_id", "hub_name"]].drop_duplicates()
    inputs = _inputs(tables["mart_true_cost"], hubs)

    costs = true_costs(tables["mart_true_cost"], tables["mart_commute"], inputs, a)
    loan = max_loan(inputs.net_salary_eur_month, inputs.loan_rate_annual, a)
    n = int(costs["is_candidate"].sum())
    st.info(
        t(
            "budget_line",
            loan=eur(loan),
            loan_years=a.loan_years,
            budget=eur(loan + inputs.deposit_eur),
            n=n,
            total=len(costs),
        )
    )
    st.caption(t("estimate_badge"))
    communes = tables["dim_commune"]
    _map(costs, communes, a.horizon_years)
    if n:
        _top10(costs, communes, a.horizon_years)
    else:
        st.warning(t("no_candidates"))
    _how(a)
