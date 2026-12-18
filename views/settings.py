"""Settings page: Groq connection check, model/prompt configuration, theme, and session resets."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import render_page_header
from core.groq_client import (
    SUPPORTED_GROQ_MODELS,
    GroqClient,
    GroqClientError,
    get_groq_config,
)
from core.session_state import (
    invalidate_analysis_results,
    invalidate_if_stale,
    persist_current_state,
    reset_entire_session,
)


def render_settings_page() -> None:
    """Render application configuration, diagnostics, and session management."""
    render_page_header(
        title="Settings & Diagnostics",
        subtitle="Manage Groq model configuration, prompt versions, UI theme, and session reset controls.",
        badge="System Configuration",
    )

    groq_cfg = get_groq_config()

    col_api, col_model = st.columns(2)

    with col_api:
        st.markdown("#### Groq API Configuration")
        if groq_cfg["configured"]:
            st.success(f"API Key Status: Configured ({groq_cfg['masked_key']})")
        else:
            st.warning("API Key Status: Missing — Live AI operations are disabled.")
            st.caption("Set `GROQ_API_KEY` in `.env` (local) or Streamlit Cloud Secrets.")

        if st.button("🔌 Test Groq Connection", width="stretch", disabled=not groq_cfg["configured"]):
            with st.spinner("Testing Groq API connectivity..."):
                try:
                    client = GroqClient(model=st.session_state.get("groq_model"))
                    ok, msg = client.test_connection()
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
                except GroqClientError as exc:
                    st.error(str(exc))

    with col_model:
        st.markdown("#### Model & Prompt Engineering")
        model_opts = list(SUPPORTED_GROQ_MODELS)
        curr_model = st.session_state.get("groq_model", groq_cfg["model"])
        if curr_model not in model_opts:
            model_opts.insert(0, curr_model)

        selected_model = st.selectbox(
            "Active Groq Model",
            options=model_opts,
            index=model_opts.index(curr_model),
            help="Configurable via GROQ_MODEL environment variable or selected here for the current session.",
        )
        if selected_model != st.session_state.get("groq_model"):
            st.session_state["groq_model"] = selected_model
            invalidate_if_stale(st.session_state)
            persist_current_state(st.session_state)

        prompt_opts = ["v2", "v1"]
        curr_prompt = st.session_state.get("prompt_version", "v2")
        selected_prompt = st.selectbox(
            "Candidate Scoring Prompt Version",
            options=prompt_opts,
            index=prompt_opts.index(curr_prompt) if curr_prompt in prompt_opts else 0,
            format_func=lambda v: (
                "v2 — Evidence-Anchored Deterministic Rubric (Recommended)"
                if v == "v2"
                else "v1 — Initial Structured Scoring Prompt"
            ),
        )
        if selected_prompt != st.session_state.get("prompt_version"):
            st.session_state["prompt_version"] = selected_prompt
            invalidate_if_stale(st.session_state)
            persist_current_state(st.session_state)

    st.markdown("---")
    c_theme, c_rubric = st.columns(2)
    with c_theme:
        st.markdown("#### Appearance")
        curr_theme = st.session_state.get("theme_mode", "dark")
        chosen_theme = st.radio(
            "Color Theme",
            options=["dark", "light"],
            index=0 if curr_theme == "dark" else 1,
            format_func=lambda m: "Dark Mode (Default Enterprise)" if m == "dark" else "Light Mode",
            horizontal=True,
        )
        if chosen_theme != curr_theme:
            st.session_state["theme_mode"] = chosen_theme
            st.rerun()

    with c_rubric:
        st.markdown("#### Transparent Academic Rubric (100 Points)")
        rubric_df = pd.DataFrame(
            [
                {"Criterion": "Must-have skills", "Max Points": 50},
                {"Criterion": "Nice-to-have skills", "Max Points": 15},
                {"Criterion": "Relevant experience", "Max Points": 20},
                {"Criterion": "Relevant projects", "Max Points": 10},
                {"Criterion": "Relevant certifications", "Max Points": 5},
            ]
        )
        st.dataframe(rubric_df, width="stretch", hide_index=True)

    st.markdown("#### Descriptive Match Score Bands")
    b1, b2, b3 = st.columns(3)
    with b1:
        ex_min = st.number_input("Excellent Match Min", min_value=70, max_value=100, value=int(st.session_state.get("band_excellent_min", 90)), step=1)
    with b2:
        st_min = st.number_input("Strong Match Min", min_value=50, max_value=int(ex_min), value=min(int(ex_min), int(st.session_state.get("band_strong_min", 75))), step=1)
    with b3:
        mo_min = st.number_input("Moderate Match Min", min_value=20, max_value=int(st_min), value=min(int(st_min), int(st.session_state.get("band_moderate_min", 60))), step=1)
    st.session_state["band_excellent_min"] = float(ex_min)
    st.session_state["band_strong_min"] = float(st_min)
    st.session_state["band_moderate_min"] = float(mo_min)
    persist_current_state(st.session_state)

    st.markdown("---")
    st.markdown("#### Destructive Session Controls")
    d1, d2 = st.columns(2)

    with d1:
        if st.button("🧹 Clear Evaluation Results", width="stretch"):
            st.session_state["confirm_clear_results"] = True
        if st.session_state.get("confirm_clear_results"):
            st.warning("Confirm clearing all AI evaluation scores and shortlist results?")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Yes, Clear Results", type="primary", width="stretch"):
                    invalidate_analysis_results(st.session_state)
                    if st.session_state.get("persistence_enabled"):
                        from core.persistence import PersistenceStore

                        PersistenceStore().clear_saved_analysis(
                            str(st.session_state.get("workspace_id", "local-default")),
                            keep_dataset_and_jd=True,
                        )
                        persist_current_state(st.session_state)
                    st.session_state["confirm_clear_results"] = False
                    st.success("Evaluation results cleared.")
                    st.rerun()
            with cc2:
                if st.button("Cancel", key="cancel_clear", width="stretch"):
                    st.session_state["confirm_clear_results"] = False
                    st.rerun()

    with d2:
        if st.button("🔄 Reset Entire Application Session", width="stretch"):
            st.session_state["confirm_reset_app"] = True
        if st.session_state.get("confirm_reset_app"):
            st.error("Confirm resetting all datasets, job descriptions, evaluations, and settings?")
            rc1, rc2 = st.columns(2)
            with rc1:
                if st.button("Yes, Reset Everything", type="primary", width="stretch"):
                    reset_entire_session(st.session_state)
                    st.success("Application session reset.")
                    st.rerun()
            with rc2:
                if st.button("Cancel", key="cancel_reset", width="stretch"):
                    st.session_state["confirm_reset_app"] = False
                    st.rerun()

    st.markdown("---")
    st.markdown("#### Application Information")
    st.markdown(
        """
        - **Application:** TalentMatch AI — Intelligent Resume Shortlisting Assistant
        - **Assignment ID:** AI-12 (Generative AI)
        - **Version:** v1.0.0
        - **Stack:** Python 3.11 • Streamlit • Groq API • Pandas • Plotly • Pydantic • Pytest
        """
    )
