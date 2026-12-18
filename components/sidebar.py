"""Compact, left-aligned SaaS sidebar navigation with outline Material icons."""

from __future__ import annotations

import html
from pathlib import Path
import streamlit as st

from components.robot_companion import render_robot_companion
from core.groq_client import get_groq_config
from core.session_state import NAV_PAGES

LOGO_PATH = Path(__file__).resolve().parents[1] / "assets" / "logo.svg"

NAV_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "WORKSPACE",
        (
            ("Overview", ":material/space_dashboard:"),
            ("Candidate Management", ":material/group:"),
            ("Job Description", ":material/description:"),
        ),
    ),
    (
        "AI RECRUITMENT",
        (
            ("AI Analysis", ":material/bolt:"),
            ("Ranked Shortlist", ":material/leaderboard:"),
            ("Candidate Comparison", ":material/compare_arrows:"),
        ),
    ),
    (
        "INTELLIGENCE",
        (
            ("Reports & Analytics", ":material/bar_chart:"),
            ("Responsible AI", ":material/shield:"),
        ),
    ),
    (
        "SYSTEM",
        (
            ("Settings", ":material/settings:"),
        ),
    ),
)


def render_sidebar() -> str:
    """Render grouped SaaS sidebar navigation, theme toggle, and compact status panel."""
    with st.sidebar:
        render_robot_companion()
        logo_svg = " ".join(LOGO_PATH.read_text(encoding="utf-8").splitlines()) if LOGO_PATH.exists() else ""
        st.markdown(
            f'<div class="tm-sidebar-brand"><div class="tm-sidebar-logo">{logo_svg}</div><div class="tm-sidebar-brand-text"><div class="tm-sidebar-title">TalentMatch AI</div><div class="tm-sidebar-sub">Talent Intelligence</div></div></div>',
            unsafe_allow_html=True,
        )

        current = st.session_state.get("current_page", "Overview")
        if current not in NAV_PAGES:
            current = "Overview"

        for group_label, items in NAV_GROUPS:
            st.markdown(f'<div class="tm-nav-group">{html.escape(group_label)}</div>', unsafe_allow_html=True)
            for page_name, mat_icon in items:
                is_active = page_name == current
                if st.button(
                    page_name,
                    key=f"nav_btn_{page_name}",
                    icon=mat_icon,
                    icon_position="left",
                    type="primary" if is_active else "secondary",
                    width="stretch",
                ):
                    if not is_active:
                        st.session_state["current_page"] = page_name
                        st.rerun()

        st.markdown("<hr style='margin: 0.45rem 0; border-color: var(--tm-border);'/>", unsafe_allow_html=True)

        # Theme quick toggle (does NOT trigger Groq calls or clear data)
        curr_theme = st.session_state.get("theme_mode", "dark")
        is_light = curr_theme == "light"
        if st.toggle("Light Mode", value=is_light, key="sidebar_theme_toggle"):
            if curr_theme != "light":
                st.session_state["theme_mode"] = "light"
                st.rerun()
        else:
            if curr_theme != "dark":
                st.session_state["theme_mode"] = "dark"
                st.rerun()

        groq_cfg = get_groq_config()
        active_model = st.session_state.get("groq_model", groq_cfg["model"])
        api_status = (
            f"Connected ({html.escape(str(active_model))})"
            if groq_cfg["configured"]
            else "Missing API Key"
        )

        df = st.session_state.get("candidates_df")
        dataset_status = f"{len(df)} profiles" if df is not None and not df.empty else "No dataset"

        results_df = st.session_state.get("results_df")
        eval_status = f"{len(results_df)} evaluated" if results_df is not None and not results_df.empty else "Pending"

        ws_id = st.session_state.get("workspace_id", "local-default")
        pers_mode = "SQLite" if st.session_state.get("persistence_enabled") else "JSON"

        st.markdown(
            f"""
            <div class="tm-sidebar-status">
                <div><strong>Groq:</strong> {api_status}</div>
                <div><strong>Pool:</strong> {dataset_status} &bull; {eval_status}</div>
                <div><strong>Workspace:</strong> <code>{html.escape(str(ws_id))}</code> ({pers_mode})</div>
                <div style="margin-top: 0.3rem; padding-top: 0.3rem; border-top: 1px solid var(--tm-border);">
                    <strong>v1.0.0</strong> &nbsp;|&nbsp; <strong>ID:</strong> AI-12
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state["current_page"]
