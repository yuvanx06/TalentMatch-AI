"""Global application shell: breadcrumb location indicator and consistent footer."""

from __future__ import annotations

import html
import streamlit as st

PAGE_GROUPS = {
    "Overview": "Workspace",
    "Candidate Management": "Workspace",
    "Job Description": "Workspace",
    "AI Analysis": "AI Recruitment",
    "Ranked Shortlist": "AI Recruitment",
    "Candidate Comparison": "AI Recruitment",
    "Reports & Analytics": "Intelligence",
    "Responsible AI": "Intelligence",
    "Settings": "System",
}


def render_shell_breadcrumb(active_page: str) -> None:
    """Render a clean breadcrumb showing current section and page location."""
    group = PAGE_GROUPS.get(active_page, "Workspace")
    ws_id = str(st.session_state.get("workspace_id", "local-default"))
    st.markdown(
        f"""
        <div class="tm-breadcrumb" aria-label="Breadcrumb">
            <span>TalentMatch AI</span>
            <span class="tm-breadcrumb-sep">/</span>
            <span>{html.escape(group)}</span>
            <span class="tm-breadcrumb-sep">/</span>
            <span style="color: var(--tm-text);">{html.escape(active_page)}</span>
            <span style="margin-left: 0.5rem; padding: 0.12rem 0.5rem; border-radius: 999px; border: 1px solid var(--tm-border); background: var(--tm-surface); font-size: 0.72rem;">
                Workspace: {html.escape(ws_id)}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_global_footer() -> None:
    """Render consistent footer across all nine application pages."""
    pers_mode = (
        "SQLite Local Persistence"
        if st.session_state.get("persistence_enabled")
        else "Portable JSON Session Mode"
    )
    model_name = str(st.session_state.get("groq_model", ""))
    st.markdown(
        f"""
        <footer class="tm-footer">
            <div>
                <strong>TalentMatch AI</strong> &bull; Intelligent Screening. Explainable Decisions. &bull; Assignment ID: AI-12
            </div>
            <div>
                Model: <code>{html.escape(model_name)}</code> &bull; Storage: {html.escape(pers_mode)} &bull; Decision Support Only (Human Review Required)
            </div>
        </footer>
        """,
        unsafe_allow_html=True,
    )
