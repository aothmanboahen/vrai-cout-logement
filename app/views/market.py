"""Page 2 — Le marché: prices and sales over time, and three findings.

The findings come from notebooks/01_eda.ipynb; market_findings() recomputes
their numbers from the loaded Release. The wording ("halved", "most peaks in
2022") is fixed text: re-read it against the notebook after each new delivery.
"""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.i18n import t
from app.style import DEPARTEMENT_COLOURS, TYPE_COLOURS, base_layout

DEPARTEMENT_NAMES = {
    "75": "Paris",
    "77": "Seine-et-Marne",
    "78": "Yvelines",
    "91": "Essonne",
    "92": "Hauts-de-Seine",
    "93": "Seine-Saint-Denis",
    "94": "Val-de-Marne",
    "95": "Val-d'Oise",
}


def _quarter_label(q: pd.Series, lang: str = "fr") -> pd.Series:
    """'2021 T3' in French (trimestre), '2021 Q3' in English."""
    d = pd.to_datetime(q)
    letter = " T" if lang == "fr" else " Q"
    return d.dt.year.astype(str) + letter + d.dt.quarter.astype(str)


def market_findings(trends: pd.DataFrame) -> dict[str, Any]:
    """The numbers behind page 2's three findings (same method as the EDA notebook).

    Returns:
        peak drop range over département x type series, sales first/low/last
        quarter, and the IDF flat median vs a fixed-mix index with Paris's share.
    """
    df = trends.assign(q=pd.to_datetime(trends["quarter_start"]))
    dept = df[df["area_level"] == "department"]
    first, last = df["q"].min(), df["q"].max()

    g = dept.groupby(["area_code", "property_type"])
    last_price = dept[dept["q"] == last].set_index(["area_code", "property_type"])[
        "median_price_m2"
    ]
    from_peak = 100 * (last_price / g["median_price_m2"].max() - 1)

    volume = df[df["area_code"] == "IDF"].groupby("q")["sales_count"].sum()
    low = volume.idxmin()

    flats = dept[dept["property_type"] == "flat"]
    weights = flats.groupby("area_code")["sales_count"].sum() / flats["sales_count"].sum()
    fixed = (
        flats.assign(w=flats["area_code"].map(weights), wp=lambda x: x["w"] * x["median_price_m2"])
        .groupby("q")[["wp", "w"]]
        .sum()
    )
    fixed_mix = fixed["wp"] / fixed["w"]
    idf_flat = df[(df["area_code"] == "IDF") & (df["property_type"] == "flat")].set_index("q")[
        "median_price_m2"
    ]
    paris = (
        flats[flats["area_code"] == "75"].set_index("q")["sales_count"]
        / flats.groupby("q")["sales_count"].sum()
    )

    return {
        "all_below_peak": bool((from_peak < 0).all()),
        "peak_drop_min": float(-from_peak.max()),
        "peak_drop_max": float(-from_peak.min()),
        "first": first,
        "last": last,
        "low": low,
        "sales_first": int(volume[first]),
        "sales_low": int(volume[low]),
        "sales_last": int(volume[last]),
        "idf_change": float(100 * (idf_flat[last] / idf_flat[first] - 1)),
        "fixed_change": float(100 * (fixed_mix[last] / fixed_mix[first] - 1)),
        "paris_first": float(100 * paris[first]),
        "paris_last": float(100 * paris[last]),
    }


def _quarter(ts: pd.Timestamp) -> str:
    return (
        f"{ts.year} T{ts.quarter}"
        if st.session_state.get("lang", "fr") == "fr"
        else f"{ts.year} Q{ts.quarter}"
    )


def _findings(trends: pd.DataFrame) -> None:
    f = market_findings(trends)
    st.subheader(t("findings_title"))
    pct = "{:.0f}".format
    st.markdown(
        "\n".join(
            [
                "1. "
                + t("finding_peak", low=pct(f["peak_drop_min"]), high=pct(f["peak_drop_max"])),
                "2. "
                + t(
                    "finding_volume",
                    first_q=_quarter(f["first"]),
                    first=f"{f['sales_first']:,}".replace(",", " "),
                    low_q=_quarter(f["low"]),
                    low=f"{f['sales_low']:,}".replace(",", " "),
                    last_q=_quarter(f["last"]),
                    last=f"{f['sales_last']:,}".replace(",", " "),
                ),
                "3. "
                + t(
                    "finding_mix",
                    idf=f"{f['idf_change']:+.1f}",
                    fixed=f"{f['fixed_change']:+.1f}",
                    paris_first=f"{f['paris_first']:.0f}",
                    paris_last=f"{f['paris_last']:.0f}",
                ),
            ]
        )
    )
    st.caption(t("findings_caption"))


def _line(fig: go.Figure, x: pd.Series, y: pd.Series, name: str, colour: str) -> None:
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            name=name,
            mode="lines+markers",
            line={"color": colour, "width": 2},
            marker={"size": 8, "color": colour, "line": {"color": "#ffffff", "width": 2}},
            hovertemplate=name + "<br>%{x} : %{y:,.0f} €/m²<extra></extra>",
        )
    )


def render(tables: dict[str, pd.DataFrame]) -> None:
    """Draw page 2."""
    trends = tables["mart_market_trends"].sort_values("quarter_start")
    trends = trends.assign(
        quarter=_quarter_label(trends["quarter_start"], st.session_state.get("lang", "fr"))
    )
    st.title(t("page_market"))
    st.markdown(t("market_intro"))
    _findings(trends)

    ptype = st.radio(
        t("in_type"), ["flat", "house"], format_func=t, horizontal=True, key="market_type"
    )

    st.subheader(t("chart_price_dept"))
    fig = go.Figure()
    dept = trends[(trends["area_level"] == "department") & (trends["property_type"] == ptype)]
    for code, colour in DEPARTEMENT_COLOURS.items():
        d = dept[dept["area_code"] == code]
        _line(fig, d["quarter"], d["median_price_m2"], f"{code} {DEPARTEMENT_NAMES[code]}", colour)
    fig.update_yaxes(title=t("axis_price_m2"))
    st.plotly_chart(base_layout(fig, height=480), width="stretch")

    left, right = st.columns(2)
    idf = trends[trends["area_code"] == "IDF"]
    with left:
        st.subheader(t("chart_volume"))
        fig = go.Figure()
        for kind in ("flat", "house"):
            d = idf[idf["property_type"] == kind]
            fig.add_trace(
                go.Bar(
                    x=d["quarter"],
                    y=d["sales_count"],
                    name=t(kind),
                    marker={"color": TYPE_COLOURS[kind], "line": {"color": "#ffffff", "width": 2}},
                    hovertemplate=t(kind) + "<br>%{x} : %{y:,.0f}<extra></extra>",
                )
            )
        fig.update_layout(barmode="stack", bargap=0.25)
        fig.update_yaxes(title=t("axis_sales"))
        st.plotly_chart(base_layout(fig), width="stretch")
    with right:
        st.subheader(t("chart_flat_house"))
        fig = go.Figure()
        for kind in ("flat", "house"):
            d = idf[idf["property_type"] == kind]
            _line(fig, d["quarter"], d["median_price_m2"], t(kind), TYPE_COLOURS[kind])
        fig.update_yaxes(title=t("axis_price_m2"), rangemode="tozero")
        st.plotly_chart(base_layout(fig), width="stretch")

    with st.expander(t("table_view")):
        table = trends.pivot_table(
            index="quarter", columns=["area_code", "property_type"], values="median_price_m2"
        ).round(0)
        st.dataframe(table, width="stretch")
