"""TalentMatch AI — Intelligent Resume Shortlisting Assistant (Assignment ID: AI-12)."""

from __future__ import annotations

import streamlit as st

from components.sidebar import render_sidebar
from components.styles import apply_theme_styles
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
    page_title="TalentMatch AI — Intelligent Resume Shortlisting Assistant",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main() -> None:
    """Application entrypoint routing across persistent multi-page views."""
    init_session_state(st.session_state)
    apply_theme_styles(st.session_state.get("theme_mode", "dark"))
    active_page = render_sidebar()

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


if __name__ == "__main__":
    main()
