"""Page 5 — Mon conseiller logement: a chat over the app's data and official rules (Phase 8).

The profile (salary, deposit, workplace, size, max commute, type) is asked
once, kept only in the session and editable. Each question goes through
assistant.agent.ask: tools on the published tables, checked answer, one retry,
raw tool results otherwise. The notice is fixed text, never model output.
API keys come from Streamlit secrets (or environment variables locally).
"""

import os
from typing import Any

import streamlit as st

from app.costs import dbt_vars
from app.data import load_price_model, load_rules_passages, load_tables
from app.i18n import count, eur, lang, t
from assistant.agent import Outcome, ask, raw_results_markdown
from assistant.guardrails import NOTICE, DailyCap
from assistant.llm_client import load_config, make_client
from assistant.rag.embed import embed
from assistant.schema import AssistantAnswer, Option
from assistant.tools import HUBS, AssistantData

CONFIG = load_config()


def secret(name: str) -> str | None:
    """A key from Streamlit secrets, else from the environment; None if absent."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except FileNotFoundError:  # no secrets.toml at all (local run)
        pass
    return os.environ.get(name)


@st.cache_resource(show_spinner=False)
def daily_cap() -> DailyCap:
    """One counter for the whole app process (guardrails.DailyCap)."""
    return DailyCap(CONFIG["limits"]["questions_per_day"])


def assistant_data(voyage_key: str) -> AssistantData:
    """What the tools read, from the same Release as the other pages."""
    tables, manifest = load_tables()
    models, inputs, meta = load_price_model()
    settings = CONFIG["embeddings"]

    def embed_query(question: str) -> list[float]:
        vectors, _ = embed([question], input_type="query", settings=settings, api_key=voyage_key)
        return vectors[0]

    return AssistantData(
        true_cost=tables["mart_true_cost"],
        commute=tables["mart_commute"],
        communes=tables["dim_commune"],
        price_models=models,
        price_inputs=inputs,
        price_meta=meta,
        passages=load_rules_passages(),
        embed_query=embed_query,
        release={"tag": manifest["release"], "exported": manifest["exported_at_utc"][:10]},
    )


def _profile_form(tables: dict[str, Any]) -> None:
    """Ask the profile once; saved in the session only."""
    hubs = tables["mart_commute"][["hub_id", "hub_name"]].drop_duplicates()
    names = dict(zip(hubs["hub_id"], hubs["hub_name"], strict=True))
    current = st.session_state.get("assistant_profile", {})
    with st.form("assistant_profile_form"):
        c1, c2, c3 = st.columns(3)
        salary = c1.number_input(
            t("in_salary"),
            1000,
            30000,
            int(current.get("net_salary_eur_month", dbt_vars()["net_salary_eur_month"])),
            100,
        )
        deposit = c2.number_input(
            t("in_deposit"), 0, 2_000_000, int(current.get("deposit_eur", 30_000)), 5_000
        )
        hub_ids = [h for h in HUBS if h in names]
        hub = c3.selectbox(
            t("in_hub"),
            hub_ids,
            format_func=names.get,
            index=hub_ids.index(current.get("hub_id", hub_ids[0])),
        )
        c4, c5, c6 = st.columns(3)
        ptype = c4.radio(
            t("in_type"),
            ["flat", "house"],
            format_func=t,
            horizontal=True,
            index=["flat", "house"].index(current.get("property_type", "flat")),
        )
        surface = c5.number_input(t("in_surface"), 9, 300, int(current.get("surface_m2", 53)), 1)
        commute = c6.slider(
            t("in_commute"), 15, 120, int(current.get("max_commute_minutes", 60)), 5
        )
        if st.form_submit_button(t("profile_save"), type="primary"):
            st.session_state["assistant_profile"] = {
                "net_salary_eur_month": salary,
                "deposit_eur": deposit,
                "hub_id": hub,
                "surface_m2": surface,
                "max_commute_minutes": commute,
                "property_type": ptype,
            }
            st.session_state["assistant_editing"] = False
            st.rerun()


def _option(o: Option) -> None:
    with st.container(border=True):
        st.markdown(f"**{o.commune_name}** ({o.commune_code})")
        c = o.costs_10y_eur
        a, b, d = st.columns(3)
        a.metric(t("opt_total"), f"{eur(c.total_low)} – {eur(c.total_high)}")
        minutes = o.commute.minutes_one_way
        b.metric(t("opt_commute"), "> 4 h" if minutes is None else f"{minutes} min")
        pr = o.price_range
        if pr.low_eur is not None and pr.high_eur is not None:
            d.metric(t("opt_range"), f"{eur(pr.low_eur)} – {eur(pr.high_eur)}")
        st.caption(
            t(
                "opt_breakdown",
                purchase=eur(c.purchase),
                buying=eur(c.buying_costs),
                transit=eur(c.commute_pass),
                energy=eur(c.energy),
                reno_low=eur(c.renovation_low),
                reno_high=eur(c.renovation_high),
            )
        )
        flags = [
            t(k)
            for k, on in (
                ("risk_flood", o.risks.flood_zone),
                ("risk_flood_high", o.risks.flood_high_probability),
                ("risk_clay", o.risks.clay_shrink_swell_high),
            )
            if on
        ]
        st.caption(
            t("opt_energy", fg=f"{o.energy.fg_share_pct:g}", kwh=o.energy.expected_kwh_m2_year)
            + " · "
            + (" · ".join(f"⚠ {f}" for f in flags) if flags else t("risk_none"))
        )
        if o.note:
            st.caption(o.note)


def show_answer(answer: AssistantAnswer) -> None:
    """Render a checked answer: card, rules with citations, or a plain message."""
    st.markdown(answer.message)
    if answer.comparison:
        card = answer.comparison
        st.markdown(card.summary)
        for option in card.options:
            _option(option)
        st.markdown(f"**{t('what_to_check')}**")
        st.markdown("\n".join(f"- {item}" for item in card.what_to_check_before_buying))
        with st.expander(t("sources_title")):
            for s in card.sources:
                st.markdown(
                    f"- {s.title}"
                    + (f" — {s.url}" if s.url else "")
                    + (f" ({s.date})" if s.date else "")
                )
    if answer.rules:
        st.markdown(answer.rules.answer)
        st.markdown(f"**{t('citations_title')}**")
        for c in answer.rules.citations:
            st.markdown(
                f"- [{c.title}]({c.url}) — "
                + t("cited_dates", updated=c.source_updated, fetched=c.fetched)
            )


def show_outcome(out: Outcome) -> None:
    """An answered question, or the raw tool results when no answer passed the checks."""
    if out.answer is not None:
        show_answer(out.answer)
    else:
        st.warning(t("raw_intro"))
        with st.expander(t("raw_title")):
            st.markdown(raw_results_markdown(out.tool_runs))
    st.caption(t("answer_meta", seconds=f"{out.seconds:.0f}", tools=count(len(out.tool_runs))))


def render() -> None:
    """Draw page 5."""
    st.title(t("page_assistant"))
    st.markdown(t("assistant_intro"))
    st.info(NOTICE[lang()])

    anthropic_key, voyage_key = secret("ANTHROPIC_API_KEY"), secret("VOYAGE_API_KEY")
    if not anthropic_key or not voyage_key:
        st.warning(t("assistant_unavailable", reason="API key"))
        return
    try:
        data = assistant_data(voyage_key)
    except Exception as error:  # Release without the passages yet: say so
        st.warning(t("assistant_unavailable", reason=error))
        return

    tables, _ = load_tables()
    profile = st.session_state.get("assistant_profile")
    if profile is None or st.session_state.get("assistant_editing"):
        st.subheader(t("profile_title"))
        _profile_form(tables)
        return
    with st.expander(
        t(
            "profile_summary",
            salary=eur(profile["net_salary_eur_month"]),
            surface=profile["surface_m2"],
            minutes=profile["max_commute_minutes"],
        )
    ):
        if st.button(t("profile_edit")):
            st.session_state["assistant_editing"] = True
            st.rerun()

    history = st.session_state.setdefault("assistant_history", [])
    for question, outcome in history:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            show_outcome(outcome)

    question = st.chat_input(t("ask_placeholder"))
    if not question:
        return
    if len(history) >= CONFIG["limits"]["questions_per_session"]:
        st.warning(t("cap_session"))
        return
    if not daily_cap().take():
        st.warning(t("cap_day"))
        return
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"), st.spinner(t("assistant_working")):
        client = make_client(CONFIG["llm"], api_key=anthropic_key)
        outcome = ask(question, profile, lang(), data, client, CONFIG["llm"]["max_tool_rounds"])
        show_outcome(outcome)
    history.append((question, outcome))
