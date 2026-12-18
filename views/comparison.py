"""Side-by-side Candidate Comparison page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_human_oversight_banner,
    render_page_header,
    render_skill_tags,
)
from components.charts import chart_candidate_comparison_bars
from core.scoring_engine import compare_two_candidates
from core.session_state import invalidate_if_stale, persist_current_state


def render_comparison_page() -> None:
    """Render side-by-side comparison of any two evaluated candidates."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="Candidate Comparison",
        subtitle="Compare any two evaluated candidates side by side across rubric components, shared skills, and qualification gaps.",
        badge="Comparative Review",
    )

    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    if results_df is None or len(results_df) < 2:
        render_empty_state(
            "At Least Two Evaluated Candidates Required",
            "Run AI Analysis with at least two eligible candidates to unlock side-by-side candidate comparison.",
            icon="⚖️",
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
        st.info(
            f"**Identical Qualification Profile Detected:** {cand_a_id} and {cand_b_id} share identical "
            f"degree, experience, skills, projects, and certifications. Their qualification-based "
            f"evaluations should be equivalent (observed score difference: {comp['abs_score_difference']:.1f} pts)."
        )

    theme_mode = st.session_state.get("theme_mode", "dark")
    st.plotly_chart(
        chart_candidate_comparison_bars(comp["candidate_a"], comp["candidate_b"], theme_mode),
        width="stretch",
    )

    st.markdown("#### Side-by-Side Comparison Matrix")
    st.dataframe(comp["comparison_table"], width="stretch", hide_index=True)

    # Skill Overlap & Gaps
    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown("##### Shared Matched Skills")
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

    # Export Comparison CSV
    comp_csv = comp["comparison_table"].to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇️ Download Comparison CSV",
        data=comp_csv,
        file_name=f"talentmatch_compare_{cand_a_id}_vs_{cand_b_id}.csv",
        mime="text/csv",
    )
