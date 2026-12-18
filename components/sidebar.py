"""Consistent sidebar navigation and system status panel."""

from __future__ import annotations

from pathlib import Path
import streamlit as st

from core.groq_client import get_groq_config
from core.session_state import NAV_PAGES

LOGO_PATH = Path(__file__).resolve().parents[1] / "assets" / "logo.svg"

NAV_ICONS = {
    "Overview": "🏠",
    "Candidate Management": "👥",
    "Job Description": "📝",
    "AI Analysis": "🤖",
    "Ranked Shortlist": "🏆",
    "Candidate Comparison": "⚖️",
    "Reports & Analytics": "📊",
    "Responsible AI": "🛡️",
    "Settings": "⚙️",
}


def render_sidebar() -> str:
    """Render persistent sidebar navigation and bottom status summary."""
    with st.sidebar:
        col_logo, col_title = st.columns([1, 3.2])
        with col_logo:
            if LOGO_PATH.exists():
                st.markdown(LOGO_PATH.read_text(encoding="utf-8"), unsafe_allow_html=True)
        with col_title:
            st.markdown(
                """
                <div style="padding-top: 2px;">
                    <div style="font-size: 1.15rem; font-weight: 800; line-height: 1.2;">TalentMatch AI</div>
                    <div style="font-size: 0.74rem; color: var(--tm-text-muted); margin-top: 2px;">
                        Intelligent insights. Fairer shortlisting.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.divider()

        current = st.session_state.get("current_page", "Overview")
        if current not in NAV_PAGES:
            current = "Overview"

        selected = st.radio(
            "Navigation",
            options=list(NAV_PAGES),
            index=list(NAV_PAGES).index(current),
            format_func=lambda page: f"{NAV_ICONS.get(page, '•')}  {page}",
            label_visibility="collapsed",
        )
        if selected != current:
            st.session_state["current_page"] = selected
            st.rerun()

        st.divider()

        groq_cfg = get_groq_config()
        api_status = (
            f"🟢 Configured ({st.session_state.get('groq_model', groq_cfg['model'])})"
            if groq_cfg["configured"]
            else "🟡 Missing API Key"
        )

        df = st.session_state.get("candidates_df")
        if df is not None and not df.empty:
            source_name = st.session_state.get("dataset_source_name", "Loaded CSV")
            dataset_status = f"🟢 {len(df)} profiles ({source_name})"
        else:
            dataset_status = "⚪ No dataset loaded"

        results_df = st.session_state.get("results_df")
        eval_status = (
            f"🟢 {len(results_df)} evaluated"
            if results_df is not None and not results_df.empty
            else "⚪ Not run"
        )

        ws_id = st.session_state.get("workspace_id", "local-default")
        pers_mode = "SQLite Local" if st.session_state.get("persistence_enabled") else "JSON Export/Import"
        saved_at = st.session_state.get("last_saved_at") or "Not saved yet"

        st.markdown(
            f"""
            <div class="tm-sidebar-status">
                <div><strong>Groq API:</strong> {api_status}</div>
                <div><strong>Dataset:</strong> {dataset_status}</div>
                <div><strong>Analysis:</strong> {eval_status}</div>
                <div><strong>Workspace:</strong> <code>{ws_id}</code> ({pers_mode})</div>
                <div><strong>Last Saved:</strong> {saved_at}</div>
                <div style="margin-top: 0.45rem; padding-top: 0.45rem; border-top: 1px solid var(--tm-border);">
                    <strong>Version:</strong> v1.0.0 &nbsp;|&nbsp; <strong>ID:</strong> AI-12
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state["current_page"]
