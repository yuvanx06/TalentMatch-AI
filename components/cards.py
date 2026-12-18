"""Reusable enterprise UI cards, tags, banners, and empty-state components."""

from __future__ import annotations

import html
from typing import Iterable
import streamlit as st

from core.responsible_ai import HUMAN_OVERSIGHT_STATEMENT


def render_page_header(title: str, subtitle: str, badge: str = "TalentMatch AI • AI-12") -> None:
    """Render a consistent enterprise hero header at the top of a page."""
    safe_title = html.escape(title)
    safe_subtitle = html.escape(subtitle)
    safe_badge = html.escape(badge)
    st.markdown(
        f"""
        <div class="tm-hero">
            <div class="tm-badge">{safe_badge}</div>
            <div class="tm-hero-title">{safe_title}</div>
            <p class="tm-hero-subtitle">{safe_subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str | int | float,
    subtext: str = "",
    accent_color: str = "#6366F1",
    tooltip: str = "",
) -> None:
    """Render a styled KPI metric card."""
    safe_label = html.escape(str(label))
    safe_val = html.escape(str(value))
    safe_sub = html.escape(str(subtext))
    safe_tip = html.escape(str(tooltip))
    title_attr = f' title="{safe_tip}"' if safe_tip else ""
    st.markdown(
        f"""
        <div class="tm-kpi-card"{title_attr} style="border-top: 3px solid {accent_color};">
            <div class="tm-kpi-label">{safe_label}</div>
            <div class="tm-kpi-value">{safe_val}</div>
            <div class="tm-kpi-sub">{safe_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_skill_tags(skills: Iterable[str], variant: str = "neutral", empty_text: str = "None") -> None:
    """Render a list of skills as colored rounded pills."""
    items = [str(s).strip() for s in skills if str(s).strip()]
    if not items:
        st.caption(empty_text)
        return
    cls_map = {
        "must": "tm-tag-must",
        "nice": "tm-tag-nice",
        "matched": "tm-tag-matched",
        "missing": "tm-tag-missing",
        "neutral": "tm-tag-neutral",
    }
    cls = cls_map.get(variant, "tm-tag-neutral")
    tags_html = "".join(f'<span class="tm-tag {cls}">{html.escape(item)}</span>' for item in items)
    st.markdown(f'<div class="tm-tag-wrap">{tags_html}</div>', unsafe_allow_html=True)


def render_empty_state(title: str, message: str, icon: str = "📋") -> None:
    """Render a clean empty-state card guiding the user's next step."""
    st.markdown(
        f"""
        <div class="tm-empty-state">
            <div class="tm-empty-icon">{icon}</div>
            <div class="tm-empty-title">{html.escape(title)}</div>
            <p class="tm-empty-text">{html.escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_human_oversight_banner() -> None:
    """Render the mandatory human-in-the-loop oversight reminder."""
    st.markdown(
        f"""
        <div class="tm-oversight-banner">
            <strong>Human Oversight Required:</strong> {html.escape(HUMAN_OVERSIGHT_STATEMENT)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_score_breakdown_bars(row: dict) -> None:
    """Render progress bars for each scoring rubric component."""
    components = [
        ("Must-Have Skills", int(row["must_have_score"]), 50),
        (
            "Nice-to-Have Skills" if row.get("nice_to_have_applicable", True) else "Nice-to-Have Skills (N/A)",
            int(row["nice_to_have_score"]),
            15 if row.get("nice_to_have_applicable", True) else 0,
        ),
        ("Relevant Experience", int(row["experience_score"]), 20),
        ("Relevant Projects", int(row["projects_score"]), 10),
        ("Certifications", int(row["certifications_score"]), 5),
    ]
    for label, score, max_pts in components:
        ratio = (score / max_pts) if max_pts > 0 else 0.0
        ratio = max(0.0, min(1.0, ratio))
        col_l, col_r = st.columns([3, 1])
        with col_l:
            st.caption(f"**{label}**")
        with col_r:
            st.caption(f"**{score} / {max_pts}**")
        st.progress(ratio)
