"""Page 4 — L'effet métro: did the 2024 Line 14 extension raise nearby prices?

Reads the study's published results (study/line14.py, D85); nothing is
estimated in the app. The finding sentence is chosen from the numbers, so a
refresh that changes them changes the wording too.
"""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data import load_study
from app.i18n import count, lang, pct, t
from app.style import AXIS, GRID, SLOTS, TEXT_SECONDARY, base_layout

POINT = SLOTS[0]
RING_COLOURS = {"near": SLOTS[0], "far": SLOTS[1]}
GAP = ("2023H2", "2024H1")  # between "before" and "after": left out of the main estimate


def includes_zero(interval: list[float | None]) -> bool:
    """True when a 95% interval contains 0 (an unbounded side counts as reaching it)."""
    low, high = interval
    return (low is None or low <= 0) and (high is None or high >= 0)


def verdict(result: dict[str, Any]) -> str:
    """Effect / pretrend / ring / null: what the estimate and the placebos allow us to say.

    - null: the main 95% interval contains 0;
    - pretrend: it does not, but the fake 2022 opening also finds an "effect",
      so the gap was already moving before the line opened;
    - ring: the fake opening passes but the 3-4 km ring finds an "effect";
    - effect: main interval excludes 0 and both placebos contain 0.
    """
    if includes_zero(result["main"]["ci95_pct"]):
        return "null"
    placebos = result["placebos"]
    if not includes_zero(placebos["fake_opening_2022"]["ci95_pct"]):
        return "pretrend"
    if not includes_zero(placebos["fake_ring_3_4km"]["ci95_pct"]):
        return "ring"
    return "effect"


def interval_text(interval: list[float | None]) -> str:
    """'+0,2 % à +5,8 %' in the current language (unbounded side: ∞)."""
    low = pct(interval[0]) if interval[0] is not None else "−∞"
    high = pct(interval[1]) if interval[1] is not None else "+∞"
    return t("interval", low=low, high=high)


def _half_label(half: str) -> str:
    """'2024H2' -> '2024 S2' (fr) or '2024 H2' (en)."""
    year, part = half.split("H")
    return f"{year} {'S' if lang() == 'fr' else 'H'}{part}"


def _event_chart(points: list[dict[str, Any]]) -> go.Figure:
    halves = [p["half_year"] for p in points]
    effects = [p["effect_pct"] for p in points]
    # error bars: distance from the point to each bound (an unbounded side draws none)
    up = [p["ci95_pct"][1] - p["effect_pct"] if p["ci95_pct"][1] is not None else 0 for p in points]
    down = [
        p["effect_pct"] - p["ci95_pct"][0] if p["ci95_pct"][0] is not None else 0 for p in points
    ]
    unit = " %" if lang() == "fr" else "%"
    fig = go.Figure()
    if all(h in halves for h in GAP):  # shade whole categories: positions are 0, 1, 2...
        fig.add_vrect(
            x0=halves.index(GAP[0]) - 0.5,
            x1=halves.index(GAP[-1]) + 0.5,
            fillcolor=GRID,
            opacity=0.6,
            line_width=0,
            layer="below",
            annotation_text=t("chart_gap"),
            annotation_position="top left",
            annotation_font_color=TEXT_SECONDARY,
        )
    fig.add_hline(y=0, line_color=AXIS, line_width=1)
    fig.add_trace(
        go.Scatter(
            x=[_half_label(h) for h in halves],
            y=effects,
            mode="markers",
            marker={"size": 10, "color": POINT, "line": {"color": "#ffffff", "width": 2}},
            error_y={
                "type": "data",
                "symmetric": False,
                "array": up,
                "arrayminus": down,
                "color": POINT,
                "thickness": 2,
                "width": 4,
            },
            customdata=[[interval_text(p["ci95_pct"]), p["near_sales"]] for p in points],
            hovertemplate="%{x} : %{y:+.1f}"
            + unit
            + "<br>"
            + t("col_interval")
            + " : %{customdata[0]}<br>"
            + t("chart_near_sales")
            + " : %{customdata[1]}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_yaxes(title=t("axis_gap_near_far"), ticksuffix=unit, zeroline=False)
    fig.update_xaxes(title=t("axis_half_year"), type="category")
    return base_layout(fig, height=420)


def _trend_chart(trends: list[dict[str, Any]]) -> go.Figure:
    fig = go.Figure()
    frame = pd.DataFrame(trends)
    for ring in ("near", "far"):
        part = frame[frame["ring"] == ring].sort_values("half_year")
        fig.add_trace(
            go.Scatter(
                x=[_half_label(h) for h in part["half_year"]],
                y=part["median_price_m2"],
                name=t(f"ring_{ring}"),
                mode="lines+markers",
                line={"color": RING_COLOURS[ring], "width": 2},
                marker={"size": 8, "line": {"color": "#ffffff", "width": 2}},
                customdata=part["sales"],
                hovertemplate="%{x}: %{y:,.0f} €/m²<br>"
                + t("axis_sales")
                + " : %{customdata}<extra>%{fullData.name}</extra>",
            )
        )
    fig.update_yaxes(title=t("axis_price_m2"), rangemode="tozero")
    fig.update_xaxes(title=t("axis_half_year"), type="category")
    return base_layout(fig, height=360)


def _estimate_rows(result: dict[str, Any]) -> pd.DataFrame:
    rob = result["robustness"]
    rows = [
        ("row_main", result["main"]),
        ("row_fake_opening", result["placebos"]["fake_opening_2022"]),
        ("row_fake_ring", result["placebos"]["fake_ring_3_4km"]),
        ("row_without_pleyel", rob["without_Saint-Denis - Pleyel"]),
        ("row_station_quarter", rob["station_by_quarter_fe"]),
        ("row_keep_served", rob["keep_homes_already_on_line_14"]),
    ]
    return pd.DataFrame(
        {
            t("col_estimate"): [t(key) for key, _ in rows],
            t("col_effect"): [pct(e["effect_pct"]) for _, e in rows],
            t("col_interval"): [interval_text(e["ci95_pct"]) for _, e in rows],
            t("col_zero_inside"): [
                t("yes") if includes_zero(e["ci95_pct"]) else t("no") for _, e in rows
            ],
            t("col_sales"): [count(e["sales"]) for _, e in rows],
        }
    )


def _station_rows(stations: list[dict[str, Any]]) -> pd.DataFrame:
    def n(value: int | None) -> str:
        return count(value) if value is not None else t("under_10")

    return pd.DataFrame(
        {
            t("col_station"): [s["station"] for s in stations],
            t("col_opened"): [s["opened_on"] for s in stations],
            t("col_near_before"): [n(s["near_before"]) for s in stations],
            t("col_near_after"): [n(s["near_after"]) for s in stations],
            t("col_far_before"): [n(s["far_before"]) for s in stations],
            t("col_far_after"): [n(s["far_after"]) for s in stations],
        }
    )


def render() -> None:
    """Draw page 4 from the published study results."""
    st.title(t("page_metro"))
    st.markdown(t("metro_intro"))
    try:
        result = load_study()
    except Exception as error:  # Release without the study yet: say so
        st.error(t("study_error", error=error))
        return

    main = result["main"]
    placebo = result["placebos"]["fake_opening_2022"]
    values = {
        "effect": pct(main["effect_pct"]),
        "interval": interval_text(main["ci95_pct"]),
        "placebo": pct(placebo["effect_pct"]),
        "ring": pct(result["placebos"]["fake_ring_3_4km"]["effect_pct"]),
    }
    kind = verdict(result)
    box = st.success if kind == "effect" else st.info
    box(t(f"finding_{kind}", **values))
    st.caption(t("finding_limit"))

    c1, c2, c3 = st.columns(3)
    c1.metric(t("metric_effect"), values["effect"])
    c2.metric(t("metric_interval"), values["interval"])
    c3.metric(t("metric_sales"), count(main["sales"]))

    st.subheader(t("event_title"))
    st.caption(t("event_caption"))
    st.plotly_chart(_event_chart(result["event_study"]["points"]), width="stretch")
    with st.expander(t("table_view")):
        st.dataframe(
            pd.DataFrame(
                {
                    t("axis_half_year"): [
                        _half_label(p["half_year"]) for p in result["event_study"]["points"]
                    ],
                    t("col_effect"): [
                        pct(p["effect_pct"]) for p in result["event_study"]["points"]
                    ],
                    t("col_interval"): [
                        interval_text(p["ci95_pct"]) for p in result["event_study"]["points"]
                    ],
                    t("chart_near_sales"): [
                        p["near_sales"] for p in result["event_study"]["points"]
                    ],
                }
            ),
            width="stretch",
            hide_index=True,
        )

    st.subheader(t("trend_title"))
    st.caption(t("trend_caption"))
    st.plotly_chart(_trend_chart(result["trends"]), width="stretch")

    st.subheader(t("checks_title"))
    st.caption(t("checks_caption"))
    st.dataframe(_estimate_rows(result), width="stretch", hide_index=True)

    with st.expander(t("stations_title")):
        st.dataframe(_station_rows(result["stations"]), width="stretch", hide_index=True)
    with st.expander(t("study_method_title")):
        st.markdown(t("study_method"))
    with st.expander(t("study_limits_title")):
        st.markdown(t("study_limits"))
