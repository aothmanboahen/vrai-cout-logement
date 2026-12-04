"""Chart colours and layout, from the validated reference palette (dataviz skill).

Light theme only (.streamlit/config.toml): dark mode would need its own
validated steps. Categorical slots are assigned in fixed order and follow the
entity (a département keeps its colour whatever is filtered). Four light
slots are under 3:1 contrast on white, so every chart has a table view.
"""

import plotly.graph_objects as go

# categorical slots 1-8, fixed order (adjacent pairs pass the CVD checks)
SLOTS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
# sequential blue, steps 100 -> 700 (magnitude: light = low, dark = high)
BLUE_RAMP = (
    "#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
    "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e",
)  # fmt: skip
NEUTRAL = "#c2c2c2"  # areas out of reach on the map
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"

# cost components, in stacking order (slots 1-5); renovation range = slot 5 hatched
COMPONENT_COLOURS = {
    "purchase_eur": SLOTS[0],
    "buying_costs_eur": SLOTS[1],
    "commute_eur": SLOTS[2],
    "energy_eur": SLOTS[3],
    "renovation_low_eur": SLOTS[4],
    "renovation_range_eur": SLOTS[4],
}
DEPARTEMENT_COLOURS = dict(
    zip(("75", "77", "78", "91", "92", "93", "94", "95"), SLOTS, strict=True)
)
TYPE_COLOURS = {"flat": SLOTS[0], "house": SLOTS[1]}


def base_layout(fig: go.Figure, *, height: int = 420) -> go.Figure:
    """Recessive grid and axes, system sans, legend above the plot in trace order."""
    from app.i18n import lang

    fig.update_layout(
        height=height,
        # French: 1 234,5 ; English: 1,234.5 (plotly "decimal + thousands")
        separators=", " if lang() == "fr" else ".,",
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font={"family": 'system-ui, -apple-system, "Segoe UI", sans-serif', "color": TEXT_PRIMARY},
        margin={"l": 8, "r": 8, "t": 40, "b": 8},
        legend={
            "orientation": "h",
            "traceorder": "normal",
            "y": 1.02,
            "yanchor": "bottom",
            "x": 0,
            "font": {"color": TEXT_SECONDARY},
        },
        hoverlabel={"bgcolor": SURFACE, "font": {"color": TEXT_PRIMARY}},
    )
    fig.update_xaxes(
        gridcolor=GRID, linecolor=AXIS, tickfont={"color": TEXT_SECONDARY}, zeroline=False
    )
    fig.update_yaxes(
        gridcolor=GRID,
        linecolor=AXIS,
        tickfont={"color": TEXT_SECONDARY},
        zeroline=False,
        tickformat=",.0f",  # full numbers with thousands separators, no "11k"
    )
    return fig
