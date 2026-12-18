"""CSS and hybrid dark/light theme injection helpers for TalentMatch AI."""

from __future__ import annotations

from pathlib import Path
import streamlit as st

CSS_PATH = Path(__file__).resolve().parents[1] / "assets" / "styles.css"


def apply_theme_styles(theme_mode: str = "dark", reduced_motion: bool = False) -> None:
    """Inject exact hybrid design palette CSS variables and stylesheet."""
    is_light = theme_mode == "light"

    if is_light:
        vars_css = """
        :root {
            --tm-bg: #F8FAFC;
            --tm-sidebar-bg: #F1F5F9;
            --tm-surface: #FFFFFF;
            --tm-elevated: #FFFFFF;
            --tm-secondary: #F1F5F9;
            --tm-border: #E2E8F0;
            --tm-indigo: #4F46E5;
            --tm-violet: #7C3AED;
            --tm-cyan: #0891B2;
            --tm-success: #047857;
            --tm-warning: #B45309;
            --tm-error: #B91C1C;
            --tm-text: #0F172A;
            --tm-text-secondary: #334155;
            --tm-text-muted: #475569;
            --tm-badge-text: #4338CA;
            --tm-tag-must-text: #3730A3;
            --tm-tag-nice-text: #0E7490;
            --tm-tag-matched-text: #047857;
            --tm-tag-missing-text: #B91C1C;
        }
        .stApp {
            background-color: #F8FAFC !important;
            color: #0F172A !important;
        }
        header[data-testid="stHeader"] {
            background-color: rgba(248, 250, 252, 0.92) !important;
            color: #0F172A !important;
        }
        section[data-testid="stSidebar"] {
            background-color: #F1F5F9 !important;
            border-right: 1px solid #E2E8F0;
            color: #0F172A !important;
        }
        section[data-testid="stSidebar"] label p {
            color: #0F172A !important;
        }
        .stApp .stButton > button[kind="secondary"],
        .stApp .stDownloadButton > button {
            background-color: #FFFFFF !important;
            color: #0F172A !important;
            border: 1px solid #CBD5E1 !important;
        }
        .stApp .stButton > button[kind="secondary"]:hover,
        .stApp .stDownloadButton > button:hover {
            background-color: #F1F5F9 !important;
            border-color: #4F46E5 !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {
            background: transparent !important;
            color: #334155 !important;
            border: 1px solid transparent !important;
        }
        .stApp .stMarkdown, .stApp .stCaption, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {
            color: #0F172A !important;
        }
        .stApp [data-testid="stMetricValue"], .stApp [data-testid="stMetricLabel"] {
            color: #0F172A !important;
        }
        """
    else:
        vars_css = """
        :root {
            --tm-bg: #0B1120;
            --tm-sidebar-bg: #0F172A;
            --tm-surface: #111827;
            --tm-elevated: #172033;
            --tm-secondary: #1E293B;
            --tm-border: #263247;
            --tm-indigo: #6366F1;
            --tm-violet: #8B5CF6;
            --tm-cyan: #06B6D4;
            --tm-success: #10B981;
            --tm-warning: #F59E0B;
            --tm-error: #EF4444;
            --tm-text: #F8FAFC;
            --tm-text-secondary: #CBD5E1;
            --tm-text-muted: #A8B8CC;
            --tm-badge-text: #C7D2FE;
            --tm-tag-must-text: #C7D2FE;
            --tm-tag-nice-text: #67E8F9;
            --tm-tag-matched-text: #6EE7B7;
            --tm-tag-missing-text: #FCA5A5;
        }
        .stApp {
            background-color: #0B1120 !important;
            color: #F8FAFC !important;
        }
        section[data-testid="stSidebar"] {
            background-color: #0F172A !important;
            border-right: 1px solid #263247;
        }
        """

    motion_css = (
        ".stApp * { animation: none !important; transition: none !important; }"
        if reduced_motion
        else ""
    )
    base_css = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""
    st.markdown(f"<style>{vars_css}\n{base_css}\n{motion_css}</style>", unsafe_allow_html=True)
