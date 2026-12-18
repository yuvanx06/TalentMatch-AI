"""CSS and theme injection helpers for TalentMatch AI."""

from __future__ import annotations

from pathlib import Path
import streamlit as st

CSS_PATH = Path(__file__).resolve().parents[1] / "assets" / "styles.css"


def apply_theme_styles(theme_mode: str = "dark") -> None:
    """Inject custom CSS variables and stylesheet for dark or light mode."""
    is_light = theme_mode == "light"

    if is_light:
        vars_css = """
        :root {
            --tm-bg: #F8FAFC;
            --tm-sidebar-bg: #F1F5F9;
            --tm-card-bg: #FFFFFF;
            --tm-text: #0F172A;
            --tm-text-muted: #475569;
            --tm-border: #CBD5E1;
        }
        .stApp {
            background-color: #F8FAFC !important;
            color: #0F172A !important;
        }
        section[data-testid="stSidebar"] {
            background-color: #F1F5F9 !important;
            border-right: 1px solid #CBD5E1;
        }
        .tm-tag-must { color: #4338CA !important; }
        .tm-tag-nice { color: #6D28D9 !important; }
        .tm-tag-matched { color: #047857 !important; }
        .tm-tag-missing { color: #B91C1C !important; }
        .tm-badge { color: #4338CA !important; }
        .tm-sidebar-status { background: #FFFFFF !important; }
        """
    else:
        vars_css = """
        :root {
            --tm-bg: #0B1120;
            --tm-sidebar-bg: #111827;
            --tm-card-bg: #1E293B;
            --tm-text: #F8FAFC;
            --tm-text-muted: #94A3B8;
            --tm-border: #334155;
        }
        .stApp {
            background-color: #0B1120 !important;
            color: #F8FAFC !important;
        }
        section[data-testid="stSidebar"] {
            background-color: #111827 !important;
            border-right: 1px solid #334155;
        }
        """

    base_css = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""
    st.markdown(f"<style>{vars_css}\n{base_css}</style>", unsafe_allow_html=True)
