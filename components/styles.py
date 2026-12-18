"""CSS and semantic hybrid dark/light theme injection helpers for TalentMatch AI."""

from __future__ import annotations

from pathlib import Path
import streamlit as st

CSS_PATH = Path(__file__).resolve().parents[1] / "assets" / "styles.css"


def apply_theme_styles(theme_mode: str = "dark", reduced_motion: bool = False) -> None:
    """Inject complete semantic dark/light theme CSS variables and unified stylesheet."""
    is_light = theme_mode == "light"

    if is_light:
        vars_css = """
        :root, .stApp {
            color-scheme: light;

            /* Preserved Light Palette Surfaces & Borders */
            --tm-bg: #F8FAFC;
            --tm-sidebar-bg: #F1F5F9;
            --tm-surface: #FFFFFF;
            --tm-elevated: #FFFFFF;
            --tm-secondary: #F1F5F9;
            --tm-border: #CBD5E1;
            --tm-border-subtle: #E2E8F0;

            /* Preserved Light Accents & Statuses */
            --tm-indigo: #4F46E5;
            --tm-violet: #7C3AED;
            --tm-cyan: #0891B2;
            --tm-success: #047857;
            --tm-warning: #B45309;
            --tm-error: #B91C1C;

            /* Semantic Foreground Hierarchy (WCAG AA on #FFFFFF / #F8FAFC) */
            --tm-text: #0F172A;
            --tm-text-heading: #0F172A;
            --tm-text-body: #1E293B;
            --tm-text-secondary: #334155;
            --tm-text-muted: #475569;
            --tm-text-input: #0F172A;
            --tm-text-placeholder: #64748B;
            --tm-text-disabled: #64748B;
            --tm-link: #4338CA;
            --tm-icon: #334155;

            /* Interactive Surfaces & Focus */
            --tm-bg-input: #FFFFFF;
            --tm-bg-hover: rgba(79, 70, 229, 0.08);
            --tm-bg-selected: rgba(79, 70, 229, 0.14);
            --tm-focus-ring: #4F46E5;

            /* Badges, Tags & Data Surfaces */
            --tm-badge-bg: rgba(79, 70, 229, 0.1);
            --tm-badge-border: rgba(79, 70, 229, 0.28);
            --tm-badge-text: #3730A3;
            --tm-tag-must-text: #3730A3;
            --tm-tag-nice-text: #0E7490;
            --tm-tag-matched-text: #065F46;
            --tm-tag-missing-text: #991B1B;
            --tm-table-header-bg: #F1F5F9;
            --tm-table-cell-bg: #FFFFFF;
            --tm-code-bg: #E2E8F0;
            --tm-code-text: #0F172A;
            --tm-tooltip-bg: #0F172A;
            --tm-tooltip-text: #F8FAFC;
            --tm-shadow-card: 0 2px 10px rgba(15, 23, 42, 0.06);
            --tm-shadow-hover: 0 8px 20px rgba(79, 70, 229, 0.12);
            --tm-hero-bg: linear-gradient(135deg, rgba(79, 70, 229, 0.08) 0%, rgba(124, 58, 237, 0.05) 54%, rgba(8, 145, 178, 0.06) 100%);
            --tm-oversight-bg: rgba(180, 83, 9, 0.08);
            --tm-alert-default-bg: #F1F5F9;
            --tm-alert-info-bg: rgba(79, 70, 229, 0.08);
            --tm-alert-info-border: rgba(79, 70, 229, 0.3);
            --tm-alert-warn-bg: rgba(180, 83, 9, 0.09);
            --tm-alert-warn-border: rgba(180, 83, 9, 0.32);
            --tm-alert-success-bg: rgba(4, 120, 87, 0.09);
            --tm-alert-success-border: rgba(4, 120, 87, 0.3);
            --tm-alert-error-bg: rgba(185, 28, 28, 0.09);
            --tm-alert-error-border: rgba(185, 28, 28, 0.3);

            /* Override Streamlit / Glide Data Grid internal theme variables */
            --background-color: #F8FAFC;
            --secondary-background-color: #FFFFFF;
            --text-color: #0F172A;
            --primary-color: #4F46E5;
            --gdg-bg-cell: #FFFFFF;
            --gdg-bg-cell-medium: #F8FAFC;
            --gdg-bg-header: #F1F5F9;
            --gdg-bg-header-has-focus: #E2E8F0;
            --gdg-bg-header-hovered: #E2E8F0;
            --gdg-text-dark: #0F172A;
            --gdg-text-medium: #334155;
            --gdg-text-light: #475569;
            --gdg-text-header: #0F172A;
            --gdg-text-group-header: #334155;
            --gdg-border-color: #E2E8F0;
            --gdg-horizontal-border-color: #E2E8F0;
            --gdg-bg-search-result: rgba(79, 70, 229, 0.14);
        }
        header[data-testid="stHeader"] {
            background-color: rgba(248, 250, 252, 0.9) !important;
            color: #0F172A !important;
        }
        header[data-testid="stHeader"] button,
        header[data-testid="stHeader"] svg {
            color: #334155 !important;
            fill: currentColor;
        }
        """
    else:
        vars_css = """
        :root, .stApp {
            color-scheme: dark;

            /* Preserved Dark Palette Surfaces & Borders */
            --tm-bg: #0B1120;
            --tm-sidebar-bg: #0F172A;
            --tm-surface: #111827;
            --tm-elevated: #172033;
            --tm-secondary: #1E293B;
            --tm-border: #263247;
            --tm-border-subtle: #1E293B;

            /* Preserved Dark Accents & Statuses */
            --tm-indigo: #6366F1;
            --tm-violet: #8B5CF6;
            --tm-cyan: #06B6D4;
            --tm-success: #10B981;
            --tm-warning: #F59E0B;
            --tm-error: #EF4444;

            /* Semantic Foreground Hierarchy (WCAG AA on #0B1120 / #111827 / #172033) */
            --tm-text: #F8FAFC;
            --tm-text-heading: #F8FAFC;
            --tm-text-body: #E2E8F0;
            --tm-text-secondary: #CBD5E1;
            --tm-text-muted: #94A3B8;
            --tm-text-input: #F8FAFC;
            --tm-text-placeholder: #94A3B8;
            --tm-text-disabled: #64748B;
            --tm-link: #A5B4FC;
            --tm-icon: #CBD5E1;

            /* Interactive Surfaces & Focus */
            --tm-bg-input: #111827;
            --tm-bg-hover: rgba(99, 102, 241, 0.14);
            --tm-bg-selected: rgba(99, 102, 241, 0.22);
            --tm-focus-ring: #6366F1;

            /* Badges, Tags & Data Surfaces */
            --tm-badge-bg: rgba(99, 102, 241, 0.16);
            --tm-badge-border: rgba(99, 102, 241, 0.36);
            --tm-badge-text: #C7D2FE;
            --tm-tag-must-text: #C7D2FE;
            --tm-tag-nice-text: #67E8F9;
            --tm-tag-matched-text: #6EE7B7;
            --tm-tag-missing-text: #FCA5A5;
            --tm-table-header-bg: #172033;
            --tm-table-cell-bg: #111827;
            --tm-code-bg: #1E293B;
            --tm-code-text: #E2E8F0;
            --tm-tooltip-bg: #1E293B;
            --tm-tooltip-text: #F8FAFC;
            --tm-shadow-card: 0 4px 16px rgba(2, 6, 23, 0.28);
            --tm-shadow-hover: 0 10px 24px rgba(99, 102, 241, 0.18);
            --tm-hero-bg: linear-gradient(135deg, rgba(99, 102, 241, 0.14) 0%, rgba(139, 92, 246, 0.09) 52%, rgba(6, 182, 212, 0.08) 100%);
            --tm-oversight-bg: rgba(245, 158, 11, 0.1);
            --tm-alert-default-bg: #172033;
            --tm-alert-info-bg: rgba(99, 102, 241, 0.14);
            --tm-alert-info-border: rgba(99, 102, 241, 0.35);
            --tm-alert-warn-bg: rgba(245, 158, 11, 0.13);
            --tm-alert-warn-border: rgba(245, 158, 11, 0.36);
            --tm-alert-success-bg: rgba(16, 185, 129, 0.13);
            --tm-alert-success-border: rgba(16, 185, 129, 0.35);
            --tm-alert-error-bg: rgba(239, 68, 68, 0.14);
            --tm-alert-error-border: rgba(239, 68, 68, 0.36);

            /* Streamlit / Glide Data Grid theme consistency */
            --background-color: #0B1120;
            --secondary-background-color: #111827;
            --text-color: #F8FAFC;
            --primary-color: #6366F1;
        }
        header[data-testid="stHeader"] {
            background-color: rgba(11, 17, 32, 0.88) !important;
            color: #F8FAFC !important;
        }
        """

    motion_css = (
        ".stApp *, [data-baseweb='popover'] * { animation: none !important; transition: none !important; }"
        if reduced_motion
        else ""
    )
    base_css = CSS_PATH.read_text(encoding="utf-8") if CSS_PATH.exists() else ""
    st.markdown(f"<style>{vars_css}\n{base_css}\n{motion_css}</style>", unsafe_allow_html=True)
