"""TalentMatch AI — Intelligent Resume Shortlisting Assistant (Assignment ID: AI-12)."""

from __future__ import annotations

import streamlit as st

from components.layout import render_global_footer, render_shell_breadcrumb
from components.sidebar import render_sidebar
from components.styles import apply_theme_styles
from core.persistence import restore_workspace_into_state, sanitize_workspace_id
from core.session_state import init_session_state
from views.ai_analysis import render_ai_analysis_page
from views.candidate_upload import render_candidate_upload_page
from views.comparison import render_comparison_page
from views.dashboard import render_dashboard_page
from views.job_description import render_job_description_page
from views.reports import render_reports_page
from views.responsible_ai import render_responsible_ai_page
from views.settings import render_settings_page
from views.shortlist import render_shortlist_page


st.set_page_config(
    page_title="TalentMatch AI — Intelligent Screening. Explainable Decisions.",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main() -> None:
    """Application entrypoint routing across persistent multi-page views."""
    init_session_state(st.session_state)

    if not st.session_state.get("_persistence_restored"):
        raw_ws = st.query_params.get("ws", "local-default")
        ws_id = sanitize_workspace_id(raw_ws)
        restore_workspace_into_state(st.session_state, ws_id)

    apply_theme_styles(
        theme_mode=st.session_state.get("theme_mode", "dark"),
        reduced_motion=bool(st.session_state.get("reduced_motion", False)),
    )
    active_page = render_sidebar()
    render_shell_breadcrumb(active_page)

    if st.session_state.get("_restored_notice"):
        st.info(f"💾 {st.session_state.pop('_restored_notice')}")
    if st.session_state.get("_restored_warning"):
        st.warning(f"⚠️ {st.session_state.pop('_restored_warning')}")

    page_router = {
        "Overview": render_dashboard_page,
        "Candidate Management": render_candidate_upload_page,
        "Job Description": render_job_description_page,
        "AI Analysis": render_ai_analysis_page,
        "Ranked Shortlist": render_shortlist_page,
        "Candidate Comparison": render_comparison_page,
        "Reports & Analytics": render_reports_page,
        "Responsible AI": render_responsible_ai_page,
        "Settings": render_settings_page,
    }

    renderer = page_router.get(active_page, render_dashboard_page)
    renderer()
    render_global_footer()


if __name__ == "__main__":
    main()
