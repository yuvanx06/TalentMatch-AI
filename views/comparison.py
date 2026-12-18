"""Page 6 — Side-by-Side Candidate Comparison Workspace."""

from __future__ import annotations

import html
import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_human_oversight_banner,
    render_page_header,
    render_skill_tags,
    render_status_pill,
)
from components.charts import (
    chart_candidate_comparison_bars,
    chart_candidate_comparison_radar,
)
from core.scoring_engine import compare_two_candidates
from core.session_state import invalidate_if_stale, persist_current_state


def _render_candidate_summary_card(cand: dict, label: str, accent: str) -> None:
    """Render an equal-height candidate summary card for side-by-side comparison."""
    st.markdown(
        f"""
        <div class="tm-cand-card" style="border-top: 3px solid {accent};">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <span style="font-size:0.76rem; font-weight:700; color:var(--tm-text-muted); text-transform:uppercase;">
                    {html.escape(label)}
                </span>
                <span class="tm-mono" style="font-size:1.35rem; font-weight:700; font-variant-numeric:tabular-nums; color:{accent};">
                    {float(cand['match_score']):.1f} / 100
                </span>
            </div>
            <h3 style="margin:0.2rem 0 0.25rem 0; font-size:1.2rem;"><span class="tm-mono">{html.escape(str(cand['candidate_id']))}</span> &bull; Rank #{int(cand['rank'])}</h3>
            <div style="font-size:0.86rem; color:var(--tm-text-secondary); margin-bottom:0.65rem;">
                <strong>Degree:</strong> {html.escape(str(cand['degree']))} &nbsp;|&nbsp;
                <strong>Experience:</strong> {float(cand['experience_years']):.1f} yrs
            </div>
            <div style="font-size:0.84rem; color:var(--tm-text-secondary); line-height:1.45;">
                <strong>Projects:</strong> {html.escape(str(cand['projects']))}<br/>
                <strong>Certifications:</strong> {html.escape(str(cand['certifications']))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("**Matched Skills**")
    render_skill_tags(cand["matched_skills"], variant="matched")
    st.markdown("**Missing Skills**")
    render_skill_tags(cand["missing_skills"], variant="missing", empty_text="None")
    st.markdown("**AI Justification**")
    st.info(f"1. {cand['justification_line_1']}\n\n2. {cand['justification_line_2']}")


def render_comparison_page() -> None:
    """Render side-by-side comparison of any two evaluated candidates."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="Candidate Comparison",
        subtitle="Compare two evaluated candidates side by side across rubric points, radar profiles, and skill coverage.",
        badge="Comparative Evidence Review",
    )

    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    if results_df is None or len(results_df) < 2:
        render_empty_state(
            "At Least Two Evaluated Candidates Required",
            "Run AI Analysis with at least two eligible candidates to unlock side-by-side comparison.",
            icon="⇄",
            next_step="Complete evaluation on AI Analysis or load a saved session with >= 2 candidates.",
        )
        return

    ids = results_df["candidate_id"].tolist()
    default_a = st.session_state.get("compare_candidate_a")
    default_b = st.session_state.get("compare_candidate_b")
    idx_a = ids.index(default_a) if default_a in ids else 0
    idx_b = ids.index(default_b) if default_b in ids else (1 if len(ids) > 1 else 0)

    col_a, col_b = st.columns(2)
    with col_a:
        cand_a_id = st.selectbox("Select Candidate A", options=ids, index=idx_a)
    with col_b:
        cand_b_id = st.selectbox("Select Candidate B", options=ids, index=idx_b)

    prev_a = st.session_state.get("compare_candidate_a")
    prev_b = st.session_state.get("compare_candidate_b")
    st.session_state["compare_candidate_a"] = cand_a_id
    st.session_state["compare_candidate_b"] = cand_b_id
    if cand_a_id != prev_a or cand_b_id != prev_b:
        persist_current_state(st.session_state)

    if cand_a_id == cand_b_id:
        st.warning("Select two different candidate IDs to perform a side-by-side comparison.")
        return

    comp = compare_two_candidates(results_df, cand_a_id, cand_b_id)
    render_human_oversight_banner()

    if comp["identical_qualifications"]:
        render_status_pill(
            f"Identical Qualification Profiles • Score Difference: {comp['abs_score_difference']:.1f} pts",
            tone="info",
        )
        st.info(
            f"**Identical Qualification Profile Detected:** {cand_a_id} and {cand_b_id} share identical "
            "degree, experience, skills, projects, and certifications; qualification-based evaluations should be equivalent."
        )

    # Equal-sized Candidate Summary Cards
    c_left, c_right = st.columns(2)
    with c_left:
        _render_candidate_summary_card(comp["candidate_a"], "Candidate A", "#6366F1")
    with c_right:
        _render_candidate_summary_card(comp["candidate_b"], "Candidate B", "#06B6D4")

    # Visual Comparison: Grouped Bars + Normalized Radar
    theme_mode = st.session_state.get("theme_mode", "dark")
    v1, v2 = st.columns(2)
    with v1:
        st.plotly_chart(
            chart_candidate_comparison_bars(comp["candidate_a"], comp["candidate_b"], theme_mode),
            width="stretch",
        )
    with v2:
        radar_fig = chart_candidate_comparison_radar(comp["candidate_a"], comp["candidate_b"], theme_mode)
        if radar_fig is not None:
            st.plotly_chart(radar_fig, width="stretch")

    st.markdown("#### Detailed Component Comparison Matrix")
    st.dataframe(comp["comparison_table"], width="stretch", hide_index=True)

    # Skill Overlap & Gaps
    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown("##### Common Matched Skills")
        render_skill_tags(comp["shared_matched_skills"], variant="matched", empty_text="No shared matched skills.")
    with s2:
        st.markdown(f"##### Unique to {cand_a_id}")
        render_skill_tags(comp["unique_a_skills"], variant="must", empty_text="None")
    with s3:
        st.markdown(f"##### Unique to {cand_b_id}")
        render_skill_tags(comp["unique_b_skills"], variant="nice", empty_text="None")

    st.markdown("#### Documented Qualification Gaps")
    g1, g2 = st.columns(2)
    with g1:
        st.markdown(f"**{cand_a_id} Gaps**")
        gaps_a = comp["candidate_a"].get("qualification_gaps", [])
        if gaps_a:
            for g in gaps_a:
                st.markdown(f"- {g}")
        else:
            st.caption("No documented gaps.")
    with g2:
        st.markdown(f"**{cand_b_id} Gaps**")
        gaps_b = comp["candidate_b"].get("qualification_gaps", [])
        if gaps_b:
            for g in gaps_b:
                st.markdown(f"- {g}")
        else:
            st.caption("No documented gaps.")

    comp_csv = comp["comparison_table"].to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇ Download Comparison CSV",
        data=comp_csv,
        file_name=f"talentmatch_compare_{cand_a_id}_vs_{cand_b_id}.csv",
        mime="text/csv",
    )
