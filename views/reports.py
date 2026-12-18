"""Page 7 — Reports & Recruitment Intelligence Dashboard."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
)
from components.charts import (
    chart_component_averages,
    chart_degree_donut,
    chart_evaluation_funnel,
    chart_experience_distribution,
    chart_experience_vs_score_scatter,
    chart_matched_vs_missing,
    chart_score_histogram,
    chart_skills_frequency,
    chart_top_candidates_bar,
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


def _compute_skill_group_coverage(
    results_df: pd.DataFrame,
    skill_list: list[str],
) -> pd.DataFrame:
    """Compute Pandas match counts for a specific approved skill list."""
    if results_df is None or results_df.empty or not skill_list:
        return pd.DataFrame(columns=["skill", "count"])
    total = len(results_df)
    rows = []
    for sk in skill_list:
        sk_lower = sk.strip().lower()
        cnt = int(
            results_df["matched_skills"]
            .apply(lambda lst: any(str(x).strip().lower() == sk_lower for x in lst))
            .sum()
        )
        rows.append({"skill": sk, "count": cnt, "coverage_pct": round((cnt / max(1, total)) * 100.0, 1)})
    return pd.DataFrame(rows).sort_values("count", ascending=False)


def render_reports_page() -> None:
    """Render recruitment analytics and downloadable reports."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="Reports & Recruitment Intelligence",
        subtitle="Interactive Pandas analytics, skill coverage breakdowns, API telemetry, and structured report exports.",
        badge="Analytics & Export Center",
    )

    candidates_df: pd.DataFrame | None = st.session_state.get("candidates_df")
    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    failed_map: dict = st.session_state.get("failed_evaluations", {})
    theme_mode = st.session_state.get("theme_mode", "dark")

    if candidates_df is None or candidates_df.empty:
        render_empty_state(
            "No Dataset Available for Analytics",
            "Load or upload a candidate dataset first to view talent pool analytics and unlock report exports.",
            icon="◔",
            next_step="Open Candidate Management or click Load Demo Dataset on Overview.",
        )
        return

    f_res = apply_hard_filters(
        candidates_df,
        min_experience=float(st.session_state.get("min_experience", 0.0)),
        degree_requirement=str(st.session_state.get("degree_requirement", "Any")),
    )
    threshold = float(st.session_state.get("score_threshold", 60.0))
    kpis = compute_dashboard_kpis(candidates_df, f_res.eligible_df, results_df, threshold=threshold)
    has_results = results_df is not None and not results_df.empty

    if has_results and len(results_df) < f_res.eligible_count:
        st.warning(
            f"Partial Evaluation Disclosure: Analytics and exports below reflect {len(results_df)} of "
            f"{f_res.eligible_count} eligible candidates evaluated so far."
        )

    # Export Center
    st.markdown("#### Downloadable Reports")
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
            "⬇ Full Evaluation CSV",
            data=full_csv,
            file_name="talentmatch_full_evaluations.csv",
            mime="text/csv",
            disabled=not has_results,
            width="stretch",
        )
    with e2:
        shortlist_df = results_df[results_df["match_score"] >= threshold] if has_results else pd.DataFrame()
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
            "⬇ Ranked Shortlist CSV",
            data=shortlist_csv,
            file_name="talentmatch_shortlist_filtered.csv",
            mime="text/csv",
            disabled=shortlist_df.empty,
            width="stretch",
        )
    with e3:
        if has_compare:
            comp = compare_two_candidates(results_df, comp_a, comp_b)
            comp_csv = comp["comparison_table"].to_csv(index=False).encode("utf-8")
        else:
            comp_csv = b""
        st.download_button(
            "⬇ Comparison CSV",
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
            "⬇ Analysis Summary (.md)",
            data=summary_md,
            file_name="talentmatch_analysis_summary.md",
            mime="text/markdown",
            width="stretch",
        )

    st.markdown("---")
    st.markdown("### Pool & Eligibility Distributions")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            chart_two_category_pie(
                labels=["Eligible", "Excluded"],
                values=[f_res.eligible_count, f_res.excluded_count],
                colors=["#10B981", "#EF4444"],
                title="Eligible vs. Excluded Candidates",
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
            "AI Evaluation Analytics Pending",
            "Run AI Analysis to populate match score distributions, rubric component breakdowns, skill coverage, and API telemetry.",
            icon="⚡",
            next_step="Open AI Analysis and evaluate eligible candidates.",
        )
        return

    st.markdown("---")
    st.markdown("### AI Evaluation & Skill Coverage Analytics")

    r1, r2 = st.columns(2)
    with r1:
        st.plotly_chart(chart_score_histogram(results_df, theme_mode), width="stretch")
    with r2:
        st.plotly_chart(chart_top_candidates_bar(results_df, theme_mode, top_n=10), width="stretch")

    r3, r4 = st.columns(2)
    with r3:
        comp_avg = compute_component_averages(results_df)
        st.plotly_chart(chart_component_averages(comp_avg, theme_mode), width="stretch")
    with r4:
        st.plotly_chart(chart_experience_vs_score_scatter(results_df, theme_mode), width="stretch")

    # Approved Must-Have & Nice-to-Have Skill Coverage
    must_cov = _compute_skill_group_coverage(results_df, st.session_state.get("approved_must_have", []))
    nice_cov = _compute_skill_group_coverage(results_df, st.session_state.get("approved_nice_to_have", []))
    if not must_cov.empty or not nice_cov.empty:
        sc1, sc2 = st.columns(2)
        with sc1:
            if not must_cov.empty:
                st.plotly_chart(
                    chart_skills_frequency(must_cov[["skill", "count"]], theme_mode, title="Must-Have Skill Coverage", color="#6366F1"),
                    width="stretch",
                )
        with sc2:
            if not nice_cov.empty:
                st.plotly_chart(
                    chart_skills_frequency(nice_cov[["skill", "count"]], theme_mode, title="Nice-to-Have Skill Coverage", color="#06B6D4"),
                    width="stretch",
                )

    matched_df, missing_df = compute_matched_missing_counts(results_df, top_n=12)
    if not matched_df.empty or not missing_df.empty:
        st.plotly_chart(chart_matched_vs_missing(matched_df, missing_df, theme_mode), width="stretch")
        r5, r6 = st.columns(2)
        with r5:
            if not matched_df.empty:
                st.plotly_chart(
                    chart_skills_frequency(matched_df, theme_mode, title="Most Frequently Matched Skills", color="#10B981"),
                    width="stretch",
                )
        with r6:
            if not missing_df.empty:
                st.plotly_chart(
                    chart_skills_frequency(missing_df, theme_mode, title="Most Frequently Missing Skills", color="#EF4444"),
                    width="stretch",
                )

    # Completion & API Performance Statistics (from genuine session telemetry)
    st.markdown("---")
    st.markdown("### Evaluation Completion & Session API Statistics")
    pending_cnt = max(0, f_res.eligible_count - len(results_df) - len(failed_map))
    e_left, e_right = st.columns([1.2, 1.3])
    with e_left:
        st.plotly_chart(
            chart_two_category_pie(
                labels=["Evaluated", "Failed", "Pending"],
                values=[len(results_df), len(failed_map), pending_cnt],
                colors=["#10B981", "#EF4444", "#F59E0B"],
                title="Evaluation Status Distribution",
                theme_mode=theme_mode,
            ),
            width="stretch",
        )
    with e_right:
        api_reqs = int(st.session_state.get("analysis_api_requests", 0))
        tot_toks = int(st.session_state.get("analysis_total_tokens", 0))
        cache_hits = int(st.session_state.get("analysis_cache_hits", 0))
        elapsed_s = float(st.session_state.get("analysis_elapsed_sec", 0.0))

        p1, p2 = st.columns(2)
        with p1:
            render_kpi_card("Elapsed Time", f"{elapsed_s:.1f}s", "Recorded session duration", "#6366F1", icon="clock", mono_value=True)
        with p2:
            render_kpi_card("API Requests", api_reqs, f"Cache hits: {cache_hits}", "#06B6D4", icon="bolt", mono_value=True)
        p3, p4 = st.columns(2)
        with p3:
            render_kpi_card("Total Tokens", tot_toks, "Observed Groq usage", "#8B5CF6", icon="gauge", mono_value=True)
        with p4:
            comp_rate = round((len(results_df) / max(1, f_res.eligible_count)) * 100.0, 1)
            render_kpi_card("Completion Rate", f"{comp_rate:.1f}%", f"{len(results_df)}/{f_res.eligible_count} eligible", "#10B981", icon="check", mono_value=True)
