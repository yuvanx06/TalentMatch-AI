"""Premium grouped SaaS sidebar navigation and live system status panel."""

from __future__ import annotations

import html
from pathlib import Path
import streamlit as st

from core.groq_client import get_groq_config
from core.session_state import NAV_PAGES

LOGO_PATH = Path(__file__).resolve().parents[1] / "assets" / "logo.svg"

NAV_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "WORKSPACE",
        (
            ("Overview", "◈"),
            ("Candidate Management", "⊞"),
            ("Job Description", "☰"),
        ),
    ),
    (
        "AI RECRUITMENT",
        (
            ("AI Analysis", "⚡"),
            ("Ranked Shortlist", "★"),
            ("Candidate Comparison", "⇄"),
        ),
    ),
    (
        "INTELLIGENCE",
        (
            ("Reports & Analytics", "◔"),
            ("Responsible AI", "⛨"),
        ),
    ),
    (
        "SYSTEM",
        (
            ("Settings", "⚙"),
        ),
    ),
)


def render_sidebar() -> str:
    """Render grouped SaaS sidebar navigation, theme toggle, and status panel."""
    with st.sidebar:
        col_logo, col_title = st.columns([1, 3.2])
        with col_logo:
            if LOGO_PATH.exists():
                st.markdown(LOGO_PATH.read_text(encoding="utf-8"), unsafe_allow_html=True)
        with col_title:
            st.markdown(
                """
                <div style="padding-top: 2px;">
                    <div style="font-size: 1.12rem; font-weight: 800; letter-spacing: -0.02em; line-height: 1.18; color: var(--tm-text);">
                        TalentMatch AI
                    </div>
                    <div style="font-size: 0.72rem; color: var(--tm-text-muted); margin-top: 2px;">
                        AI-Powered Talent Intelligence
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        current = st.session_state.get("current_page", "Overview")
        if current not in NAV_PAGES:
            current = "Overview"

        for group_label, items in NAV_GROUPS:
            st.markdown(f'<div class="tm-nav-group">{html.escape(group_label)}</div>', unsafe_allow_html=True)
            for page_name, icon in items:
                is_active = page_name == current
                if st.button(
                    f"{icon}  {page_name}",
                    key=f"nav_btn_{page_name}",
                    type="primary" if is_active else "secondary",
                    width="stretch",
                ):
                    if not is_active:
                        st.session_state["current_page"] = page_name
                        st.rerun()

        st.divider()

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
            f"✓ Connected ({html.escape(str(active_model))})"
            if groq_cfg["configured"]
            else "! Missing API Key"
        )

        df = st.session_state.get("candidates_df")
        if df is not None and not df.empty:
            dataset_status = f"✓ {len(df)} profiles"
        else:
            dataset_status = "○ No dataset"

        results_df = st.session_state.get("results_df")
        eval_status = (
            f"✓ {len(results_df)} evaluated"
            if results_df is not None and not results_df.empty
            else "○ Pending"
        )

        ws_id = st.session_state.get("workspace_id", "local-default")
        pers_mode = "SQLite Local" if st.session_state.get("persistence_enabled") else "Cloud JSON"
        saved_at = st.session_state.get("last_saved_at") or "Not saved"

        st.markdown(
            f"""
            <div class="tm-sidebar-status">
                <div><strong>Groq API:</strong> {api_status}</div>
                <div><strong>Dataset:</strong> {dataset_status}</div>
                <div><strong>Analysis:</strong> {eval_status}</div>
                <div><strong>Workspace:</strong> <code>{html.escape(str(ws_id))}</code> ({pers_mode})</div>
                <div><strong>Last Saved:</strong> {html.escape(str(saved_at))}</div>
                <div style="margin-top: 0.45rem; padding-top: 0.45rem; border-top: 1px solid var(--tm-border);">
                    <strong>v1.0.0</strong> &nbsp;|&nbsp; <strong>ID:</strong> AI-12
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state["current_page"]
