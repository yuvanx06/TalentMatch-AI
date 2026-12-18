"""Dashboard — Overview page for TalentMatch AI."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_human_oversight_banner,
    render_kpi_card,
    render_page_header,
)
from components.charts import (
    chart_degree_donut,
    chart_evaluation_funnel,
    chart_experience_distribution,
    chart_matched_vs_missing,
    chart_score_histogram,
    chart_skills_frequency,
    chart_top_candidates_bar,
)
from core.analytics import (
    compute_dashboard_kpis,
    compute_degree_distribution,
    compute_experience_distribution,
    compute_funnel_dataframe,
    compute_matched_missing_counts,
    compute_skill_frequencies,
)
from core.data_processor import apply_hard_filters
from core.data_validator import validate_candidates_csv
from core.session_state import get_demo_dataset_path, invalidate_if_stale, set_active_dataset


def _load_demo_dataset() -> None:
    demo_path = get_demo_dataset_path()
    if not demo_path.exists():
        st.error(f"Demo dataset not found at {demo_path}")
        return
    raw_bytes = demo_path.read_bytes()
    val = validate_candidates_csv(raw_bytes)
    if val.is_valid and val.dataframe is not None:
        set_active_dataset(st.session_state, val.dataframe, "Demo Dataset (60 profiles)", val)
        st.success(f"Loaded demo dataset ({len(val.dataframe)} anonymized candidates).")
    else:
        st.error("Failed to load demo dataset: " + "; ".join(val.errors))


def render_dashboard_page() -> None:
    """Render the Overview landing dashboard."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="TalentMatch AI",
        subtitle=(
            "Intelligent Resume Shortlisting Assistant — Upload anonymized candidate profiles, "
            "extract structured job requirements with Groq, apply deterministic hard filters, "
            "and generate transparent, evidence-based candidate rankings for human review."
        ),
        badge="Intelligent insights. Fairer shortlisting. • Assignment AI-12",
    )

    # Quick-action buttons
    st.markdown("#### Quick Actions")
    qa1, qa2, qa3, qa4 = st.columns(4)
    with qa1:
        if st.button("📤 Upload Candidates", width="stretch"):
            st.session_state["current_page"] = "Candidate Management"
            st.rerun()
    with qa2:
        if st.button("🧪 Load Demo Dataset", width="stretch"):
            _load_demo_dataset()
            st.rerun()
    with qa3:
        if st.button("📝 Create Job Description", width="stretch"):
            st.session_state["current_page"] = "Job Description"
            st.rerun()
    with qa4:
        if st.button("🤖 Start AI Analysis", type="primary", width="stretch"):
            st.session_state["current_page"] = "AI Analysis"
            st.rerun()

    st.markdown("")

    candidates_df: pd.DataFrame | None = st.session_state.get("candidates_df")
    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    threshold = float(st.session_state.get("score_threshold", 60.0))

    # Compute eligible candidates dynamically via Pandas if dataset is present
    eligible_df: pd.DataFrame | None = None
    if candidates_df is not None and not candidates_df.empty:
        f_res = apply_hard_filters(
            candidates_df,
            min_experience=float(st.session_state.get("min_experience", 0.0)),
            degree_requirement=str(st.session_state.get("degree_requirement", "Any")),
        )
        eligible_df = f_res.eligible_df
        st.session_state["filter_result"] = f_res

    kpis = compute_dashboard_kpis(candidates_df, eligible_df, results_df, threshold=threshold)

    # KPI Row
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        render_kpi_card(
            "Total Candidates",
            kpis["total_candidates"],
            "Loaded profiles",
            accent_color="#6366F1",
            tooltip="Total anonymized candidate profiles currently loaded.",
        )
    with k2:
        render_kpi_card(
            "Eligible Candidates",
            kpis["eligible_candidates"],
            "Passed hard filters",
            accent_color="#8B5CF6",
            tooltip="Candidates satisfying minimum experience and degree filters.",
        )
    with k3:
        render_kpi_card(
            "Evaluated",
            kpis["evaluated_candidates"],
            "AI scored",
            accent_color="#3B82F6",
            tooltip="Eligible candidates successfully evaluated by Groq.",
        )
    with k4:
        render_kpi_card(
            "Shortlisted",
            kpis["shortlisted_candidates"],
            f"Score >= {threshold:.0f}",
            accent_color="#10B981",
            tooltip="Evaluated candidates meeting the configured match threshold.",
        )
    with k5:
        avg_disp = f"{kpis['avg_match_score']:.1f}" if kpis["evaluated_candidates"] > 0 else "—"
        render_kpi_card(
            "Average Score",
            avg_disp,
            "Out of 100" if kpis["evaluated_candidates"] > 0 else "Awaiting analysis",
            accent_color="#F59E0B",
            tooltip="Mean match score across evaluated candidates (computed via Pandas).",
        )
    with k6:
        max_disp = f"{kpis['highest_match_score']:.1f}" if kpis["evaluated_candidates"] > 0 else "—"
        render_kpi_card(
            "Highest Score",
            max_disp,
            "Top candidate" if kpis["evaluated_candidates"] > 0 else "Awaiting analysis",
            accent_color="#10B981",
            tooltip="Maximum match score across evaluated candidates.",
        )

    render_human_oversight_banner()

    theme_mode = st.session_state.get("theme_mode", "dark")

    if candidates_df is None or candidates_df.empty:
        render_empty_state(
            "No Candidate Dataset Loaded",
            "Click 'Load Demo Dataset' above to explore 60 anonymized candidate profiles, or open Candidate Management to upload your own CSV.",
            icon="📂",
        )
        return

    # Dataset-level visualizations (available as soon as candidates are loaded)
    st.markdown("### Dataset Insights")
    c1, c2 = st.columns(2)
    with c1:
        skill_freq = compute_skill_frequencies(candidates_df, top_n=12)
        if not skill_freq.empty:
            st.plotly_chart(chart_skills_frequency(skill_freq, theme_mode), width="stretch")
    with c2:
        deg_dist = compute_degree_distribution(candidates_df)
        if not deg_dist.empty:
            st.plotly_chart(chart_degree_donut(deg_dist, theme_mode), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        exp_dist = compute_experience_distribution(candidates_df)
        if not exp_dist.empty:
            st.plotly_chart(chart_experience_distribution(exp_dist, theme_mode), width="stretch")
    with c4:
        funnel_df = compute_funnel_dataframe(
            kpis["total_candidates"],
            kpis["eligible_candidates"],
            kpis["evaluated_candidates"],
            kpis["shortlisted_candidates"],
        )
        st.plotly_chart(chart_evaluation_funnel(funnel_df, theme_mode), width="stretch")

    # AI Evaluation visualizations (shown when results exist)
    if results_df is not None and not results_df.empty:
        st.markdown("### Evaluation & Shortlisting Analytics")
        r1, r2 = st.columns(2)
        with r1:
            st.plotly_chart(chart_score_histogram(results_df, theme_mode), width="stretch")
        with r2:
            st.plotly_chart(chart_top_candidates_bar(results_df, theme_mode, top_n=10), width="stretch")

        matched_df, missing_df = compute_matched_missing_counts(results_df, top_n=12)
        if not matched_df.empty or not missing_df.empty:
            st.plotly_chart(
                chart_matched_vs_missing(matched_df, missing_df, theme_mode),
                width="stretch",
            )
    else:
        render_empty_state(
            "AI Evaluation Pending",
            "Configure a job description and run AI Analysis to view score distributions, top-10 rankings, and matched vs. missing skill charts.",
            icon="🤖",
        )
