"""Reports & Analytics page with interactive Plotly charts and CSV/Markdown exports."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import render_empty_state, render_page_header
from components.charts import (
    chart_component_averages,
    chart_degree_donut,
    chart_evaluation_funnel,
    chart_experience_distribution,
    chart_score_histogram,
    chart_skills_frequency,
    chart_two_category_pie,
)
from core.analytics import (
    build_analysis_summary_report,
    compute_component_averages,
    compute_dashboard_kpis,
    compute_degree_distribution,
    compute_experience_distribution,
    compute_funnel_dataframe,
    compute_matched_missing_counts,
)
from core.data_processor import apply_hard_filters
from core.scoring_engine import compare_two_candidates
from core.session_state import invalidate_if_stale


def render_reports_page() -> None:
    """Render recruitment analytics and downloadable reports."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="Reports & Analytics",
        subtitle="Explore recruitment funnel metrics, skill gap trends, rubric component averages, and export structured reports.",
        badge="Pandas Analytics & Exports",
    )

    candidates_df: pd.DataFrame | None = st.session_state.get("candidates_df")
    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    failed_map: dict = st.session_state.get("failed_evaluations", {})
    theme_mode = st.session_state.get("theme_mode", "dark")

    if candidates_df is None or candidates_df.empty:
        render_empty_state(
            "No Dataset Available for Analytics",
            "Load or upload a candidate dataset first to view analytics and unlock report exports.",
            icon="📊",
        )
        return

    f_res = apply_hard_filters(
        candidates_df,
        min_experience=float(st.session_state.get("min_experience", 0.0)),
        degree_requirement=str(st.session_state.get("degree_requirement", "Any")),
    )
    threshold = float(st.session_state.get("score_threshold", 60.0))
    kpis = compute_dashboard_kpis(candidates_df, f_res.eligible_df, results_df, threshold=threshold)

    # Export Center
    st.markdown("#### Downloadable Reports")
    has_results = results_df is not None and not results_df.empty
    comp_a = st.session_state.get("compare_candidate_a")
    comp_b = st.session_state.get("compare_candidate_b")
    if has_results and len(results_df) >= 2 and (not comp_a or not comp_b or comp_a == comp_b):
        comp_a = str(results_df.iloc[0]["candidate_id"])
        comp_b = str(results_df.iloc[1]["candidate_id"])
    has_compare = bool(has_results and len(results_df) >= 2 and comp_a and comp_b and comp_a != comp_b)

    e1, e2, e3, e4 = st.columns(4)
    with e1:
        full_csv = (
            results_df.drop(columns=["matched_skills", "missing_skills", "strengths", "qualification_gaps"], errors="ignore")
            .to_csv(index=False)
            .encode("utf-8")
            if has_results
            else b""
        )
        st.download_button(
            "⬇️ Full Evaluation CSV",
            data=full_csv,
            file_name="talentmatch_full_evaluations.csv",
            mime="text/csv",
            disabled=not has_results,
            width="stretch",
        )
    with e2:
        shortlist_df = (
            results_df[results_df["match_score"] >= threshold]
            if has_results
            else pd.DataFrame()
        )
        shortlist_csv = (
            shortlist_df[
                [
                    "rank",
                    "candidate_id",
                    "degree",
                    "experience_years",
                    "match_score",
                    "match_band",
                    "matched_skills_str",
                    "missing_skills_str",
                    "justification_text",
                    "review_status",
                ]
            ]
            .to_csv(index=False)
            .encode("utf-8")
            if not shortlist_df.empty
            else b""
        )
        st.download_button(
            "⬇️ Ranked Shortlist CSV",
            data=shortlist_csv,
            file_name="talentmatch_shortlist_filtered.csv",
            mime="text/csv",
            disabled=shortlist_df.empty,
            width="stretch",
        )
    with e3:
        if has_compare:
            comp = compare_two_candidates(
                results_df,
                comp_a,
                comp_b,
            )
            comp_csv = comp["comparison_table"].to_csv(index=False).encode("utf-8")
        else:
            comp_csv = b""
        st.download_button(
            "⬇️ Comparison CSV",
            data=comp_csv,
            file_name="talentmatch_comparison.csv",
            mime="text/csv",
            disabled=not bool(has_compare),
            width="stretch",
        )
    with e4:
        summary_md = build_analysis_summary_report(
            job_title=st.session_state.get("job_title", ""),
            kpis=kpis,
            threshold=threshold,
            failed_count=len(failed_map),
            model_used=st.session_state.get("groq_model", ""),
            prompt_version=st.session_state.get("prompt_version", "v2"),
            results_df=results_df,
        ).encode("utf-8")
        st.download_button(
            "⬇️ Analysis Summary (.md)",
            data=summary_md,
            file_name="talentmatch_analysis_summary.md",
            mime="text/markdown",
            width="stretch",
        )

    st.markdown("---")

    # Dataset & Filtering Charts
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            chart_two_category_pie(
                labels=["Eligible", "Excluded"],
                values=[f_res.eligible_count, f_res.excluded_count],
                colors=["#10B981", "#EF4444"],
                title="Eligible vs. Excluded Candidates (Hard Filters)",
                theme_mode=theme_mode,
            ),
            width="stretch",
        )
    with c2:
        funnel_df = compute_funnel_dataframe(
            kpis["total_candidates"],
            kpis["eligible_candidates"],
            kpis["evaluated_candidates"],
            kpis["shortlisted_candidates"],
        )
        st.plotly_chart(chart_evaluation_funnel(funnel_df, theme_mode), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(
            chart_experience_distribution(compute_experience_distribution(candidates_df), theme_mode),
            width="stretch",
        )
    with c4:
        st.plotly_chart(
            chart_degree_donut(compute_degree_distribution(candidates_df), theme_mode),
            width="stretch",
        )

    if not has_results:
        render_empty_state(
            "AI Evaluation Charts Pending",
            "Run AI Analysis to view score distributions, component averages, matched/missing skill charts, and evaluation success breakdowns.",
            icon="🤖",
        )
        return

    # Evaluation Charts
    r1, r2 = st.columns(2)
    with r1:
        st.plotly_chart(chart_score_histogram(results_df, theme_mode), width="stretch")
    with r2:
        comp_avg = compute_component_averages(results_df)
        st.plotly_chart(chart_component_averages(comp_avg, theme_mode), width="stretch")

    matched_df, missing_df = compute_matched_missing_counts(results_df, top_n=12)
    r3, r4 = st.columns(2)
    with r3:
        if not matched_df.empty:
            st.plotly_chart(
                chart_skills_frequency(matched_df, theme_mode, title="Top Matched Job Skills", color="#10B981"),
                width="stretch",
            )
    with r4:
        if not missing_df.empty:
            st.plotly_chart(
                chart_skills_frequency(missing_df, theme_mode, title="Most Frequently Missing Skills", color="#EF4444"),
                width="stretch",
            )

    st.plotly_chart(
        chart_two_category_pie(
            labels=["Evaluated", "Failed"],
            values=[len(results_df), len(failed_map)],
            colors=["#6366F1", "#F59E0B"],
            title="AI Evaluation Success vs. Failures",
            theme_mode=theme_mode,
        ),
        width="stretch",
    )
