"""Page 3 — Estimer un bien: price estimate, its 10-90% range and why (SHAP).

The home is placed at its commune's population centre (D75): the user gives a
commune, not an address. The accuracy quoted on the page is the 2025 hold-out
measured in that same mode (ml/train.py).
"""

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data import load_price_model
from app.i18n import eur, lang, pct, t
from app.style import SLOTS, base_layout
from ml.features import (
    ENERGY_CLASSES,
    FEATURES,
    PARIS_CENTRE_LAT,
    PARIS_CENTRE_LON,
    as_categories,
    distance_km,
)
from ml.train import predict

# SHAP values summed into groups a non-specialist can read
GROUPS = {
    "grp_location": (
        "commune_code",
        "department_code",
        "latitude",
        "longitude",
        "distance_to_paris_km",
    ),
    "grp_local_prices": ("commune_prev_year_median_m2",),
    "grp_income": ("median_living_standard_eur",),
    "grp_surface": ("surface_m2",),
    "grp_rooms": ("main_rooms",),
    "grp_type": ("property_type",),
    "grp_energy": ("energy_class", "energy_source"),
    "grp_date": ("sale_year", "sale_month"),
}
RAISES, LOWERS = SLOTS[0], SLOTS[7]  # diverging poles blue / red, sign also written
DEFAULT_COMMUNE = "75115"  # Paris 15e: the area with the most sales in 2025 (3,122)


def home_row(
    inputs: pd.DataFrame,
    commune_code: str,
    property_type: str,
    surface_m2: float,
    main_rooms: int,
    energy_class: str,
) -> pd.DataFrame:
    """The model's input row for the described home (energy label as a real DPE)."""
    row = inputs[
        (inputs["commune_code"].astype(str) == commune_code)
        & (inputs["property_type"].astype(str) == property_type)
    ].copy()
    row = row.assign(
        surface_m2=float(surface_m2),
        main_rooms=int(main_rooms),
        energy_class=energy_class,
        energy_source="dpe_exact",
        longitude=row["centre_longitude"],
        latitude=row["centre_latitude"],
    )
    row["distance_to_paris_km"] = distance_km(
        row["longitude"], row["latitude"], PARIS_CENTRE_LON, PARIS_CENTRE_LAT
    )
    return as_categories(row, inputs[["commune_code", "department_code"]].drop_duplicates())


def explain(model: lgb.Booster, row: pd.DataFrame) -> tuple[float, dict[str, float]]:
    """SHAP (TreeSHAP, computed by LightGBM) of the estimate, grouped.

    Returns the starting point in €/m² (the model's average) and each group's
    effect in % on the price; they multiply out exactly to the estimate.
    """
    contrib = model.predict(row[FEATURES], pred_contrib=True)[0]
    by_feature = dict(zip(FEATURES, contrib[:-1], strict=True))
    effects = {
        group: float(100 * (np.exp(sum(by_feature[f] for f in features)) - 1))
        for group, features in GROUPS.items()
    }
    return float(np.exp(contrib[-1])), effects


def effect_range(values: list[float], pad_share: float = 0.2) -> list[float]:
    """The x-axis range: 0 and every bar, plus room for the labels outside the bars.

    On a phone the plot is ~250 px wide: without the padding the longest bar's
    label and the labels left of negative bars are cut off.
    """
    low, high = min(0.0, *values), max(0.0, *values)
    pad = pad_share * ((high - low) or 1.0)
    return [low - pad if low < 0 else low - pad / 4, high + pad]


def _effect_chart(start: float, effects: dict[str, float]) -> go.Figure:
    suffix = " %" if lang() == "fr" else "%"  # French puts a space before %
    order = sorted(effects, key=lambda g: abs(effects[g]))
    values = [effects[g] for g in order]
    fig = go.Figure(
        go.Bar(
            x=values,
            y=[t(g) for g in order],
            orientation="h",
            marker={
                "color": [RAISES if v >= 0 else LOWERS for v in values],
                "line": {"color": "#ffffff", "width": 2},
            },
            text=[pct(v, decimals=0) for v in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y} : %{x:+.1f}" + suffix + "<extra></extra>",
        )
    )
    fig.update_xaxes(
        title=t("axis_effect", start=eur(start)),
        ticksuffix=suffix,
        zeroline=True,
        range=effect_range(values),
    )
    fig.update_yaxes(tickformat="")
    return base_layout(fig, height=380)


def render() -> None:
    """Draw page 3 (needs only the model files, not the tables)."""
    st.title(t("page_estimate"))
    st.markdown(t("estimate_intro"))
    try:
        models, inputs, meta = load_price_model()
    except Exception as error:  # Release without the model yet: say so
        st.error(t("model_error", error=error))
        return

    names = (
        inputs[["commune_code", "commune_name"]]
        .drop_duplicates()
        .astype(str)
        .sort_values("commune_name")
    )
    labels = dict(zip(names["commune_code"], names["commune_name"], strict=True))
    c1, c2, c3 = st.columns([2, 1, 1])
    codes = list(labels)
    commune = c1.selectbox(
        t("in_commune"),
        codes,
        index=codes.index(DEFAULT_COMMUNE) if DEFAULT_COMMUNE in labels else 0,
        format_func=lambda c: f"{labels[c]} ({c})",
        key="est_commune",
    )
    ptype = c2.radio(
        t("in_type"), ["flat", "house"], format_func=t, horizontal=True, key="est_type"
    )
    energy = c3.selectbox(
        t("in_energy"), ENERGY_CLASSES, index=3, help=t("in_energy_help"), key="est_energy"
    )
    c4, c5 = st.columns(2)
    surface = c4.number_input(t("in_surface"), 9, 300, 50, step=1, key="est_surface")
    rooms = c5.number_input(t("in_rooms"), 1, 10, 2, step=1, key="est_rooms")

    row = home_row(inputs, commune, ptype, surface, rooms, energy)
    pred = predict(models, row, meta["range_margin_log"]).iloc[0]
    when = meta["app_prediction_date"]
    st.subheader(t("estimate_result", date=f"{when['month']:02d}/{when['year']}"))
    m1, m2 = st.columns(2)
    m1.metric(t("estimate_price"), eur(pred["estimate"] * surface))
    m2.metric(t("estimate_m2"), eur(pred["estimate"]) + "/m²")
    st.markdown(
        t(
            "estimate_range",
            low=eur(pred["low"] * surface),
            high=eur(pred["high"] * surface),
            low_m2=eur(pred["low"]),
            high_m2=eur(pred["high"]),
        )
    )
    accuracy: dict[str, Any] = meta["test_commune_centre"]
    st.caption(
        t(
            "estimate_accuracy",
            pct=f"{accuracy['median_pct_error']:.0f}",
            coverage=f"{accuracy['range_coverage_pct']:.0f}",
        )
    )

    st.subheader(t("why_title"))
    start, effects = explain(models["estimate"], row)
    st.caption(t("why_caption", start=eur(start)))
    st.plotly_chart(_effect_chart(start, effects), width="stretch")
    with st.expander(t("table_view")):
        st.dataframe(
            pd.DataFrame(
                {t("why_factor"): [t(g) for g in effects], t("why_effect"): effects.values()}
            ).round(1),
            width="stretch",
            hide_index=True,
        )
    with st.expander(t("estimate_limits_title")):
        st.markdown(t("estimate_limits"))
