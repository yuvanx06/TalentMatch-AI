"""Reusable enterprise SaaS UI cards, workflow stepper, tags, and empty-state components."""

from __future__ import annotations

import html
from typing import Iterable
import streamlit as st

from core.responsible_ai import HUMAN_OVERSIGHT_STATEMENT


def render_page_header(
    title: str,
    subtitle: str,
    badge: str = "AI-Powered Talent Intelligence",
) -> None:
    """Render a consistent enterprise + futuristic AI hero header."""
    st.markdown(
        f"""
        <div class="tm-hero tm-animate-in">
            <div class="tm-badge">
                <span class="tm-pulse-dot" style="background: var(--tm-cyan);"></span>
                {html.escape(badge)}
            </div>
            <h1 class="tm-hero-title">{html.escape(title)}</h1>
            <p class="tm-hero-subtitle">{html.escape(subtitle)}</p>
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
    icon: str = "◈",
) -> None:
    """Render a tabular-numeric KPI card with optional icon and tooltip."""
    safe_tip = html.escape(str(tooltip))
    title_attr = f' title="{safe_tip}"' if safe_tip else ""
    st.markdown(
        f"""
        <div class="tm-kpi-card tm-animate-in"{title_attr} style="border-top: 3px solid {accent_color};">
            <div class="tm-kpi-head">
                <span class="tm-kpi-label">{html.escape(str(label))}</span>
                <span class="tm-kpi-icon" style="color: {accent_color};">{html.escape(icon)}</span>
            </div>
            <div class="tm-kpi-value">{html.escape(str(value))}</div>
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
    palette = {
        "success": ("✓", "rgba(16, 185, 129, 0.15)", "var(--tm-tag-matched-text)", "rgba(16, 185, 129, 0.45)"),
        "warning": ("!", "rgba(245, 158, 11, 0.15)", "var(--tm-warning)", "rgba(245, 158, 11, 0.45)"),
        "error": ("✕", "rgba(239, 68, 68, 0.15)", "var(--tm-tag-missing-text)", "rgba(239, 68, 68, 0.45)"),
        "info": ("•", "rgba(99, 102, 241, 0.16)", "var(--tm-badge-text)", "rgba(99, 102, 241, 0.45)"),
    }
    sym, bg, fg, bdr = palette.get(tone, palette["info"])
    st.markdown(
        f"""
        <span class="tm-status-pill" style="background: {bg}; color: {fg}; border: 1px solid {bdr};">
            <span>{sym}</span>
            <span>{html.escape(text)}</span>
        </span>
        """,
        unsafe_allow_html=True,
    )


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
        f'<p style="margin-top:0.55rem; font-size:0.84rem; font-weight:600; color:var(--tm-badge-text);">Next Step: {html.escape(next_step)}</p>'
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
