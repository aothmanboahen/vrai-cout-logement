"""Page 3 — Estimer un bien. Placeholder until the Phase 6 price model (D68)."""

import streamlit as st

from app.i18n import t


def render() -> None:
    """Draw page 3 (what it will do, and when)."""
    st.title(t("page_estimate"))
    st.info(t("estimate_placeholder"))
