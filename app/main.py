"""Streamlit entry point: `make app` (= uv run streamlit run app/main.py).

Five pages, FR/EN toggle in the sidebar, data from the latest export Release
(app/data.py), including the price model (page 3), the Line 14 study (page 4)
and the rules passages of the assistant (page 5).
"""

import sys
from pathlib import Path

# `streamlit run app/main.py` puts app/ on sys.path, not the repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from app.data import load_tables  # noqa: E402
from app.i18n import LANGUAGES, t  # noqa: E402
from app.views import assistant, estimate, market, metro, where_to_buy  # noqa: E402

st.set_page_config(page_title="Le vrai coût d'un logement", page_icon="🏠", layout="wide")

# a shared link can choose the language: ?lang=en
if "lang" not in st.session_state and st.query_params.get("lang") in LANGUAGES:
    st.session_state["lang"] = st.query_params["lang"]

with st.sidebar:
    st.radio(
        "Langue / Language",
        list(LANGUAGES),
        format_func=LANGUAGES.get,
        key="lang",
        horizontal=True,
    )

try:
    with st.spinner("…"):
        tables, manifest = load_tables()
except Exception as error:  # network or Release problem: say so instead of a traceback
    st.error(t("data_error", error=error))
    st.stop()

pages = [
    st.Page(
        lambda: where_to_buy.render(tables), title=t("page_where"), url_path="acheter", default=True
    ),
    st.Page(lambda: market.render(tables), title=t("page_market"), url_path="marche"),
    st.Page(estimate.render, title=t("page_estimate"), url_path="estimer"),
    st.Page(metro.render, title=t("page_metro"), url_path="metro"),
    st.Page(assistant.render, title=t("page_assistant"), url_path="conseiller"),
]
st.navigation(pages).run()

st.sidebar.caption(
    t(
        "data_source",
        release=manifest["release"],
        exported=manifest["exported_at_utc"][:10],
        licence=manifest["licence_note"],
    )
)
