"""Page 1 — Executive Overview Dashboard for TalentMatch AI."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_human_oversight_banner,
    render_kpi_card,
    render_page_header,
    render_workflow_tracker,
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
    """Render the hybrid executive Overview dashboard."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="TalentMatch AI",
        subtitle=(
            "Intelligent Screening. Explainable Decisions. — Upload anonymized profiles, "
            "extract requirements with Groq, filter with Pandas, and rank candidates for human review."
        ),
        badge="AI-Powered Talent Intelligence • Assignment AI-12",
        status_text=f"{len(candidates_df)} Profiles Loaded" if (candidates_df := st.session_state.get("candidates_df")) is not None and not candidates_df.empty else "Awaiting Dataset",
        status_tone="success" if candidates_df is not None and not candidates_df.empty else "info",
    )

    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    threshold = float(st.session_state.get("score_threshold", 60.0))

    # Quick Actions
    st.markdown("#### Quick Actions")
    qa1, qa2, qa3, qa4 = st.columns(4)
    with qa1:
        if st.button("Upload Candidates", icon=":material/upload_file:", width="stretch"):
            st.session_state["current_page"] = "Candidate Management"
            st.rerun()
    with qa2:
        if st.button("Load Demo Dataset", icon=":material/dataset:", type="primary" if candidates_df is None else "secondary", width="stretch"):
            _load_demo_dataset()
            st.rerun()
    with qa3:
        if st.button("Configure Job Description", icon=":material/description:", type="primary" if (candidates_df is not None and not st.session_state.get("approved_must_have")) else "secondary", width="stretch"):
            st.session_state["current_page"] = "Job Description"
            st.rerun()
    with qa4:
        if st.button("Open AI Analysis", icon=":material/bolt:", type="primary" if (candidates_df is not None and bool(st.session_state.get("approved_must_have"))) else "secondary", width="stretch"):
            st.session_state["current_page"] = "AI Analysis"
            st.rerun()

    # Compute eligible candidates dynamically via Pandas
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
    completion_pct = (
        f"{(kpis['evaluated_candidates'] / kpis['eligible_candidates']) * 100.0:.1f}%"
        if kpis["eligible_candidates"] > 0 and kpis["evaluated_candidates"] > 0
        else ("0.0%" if kpis["eligible_candidates"] > 0 else "—")
    )

    # 6 KPI Cards
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        render_kpi_card(
            "Total Candidates",
            kpis["total_candidates"],
            "Anonymized profiles" if kpis["total_candidates"] > 0 else "No dataset loaded",
            accent_color="#6366F1",
            tooltip="Total anonymized candidate profiles currently loaded.",
            icon="users",
        )
    with k2:
        render_kpi_card(
            "Eligible Candidates",
            kpis["eligible_candidates"],
            "Passed hard filters" if kpis["total_candidates"] > 0 else "Awaiting dataset",
            accent_color="#8B5CF6",
            tooltip="Candidates satisfying minimum experience and degree filters.",
            icon="check",
        )
    with k3:
        render_kpi_card(
            "Evaluated",
            kpis["evaluated_candidates"],
            "AI rubric scored" if kpis["evaluated_candidates"] > 0 else "Not yet evaluated",
            accent_color="#06B6D4",
            tooltip="Eligible candidates successfully evaluated by Groq.",
            icon="bolt",
        )
    with k4:
        render_kpi_card(
            "Shortlisted",
            kpis["shortlisted_candidates"],
            f"Score >= {threshold:.0f}" if kpis["evaluated_candidates"] > 0 else "Not yet evaluated",
            accent_color="#10B981",
            tooltip="Evaluated candidates meeting the configured match threshold.",
            icon="star",
        )
    with k5:
        avg_disp = f"{kpis['avg_match_score']:.1f}" if kpis["evaluated_candidates"] > 0 else "—"
        render_kpi_card(
            "Average Score",
            avg_disp,
            "Out of 100" if kpis["evaluated_candidates"] > 0 else "Awaiting analysis",
            accent_color="#F59E0B",
            tooltip="Mean match score across evaluated candidates (computed via Pandas).",
            icon="gauge",
            mono_value=True,
        )
    with k6:
        render_kpi_card(
            "Completion Rate",
            completion_pct,
            f"{kpis['evaluated_candidates']}/{kpis['eligible_candidates']} eligible" if kpis["eligible_candidates"] > 0 else "Awaiting filters",
            accent_color="#06B6D4",
            tooltip="Percentage of eligible candidates evaluated.",
            icon="pie",
            mono_value=True,
        )

    # Recruitment Workflow Stepper
    has_data = candidates_df is not None and not candidates_df.empty
    has_jd = bool(st.session_state.get("approved_must_have") or st.session_state.get("approved_nice_to_have"))
    has_evals = results_df is not None and not results_df.empty
    has_cmp = bool(
        has_evals
        and st.session_state.get("compare_candidate_a")
        and st.session_state.get("compare_candidate_b")
    )

    st.markdown("#### Recruitment Pipeline Progress")
    render_workflow_tracker(
        [
            ("1. Dataset", f"{kpis['total_candidates']} loaded" if has_data else "Pending", "done" if has_data else "active"),
            ("2. Job Config", st.session_state.get("job_title") or "Skills approved" if has_jd else "Pending", "done" if has_jd else ("active" if has_data else "pending")),
            ("3. AI Analysis", f"{kpis['evaluated_candidates']}/{kpis['eligible_candidates']} scored" if has_evals else "Pending", "done" if (has_evals and kpis["evaluated_candidates"] == kpis["eligible_candidates"]) else ("active" if has_jd else "pending")),
            ("4. Shortlist", f"{kpis['shortlisted_candidates']} >= {threshold:.0f}" if has_evals else "Pending", "done" if has_evals else "pending"),
            ("5. Comparison", "Ready" if (has_evals and len(results_df) >= 2) else "Pending", "done" if has_cmp else ("active" if (has_evals and len(results_df) >= 2) else "pending")),
            ("6. Reports", "Exports ready" if has_evals else "Pending", "done" if has_evals else "pending"),
        ]
    )

    render_human_oversight_banner()

    theme_mode = st.session_state.get("theme_mode", "dark")

    if not has_data:
        render_empty_state(
            "No Candidate Dataset Loaded",
            "Start by loading the 60-profile synthetic demo dataset or uploading a validated anonymized CSV.",
            icon="⊞",
            next_step="Click 'Load Demo Dataset' above or open Candidate Management.",
        )
        return

    # Genuine Workspace Activity Snapshot
    activity_events: list[dict[str, str]] = []
    if st.session_state.get("dataset_source_name"):
        activity_events.append({"Stage": "Dataset", "Event": f"Loaded {kpis['total_candidates']} profiles from {st.session_state['dataset_source_name']}"})
    if st.session_state.get("job_title"):
        activity_events.append({"Stage": "Job Config", "Event": f"Target role '{st.session_state['job_title']}' (Min exp: {st.session_state.get('min_experience', 0.0):.1f} yrs, {st.session_state.get('degree_requirement', 'Any')})"})
    if st.session_state.get("analysis_status_message"):
        activity_events.append({"Stage": "AI Analysis", "Event": str(st.session_state["analysis_status_message"])})
    rev_count = sum(1 for v in st.session_state.get("review_status", {}).values() if v != "Pending Review")
    if rev_count > 0:
        activity_events.append({"Stage": "Human Review", "Event": f"{rev_count} candidate(s) tagged for reviewer action"})
    if st.session_state.get("last_saved_at"):
        activity_events.append({"Stage": "Persistence", "Event": f"Workspace '{st.session_state.get('workspace_id', 'local-default')}' saved at {st.session_state['last_saved_at']}"})

    if activity_events:
        with st.expander("🕒 Recent Workspace Activity (Genuine Session Events)", expanded=False):
            st.dataframe(activity_events, width="stretch", hide_index=True)

    # Analytics Preview
    st.markdown("### Talent Pool Intelligence")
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

    if has_evals:
        st.markdown("### Evaluation & Shortlist Preview")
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
            "Configure job requirements and run AI Analysis to unlock score distributions, top-ranked candidates, and skill coverage analytics.",
            icon="⚡",
            next_step="Open Job Description or click 'Open AI Analysis' above.",
        )
