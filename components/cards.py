"""Reusable enterprise SaaS UI cards, outline SVG icons, workflow stepper, and empty states."""

from __future__ import annotations

import html
from typing import Iterable
import streamlit as st

from core.responsible_ai import HUMAN_OVERSIGHT_STATEMENT

# Crisp 16x16 stroke-only outline SVG icon library for KPI cards
_OUTLINE_SVGS: dict[str, str] = {
    "users": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
    "check": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    "bolt": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "star": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
    "gauge": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/></svg>',
    "pie": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>',
    "clock": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
    "layers": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
    "shield": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
}

_SYMBOL_TO_SVG = {
    "⊞": "users",
    "✓": "check",
    "⚡": "bolt",
    "★": "star",
    "◎": "gauge",
    "◔": "pie",
    "◷": "clock",
    "◈": "layers",
    "⛨": "shield",
}


def _status_pill_html(text: str, tone: str = "info") -> str:
    palette = {
        "success": ("✓", "rgba(16, 185, 129, 0.15)", "var(--tm-tag-matched-text)", "rgba(16, 185, 129, 0.45)"),
        "warning": ("!", "rgba(245, 158, 11, 0.15)", "var(--tm-warning)", "rgba(245, 158, 11, 0.45)"),
        "error": ("✕", "rgba(239, 68, 68, 0.15)", "var(--tm-tag-missing-text)", "rgba(239, 68, 68, 0.45)"),
        "info": ("•", "var(--tm-badge-bg)", "var(--tm-badge-text)", "var(--tm-badge-border)"),
    }
    sym, bg, fg, bdr = palette.get(tone, palette["info"])
    return (
        f'<span class="tm-status-pill" style="background: {bg}; color: {fg}; border: 1px solid {bdr};">'
        f'<span>{sym}</span><span>{html.escape(text)}</span></span>'
    )


def render_page_header(
    title: str,
    subtitle: str,
    badge: str = "AI-Powered Talent Intelligence",
    status_text: str = "",
    status_tone: str = "info",
) -> None:
    """Render a unified, compact enterprise page header with optional aligned status indicator."""
    aside_html = f'<div class="tm-hero-aside">{_status_pill_html(status_text, status_tone)}</div>' if status_text else ""
    header_html = (
        '<div class="tm-hero tm-animate-in">'
        '<div class="tm-hero-row">'
        '<div class="tm-hero-main">'
        '<div class="tm-badge">'
        '<span class="tm-pulse-dot" style="background: var(--tm-cyan);"></span>'
        f'{html.escape(badge)}'
        '</div>'
        f'<h1 class="tm-hero-title">{html.escape(title)}</h1>'
        f'<p class="tm-hero-subtitle">{html.escape(subtitle)}</p>'
        '</div>'
        f'{aside_html}'
        '</div>'
        '</div>'
    )
    st.markdown(header_html, unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str | int | float,
    subtext: str = "",
    accent_color: str = "#6366F1",
    tooltip: str = "",
    icon: str = "layers",
    mono_value: bool = False,
) -> None:
    """Render an equal-height KPI card with a consistent outline SVG icon and tabular figures."""
    safe_tip = html.escape(str(tooltip))
    title_attr = f' title="{safe_tip}"' if safe_tip else ""
    icon_key = _SYMBOL_TO_SVG.get(icon, icon)
    svg_html = _OUTLINE_SVGS.get(icon_key, _OUTLINE_SVGS["layers"])
    val_cls = "tm-kpi-value tm-kpi-value-mono" if mono_value else "tm-kpi-value"
    st.markdown(
        f"""
        <div class="tm-kpi-card tm-animate-in"{title_attr} style="border-top: 3px solid {accent_color};">
            <div class="tm-kpi-head">
                <span class="tm-kpi-label">{html.escape(str(label))}</span>
                <span class="tm-kpi-icon" style="color: {accent_color};">{svg_html}</span>
            </div>
            <div class="{val_cls}">{html.escape(str(value))}</div>
            <div class="tm-kpi-sub">{html.escape(str(subtext))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_skill_tags(
    skills: Iterable[str],
    variant: str = "neutral",
    empty_text: str = "None documented",
) -> None:
    """Render a list of skills as accessible rounded pills (sanitized)."""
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


def render_status_pill(text: str, tone: str = "info") -> None:
    """Render a non-color-only status pill with icon + text."""
    st.markdown(_status_pill_html(text, tone), unsafe_allow_html=True)


def render_workflow_tracker(stages: list[tuple[str, str, str]]) -> None:
    """Render the 6-stage recruitment workflow tracker without indented Markdown code-block parsing."""
    nodes_html = []
    for title, meta, state_key in stages:
        cls = "tm-step-node"
        prefix = "○ "
        if state_key == "done":
            cls += " tm-step-done"
            prefix = "✓ "
        elif state_key == "active":
            cls += " tm-step-active"
            prefix = "◉ "
        nodes_html.append(
            f'<div class="{cls}"><div class="tm-step-title">{prefix}{html.escape(title)}</div>'
            f'<div class="tm-step-meta">{html.escape(meta)}</div></div>'
        )
    st.markdown(f'<div class="tm-workflow-grid">{"".join(nodes_html)}</div>', unsafe_allow_html=True)


def render_empty_state(
    title: str,
    message: str,
    icon: str = "◈",
    next_step: str = "",
) -> None:
    """Render an informative empty-state card explaining what happened and what to do next."""
    next_html = (
        f'<p style="margin-top:0.45rem; font-size:0.84rem; font-weight:600; color:var(--tm-badge-text);">Next Step: {html.escape(next_step)}</p>'
        if next_step
        else ""
    )
    st.markdown(
        f"""
        <div class="tm-empty-state tm-animate-in">
            <div class="tm-empty-icon">{html.escape(icon)}</div>
            <div class="tm-empty-title">{html.escape(title)}</div>
            <p class="tm-empty-text">{html.escape(message)}</p>
            {next_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_human_oversight_banner() -> None:
    """Render the mandatory human-in-the-loop oversight reminder."""
    st.markdown(
        f"""
        <div class="tm-oversight-banner" role="note" aria-label="Human oversight notice">
            <strong>Human Oversight Required:</strong> {html.escape(HUMAN_OVERSIGHT_STATEMENT)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_score_breakdown_bars(row: dict) -> None:
    """Render accessible progress bars for each scoring rubric component."""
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
