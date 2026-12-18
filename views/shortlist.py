"""Ranked Shortlist & Candidate Detail Interface page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_human_oversight_banner,
    render_kpi_card,
    render_page_header,
    render_score_breakdown_bars,
    render_skill_tags,
)
from core.scoring_engine import build_ranked_results_dataframe
from core.session_state import invalidate_if_stale, persist_current_state


REVIEW_OPTIONS = (
    "Pending Review",
    "Shortlisted for Review",
    "Needs Verification",
    "Hold",
)


def render_shortlist_page() -> None:
    """Render the Ranked Shortlist table, filters, exports, and Candidate Detail panel."""
    invalidate_if_stale(st.session_state)

    render_page_header(
        title="Ranked Shortlist & Candidate Details",
        subtitle="Inspect evidence-backed rankings, filter by score or skills, mark candidates for human review, and export shortlists.",
        badge="Decision Support Workspace",
    )

    results_df: pd.DataFrame | None = st.session_state.get("results_df")
    if results_df is None or results_df.empty:
        render_empty_state(
            "No Evaluated Candidates Yet",
            "Run AI Analysis on eligible candidates first to populate the ranked shortlist.",
            icon="🏆",
        )
        return

    # Refresh review statuses into DataFrame cleanly
    f_res = st.session_state.get("filter_result")
    evals = st.session_state.get("evaluations", {})
    if f_res is not None and evals:
        band_cfg = (
            float(st.session_state.get("band_excellent_min", 90.0)),
            float(st.session_state.get("band_strong_min", 75.0)),
            float(st.session_state.get("band_moderate_min", 60.0)),
        )
        results_df = build_ranked_results_dataframe(
            f_res.eligible_df,
            evals,
            st.session_state.get("review_status", {}),
            band_thresholds=band_cfg,
        )
        st.session_state["results_df"] = results_df

    if f_res is not None and len(results_df) < f_res.eligible_count:
        st.warning(
            f"Partial Evaluation Results: Showing {len(results_df)} of {f_res.eligible_count} eligible candidates "
            "evaluated so far. Return to AI Analysis to resume pending or retry failed candidates."
        )

    threshold = float(st.session_state.get("score_threshold", 60.0))
    meeting_threshold = int((results_df["match_score"] >= threshold).sum())
    avg_score = round(float(results_df["match_score"].mean()), 1)
    max_score = round(float(results_df["match_score"].max()), 1)

    # Summary Cards
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Candidates Evaluated", len(results_df), "Eligible pool", "#6366F1")
    with k2:
        render_kpi_card("Meeting Threshold", meeting_threshold, f"Score >= {threshold:.0f}", "#10B981")
    with k3:
        render_kpi_card("Average Score", f"{avg_score:.1f}", "Out of 100", "#F59E0B")
    with k4:
        render_kpi_card("Highest Score", f"{max_score:.1f}", f"Top: {results_df.iloc[0]['candidate_id']}", "#8B5CF6")

    render_human_oversight_banner()

    # Filter & Shortlist Size Controls
    st.markdown("#### Filter & Shortlist Controls")
    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.2, 1.4])
    with c1:
        search_id = st.text_input("Search Candidate ID", placeholder="CAN-...")
    with c2:
        min_score_filter = st.slider("Min Match Score", 0, 100, 0, step=5)
    with c3:
        max_exp_val = max(1.0, float(results_df["experience_years"].max()))
        min_exp_filter = st.slider("Min Experience (yrs)", 0.0, max_exp_val, 0.0, step=0.5)
    with c4:
        all_matched_skills = sorted(
            {s for skills in results_df["matched_skills"] for s in skills}
        )
        skill_filter = st.multiselect("Filter by Matched Skills", options=all_matched_skills)

    max_shortlist_cap = int(st.session_state.get("max_shortlist", 0))
    size_options = ["All Evaluated", "Top 5", "Top 10", "Custom"]
    if max_shortlist_cap > 0:
        cap_label = f"Configured Cap (Top {max_shortlist_cap})"
        size_options.insert(0, cap_label)
    else:
        cap_label = ""

    s1, s2 = st.columns([1.5, 2.5])
    with s1:
        size_choice = st.selectbox(
            "Shortlist Size",
            options=size_options,
        )
    with s2:
        custom_n = len(results_df)
        if size_choice == "Custom":
            custom_n = st.number_input(
                "Custom Shortlist Count",
                min_value=1,
                max_value=max(1, len(results_df)),
                value=min(10, len(results_df)),
                step=1,
            )

    filtered = results_df.copy()
    if search_id.strip():
        filtered = filtered[
            filtered["candidate_id"].str.lower().str.contains(search_id.strip().lower(), na=False)
        ]
    filtered = filtered[filtered["match_score"] >= float(min_score_filter)]
    filtered = filtered[filtered["experience_years"] >= float(min_exp_filter)]
    if skill_filter:
        req_set = set(skill_filter)
        filtered = filtered[filtered["matched_skills"].apply(lambda lst: req_set.issubset(set(lst)))]

    if cap_label and size_choice == cap_label:
        filtered = filtered.head(max_shortlist_cap)
    elif size_choice == "Top 5":
        filtered = filtered.head(5)
    elif size_choice == "Top 10":
        filtered = filtered.head(10)
    elif size_choice == "Custom":
        filtered = filtered.head(int(custom_n))

    st.caption(
        f"Showing **{len(filtered)}** candidate(s). Note: Equal scores receive identical ranks; "
        "score bands are descriptive match indicators, not hiring decisions."
    )

    display_cols = [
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
    display_df = filtered[display_cols].rename(
        columns={
            "rank": "Rank",
            "candidate_id": "Candidate ID",
            "degree": "Degree",
            "experience_years": "Experience (yrs)",
            "match_score": "Match Score",
            "match_band": "Match Indicator",
            "matched_skills_str": "Matched Skills",
            "missing_skills_str": "Missing Skills",
            "justification_text": "Two-Line Justification",
            "review_status": "Review Status",
        }
    )
    st.dataframe(display_df, width="stretch", hide_index=True)

    # Export & Navigation Actions
    exp1, exp2 = st.columns([1.2, 1.2])
    with exp1:
        csv_bytes = display_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Download Shortlist CSV",
            data=csv_bytes,
            file_name="talentmatch_ranked_shortlist.csv",
            mime="text/csv",
            width="stretch",
        )
    with exp2:
        if st.button("⚖️ Navigate to Candidate Comparison", width="stretch"):
            st.session_state["current_page"] = "Candidate Comparison"
            st.rerun()

    # Candidate Detail Interface
    st.markdown("---")
    st.markdown("### Candidate Detail & Evidence Inspector")

    candidate_options = filtered["candidate_id"].tolist() if not filtered.empty else results_df["candidate_id"].tolist()
    default_cid = st.session_state.get("selected_detail_candidate")
    idx = candidate_options.index(default_cid) if default_cid in candidate_options else 0
    selected_cid = st.selectbox("Select Candidate for Detailed Inspection", options=candidate_options, index=idx)
    st.session_state["selected_detail_candidate"] = selected_cid

    detail_row = results_df.loc[results_df["candidate_id"] == selected_cid].iloc[0].to_dict()

    d_left, d_right = st.columns([1.3, 1.0])
    with d_left:
        st.markdown(
            f"#### {detail_row['candidate_id']} — Rank #{int(detail_row['rank'])} "
            f"({detail_row['match_score']:.1f}/100)"
        )
        st.caption(
            f"**Indicator:** {detail_row['match_band']}  |  "
            f"**Degree:** {detail_row['degree']}  |  "
            f"**Experience:** {detail_row['experience_years']:.1f} years"
        )

        st.markdown("**AI Two-Line Justification**")
        st.info(
            f"1. {detail_row['justification_line_1']}\n\n"
            f"2. {detail_row['justification_line_2']}"
        )

        st.markdown("**Matched Skills**")
        render_skill_tags(detail_row["matched_skills"], variant="matched")

        st.markdown("**Missing Approved Skills**")
        render_skill_tags(detail_row["missing_skills"], variant="missing", empty_text="No missing approved skills.")

        st.markdown("**Documented Projects**")
        st.write(detail_row["projects"])

        st.markdown("**Certifications**")
        st.write(detail_row["certifications"])

    with d_right:
        st.markdown("##### Rubric Component Breakdown")
        render_score_breakdown_bars(detail_row)

        if detail_row.get("qualification_gaps"):
            st.markdown("##### Qualification Gaps for Verification")
            for gap in detail_row["qualification_gaps"]:
                st.markdown(f"- {gap}")

        st.markdown("##### Human Review Status")
        current_rev = st.session_state.get("review_status", {}).get(selected_cid, "Pending Review")
        rev_idx = REVIEW_OPTIONS.index(current_rev) if current_rev in REVIEW_OPTIONS else 0
        new_rev = st.selectbox(
            "Update Review Status",
            options=list(REVIEW_OPTIONS),
            index=rev_idx,
            key=f"review_select_{selected_cid}",
        )
        if st.button("💾 Save Review Status", width="stretch"):
            st.session_state.setdefault("review_status", {})[selected_cid] = new_rev
            persist_current_state(st.session_state)
            st.success(f"Marked {selected_cid} as '{new_rev}' and saved.")
            st.rerun()
