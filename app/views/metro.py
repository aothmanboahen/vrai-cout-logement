"""Page 4 — L'effet métro. Placeholder until the Phase 7 Line 14 study (D68)."""

import streamlit as st

from app.i18n import t


def render() -> None:
    """Draw page 4 (what it will show, and when)."""
    st.title(t("page_metro"))
    st.info(t("metro_placeholder"))
