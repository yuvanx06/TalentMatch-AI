"""Page 9 — Settings, Appearance, Workspace Storage & System Diagnostics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import render_page_header, render_status_pill
from core.data_processor import apply_hard_filters
from core.groq_client import (
    SUPPORTED_GROQ_MODELS,
    GroqClient,
    GroqClientError,
    get_groq_config,
)
from core.persistence import (
    PersistenceStore,
    export_session_json,
    import_session_json,
)
from core.session_state import (
    invalidate_analysis_results,
    invalidate_if_stale,
    persist_current_state,
    reset_entire_session,
)


def render_settings_page() -> None:
    """Render grouped application configuration, appearance, storage, and diagnostics."""
    render_page_header(
        title="Settings & Workspace Control",
        subtitle="Manage Groq model selection, theme and reduced-motion preferences, rubric display bands, and persistent storage.",
        badge="System Configuration",
    )

    groq_cfg = get_groq_config()

    # =========================================================
    # 1. AI CONFIGURATION
    # =========================================================
    st.markdown("### 1. AI Configuration")
    col_api, col_model = st.columns(2)

    with col_api:
        st.markdown("**Groq Credential & Connectivity**")
        if groq_cfg["configured"]:
            render_status_pill(f"API Key Configured ({groq_cfg['masked_key']})", tone="success")
        else:
            render_status_pill("API Key Missing — Live AI Disabled", tone="warning")
            st.caption("Configure `GROQ_API_KEY` in `.env` (local) or Streamlit Cloud Secrets.")

        st.markdown("")
        if st.button("⚡ Test Groq Connection", width="stretch", disabled=not groq_cfg["configured"]):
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
        st.markdown("**Model & Prompt Engineering**")
        model_opts = list(SUPPORTED_GROQ_MODELS)
        curr_model = st.session_state.get("groq_model", groq_cfg["model"])
        if curr_model not in model_opts:
            model_opts.insert(0, curr_model)

        selected_model = st.selectbox(
            "Active Groq Model",
            options=model_opts,
            index=model_opts.index(curr_model),
            help="Configurable via GROQ_MODEL environment variable or selected for this workspace.",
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

    # =========================================================
    # 2. APPEARANCE & ACCESSIBILITY
    # =========================================================
    st.markdown("---")
    st.markdown("### 2. Appearance & Accessibility")
    c_theme, c_rubric = st.columns(2)
    with c_theme:
        curr_theme = st.session_state.get("theme_mode", "dark")
        chosen_theme = st.radio(
            "Color Theme",
            options=["dark", "light"],
            index=0 if curr_theme == "dark" else 1,
            format_func=lambda m: "Dark Hybrid Enterprise (Default)" if m == "dark" else "Light Enterprise",
            horizontal=True,
            key="settings_theme_radio",
        )
        if chosen_theme != curr_theme:
            st.session_state["theme_mode"] = chosen_theme
            st.rerun()

        curr_motion = bool(st.session_state.get("reduced_motion", False))
        new_motion = st.checkbox(
            "Reduced Motion (Disable transitions & pulse animations)",
            value=curr_motion,
            key="settings_reduced_motion",
        )
        if new_motion != curr_motion:
            st.session_state["reduced_motion"] = new_motion
            st.rerun()

    with c_rubric:
        st.markdown("**Transparent Academic Rubric (100 Points)**")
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

    st.markdown("**Match Display Band Thresholds (Presentation Labels Only)**")
    b1, b2, b3 = st.columns(3)
    with b1:
        ex_min = st.number_input("Very High / Excellent Min", min_value=70, max_value=100, value=int(st.session_state.get("band_excellent_min", 90)), step=1)
    with b2:
        st_min = st.number_input("High / Strong Min", min_value=50, max_value=int(ex_min), value=min(int(ex_min), int(st.session_state.get("band_strong_min", 75))), step=1)
    with b3:
        mo_min = st.number_input("Moderate Min", min_value=20, max_value=int(st_min), value=min(int(st_min), int(st.session_state.get("band_moderate_min", 60))), step=1)
    st.session_state["band_excellent_min"] = float(ex_min)
    st.session_state["band_strong_min"] = float(st_min)
    st.session_state["band_moderate_min"] = float(mo_min)
    persist_current_state(st.session_state)

    # =========================================================
    # 3. WORKSPACE & STORAGE
    # =========================================================
    st.markdown("---")
    st.markdown("### 3. Workspace & Persistent Storage")
    ws_id = str(st.session_state.get("workspace_id", "local-default"))
    pers_enabled = bool(st.session_state.get("persistence_enabled", False))
    last_saved = st.session_state.get("last_saved_at") or "Not saved yet"
    eval_cnt = len(st.session_state.get("evaluations", {}))

    df = st.session_state.get("candidates_df")
    pending_cnt = 0
    if df is not None and not df.empty:
        f_res = apply_hard_filters(
            df,
            min_experience=float(st.session_state.get("min_experience", 0.0)),
            degree_requirement=str(st.session_state.get("degree_requirement", "Any")),
        )
        pending_cnt = max(0, f_res.eligible_count - eval_cnt)

    w1, w2, w3, w4, w5 = st.columns(5)
    w1.metric("Workspace", ws_id)
    w2.metric("Persistence", "SQLite Local" if pers_enabled else "Cloud JSON")
    w3.metric("Saved Evals", eval_cnt)
    w4.metric("Pending Evals", pending_cnt)
    w5.metric("Last Saved", last_saved if last_saved == "Not saved yet" else last_saved.split(" ")[0])

    st.caption(f"Last saved timestamp: **{last_saved}**")

    st.markdown("#### Portable Session & Destructive Controls")
    act1, act2, act3, act4 = st.columns(4)
    with act1:
        st.download_button(
            "📦 Export Analysis Session",
            data=export_session_json(st.session_state),
            file_name=f"talentmatch_session_{ws_id}.json",
            mime="application/json",
            width="stretch",
        )
    with act2:
        if st.button("✕ Clear Saved Analysis", width="stretch"):
            st.session_state["confirm_clear_results"] = True
    with act3:
        if st.button("+ Start New Analysis", width="stretch"):
            st.session_state["confirm_clear_results"] = True
    with act4:
        if st.button("↺ Reset Entire Session", width="stretch"):
            st.session_state["confirm_reset_app"] = True

    if st.session_state.get("confirm_clear_results"):
        st.warning("Confirm permanently clearing all saved AI evaluation scores and shortlist results for this workspace?")
        cc1, cc2 = st.columns(2)
        with cc1:
            if st.button("Yes, Clear Saved Analysis", type="primary", width="stretch", key="settings_yes_clear"):
                invalidate_analysis_results(st.session_state)
                if pers_enabled:
                    PersistenceStore().clear_saved_analysis(ws_id, keep_dataset_and_jd=True)
                    persist_current_state(st.session_state)
                st.session_state["confirm_clear_results"] = False
                st.success("Saved evaluation results cleared.")
                st.rerun()
        with cc2:
            if st.button("Cancel", key="cancel_clear", width="stretch"):
                st.session_state["confirm_clear_results"] = False
                st.rerun()

    if st.session_state.get("confirm_reset_app"):
        st.error("Confirm resetting all datasets, job descriptions, evaluations, and settings in this workspace?")
        rc1, rc2 = st.columns(2)
        with rc1:
            if st.button("Yes, Reset Everything", type="primary", width="stretch"):
                reset_entire_session(st.session_state)
                st.success("Application workspace reset.")
                st.rerun()
        with rc2:
            if st.button("Cancel", key="cancel_reset", width="stretch"):
                st.session_state["confirm_reset_app"] = False
                st.rerun()

    imp_file = st.file_uploader("Import Analysis Session (.json)", type=["json"], key="settings_session_import")
    if imp_file is not None:
        if st.button("📥 Import Session File", key="settings_import_btn"):
            ok, msg = import_session_json(imp_file.getvalue(), st.session_state, workspace_id=ws_id)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    # =========================================================
    # 4. SYSTEM INFORMATION
    # =========================================================
    st.markdown("---")
    st.markdown("### 4. System Information")
    st.markdown(
        f"""
        - **Application:** TalentMatch AI — Intelligent Screening. Explainable Decisions. (`Assignment ID: AI-12`)
        - **Version:** `v1.0.0`
        - **Framework:** Python 3.11 + Streamlit + Pandas + Plotly + Pydantic + SQLite
        - **AI Provider / Model:** Groq (`{st.session_state.get('groq_model', groq_cfg['model'])}`)
        - **Deployment Mode:** {"Local Development (SQLite Enabled)" if pers_enabled else "Cloud Ephemeral Mode (Portable JSON)"}
        """
    )
