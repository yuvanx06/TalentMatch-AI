"""Job Description & Requirement Extraction page."""

from __future__ import annotations

import json
import streamlit as st

from components.cards import render_page_header, render_skill_tags
from core.ai_engine import extract_skills_from_jd, normalize_skill_list
from core.data_processor import DEGREE_REQUIREMENT_OPTIONS, apply_hard_filters
from core.groq_client import GroqClient, GroqClientError, get_groq_config
from core.session_state import (
    get_sample_jds_path,
    invalidate_if_stale,
    persist_current_state,
)


def _load_sample_jds() -> list[dict]:
    path = get_sample_jds_path()
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_skill_editor(text: str) -> list[str]:
    parts = [p.strip() for p in text.replace("\n", ",").split(",")]
    return normalize_skill_list([p for p in parts if p])


def render_job_description_page() -> None:
    """Render the Job Description configuration and AI skill extraction page."""
    render_page_header(
        title="Job Description & Requirements",
        subtitle="Configure the target role, extract structured must-have and nice-to-have skills via Groq, and set deterministic hard filters.",
        badge="Requirement Engineering",
    )

    sample_jds = _load_sample_jds()
    groq_cfg = get_groq_config()

    # Sample JD Selector
    if sample_jds:
        st.markdown("#### Load Sample Job Description")
        s_col1, s_col2 = st.columns([3, 1.2])
        jd_labels = [f"{item['job_title']} (Min {item['min_experience']} yrs)" for item in sample_jds]
        with s_col1:
            chosen_idx = st.selectbox(
                "Sample Roles",
                options=list(range(len(sample_jds))),
                format_func=lambda idx: jd_labels[idx],
                label_visibility="collapsed",
            )
        with s_col2:
            if st.button("📥 Load Sample JD", width="stretch"):
                selected = sample_jds[chosen_idx]
                st.session_state["job_title"] = selected["job_title"]
                st.session_state["job_description"] = selected["description"]
                st.session_state["min_experience"] = float(selected["min_experience"])
                st.session_state["degree_requirement"] = selected["degree_requirement"]
                st.session_state["extracted_must_have"] = []
                st.session_state["extracted_nice_to_have"] = []
                st.session_state["approved_must_have"] = []
                st.session_state["approved_nice_to_have"] = []
                st.session_state["extraction_warning"] = ""
                invalidate_if_stale(st.session_state)
                persist_current_state(st.session_state)
                st.rerun()

    st.markdown("#### Role Details & Screening Configuration")
    c1, c2 = st.columns([1.8, 1.2])

    with c1:
        job_title_input = st.text_input(
            "Job Title",
            value=st.session_state.get("job_title", ""),
            placeholder="e.g., Python Developer",
        )
        jd_input = st.text_area(
            "Job Description",
            value=st.session_state.get("job_description", ""),
            height=210,
            placeholder="Paste or type the full job description with technical requirements, responsibilities, and preferred qualifications...",
        )

    with c2:
        min_exp_input = st.number_input(
            "Minimum Experience (years)",
            min_value=0.0,
            max_value=40.0,
            value=float(st.session_state.get("min_experience", 0.0)),
            step=0.5,
        )
        deg_opts = list(DEGREE_REQUIREMENT_OPTIONS)
        curr_deg = st.session_state.get("degree_requirement", "Any")
        deg_idx = deg_opts.index(curr_deg) if curr_deg in deg_opts else 0
        deg_input = st.selectbox(
            "Degree Requirement (Hard Filter Only)",
            options=deg_opts,
            index=deg_idx,
            help="Used strictly for deterministic Pandas filtering; excluded from AI scoring prompts.",
        )
        threshold_input = st.slider(
            "Minimum Match Score Threshold",
            min_value=0,
            max_value=100,
            value=int(st.session_state.get("score_threshold", 60)),
            step=5,
            help="Candidates at or above this score are counted in the shortlist.",
        )
        max_shortlist_input = st.number_input(
            "Maximum Shortlisted Candidates (0 = unlimited)",
            min_value=0,
            max_value=500,
            value=int(st.session_state.get("max_shortlist", 0)),
            step=1,
        )

    # Action Buttons
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        extract_clicked = st.button(
            "✨ Extract Skills with AI",
            type="primary",
            width="stretch",
            disabled=not groq_cfg["configured"],
        )
    with b2:
        save_clicked = st.button("💾 Save Job Configuration", width="stretch")
    with b3:
        clear_clicked = st.button("🧹 Clear Job Description", width="stretch")
    with b4:
        continue_clicked = st.button("➡️ Continue to Analysis", width="stretch")

    if not groq_cfg["configured"]:
        st.warning(
            "Groq API key is not configured. Live AI skill extraction is disabled. "
            "You can still configure approved skills manually below or add GROQ_API_KEY in .env / Streamlit Secrets."
        )

    if clear_clicked:
        st.session_state["job_title"] = ""
        st.session_state["job_description"] = ""
        st.session_state["extracted_must_have"] = []
        st.session_state["extracted_nice_to_have"] = []
        st.session_state["approved_must_have"] = []
        st.session_state["approved_nice_to_have"] = []
        st.session_state["extraction_warning"] = ""
        invalidate_if_stale(st.session_state)
        persist_current_state(st.session_state)
        st.rerun()

    if save_clicked or extract_clicked or continue_clicked:
        st.session_state["job_title"] = job_title_input.strip()
        st.session_state["job_description"] = jd_input.strip()
        st.session_state["min_experience"] = float(min_exp_input)
        st.session_state["degree_requirement"] = deg_input
        st.session_state["score_threshold"] = float(threshold_input)
        st.session_state["max_shortlist"] = int(max_shortlist_input)
        invalidate_if_stale(st.session_state)
        persist_current_state(st.session_state)

    if save_clicked:
        st.success("Job configuration saved.")

    if extract_clicked:
        if not jd_input.strip():
            st.warning("Please enter a job description before extracting skills.")
        else:
            with st.spinner("Extracting structured skills via Groq..."):
                try:
                    client = GroqClient(model=st.session_state.get("groq_model"))
                    res = extract_skills_from_jd(client, job_title_input, jd_input)
                    st.session_state["extracted_must_have"] = res.must_have_skills
                    st.session_state["extracted_nice_to_have"] = res.nice_to_have_skills
                    st.session_state["approved_must_have"] = list(res.must_have_skills)
                    st.session_state["approved_nice_to_have"] = list(res.nice_to_have_skills)
                    st.session_state["extraction_warning"] = res.warning_message
                    if res.job_title and not st.session_state["job_title"]:
                        st.session_state["job_title"] = res.job_title
                    invalidate_if_stale(st.session_state)
                    persist_current_state(st.session_state)
                    if res.has_clear_skills:
                        st.success(
                            f"Extracted {len(res.must_have_skills)} must-have and "
                            f"{len(res.nice_to_have_skills)} nice-to-have skills."
                        )
                except GroqClientError as exc:
                    st.error(f"Skill extraction failed: {exc}")

    if st.session_state.get("extraction_warning"):
        st.warning(st.session_state["extraction_warning"])

    # Display & Recruiter Review/Edit of Extracted Skills
    st.markdown("---")
    st.markdown("#### Review & Approve Extracted Skills")
    st.caption(
        "Review AI-extracted skills or enter comma-separated requirements manually before running candidate scoring."
    )

    col_m, col_n = st.columns(2)
    with col_m:
        st.markdown("**Must-Have Skills (50 pts)**")
        render_skill_tags(st.session_state.get("approved_must_have", []), variant="must", empty_text="No must-have skills approved yet.")
        must_text = st.text_area(
            "Edit Must-Have Skills (comma-separated)",
            value=", ".join(st.session_state.get("approved_must_have", [])),
            height=90,
            key="must_have_editor",
        )
    with col_n:
        st.markdown("**Nice-to-Have Skills (15 pts)**")
        render_skill_tags(st.session_state.get("approved_nice_to_have", []), variant="nice", empty_text="No nice-to-have skills specified (rubric scales remaining 85 pts to 100).")
        nice_text = st.text_area(
            "Edit Nice-to-Have Skills (comma-separated)",
            value=", ".join(st.session_state.get("approved_nice_to_have", [])),
            height=90,
            key="nice_to_have_editor",
        )

    if st.button("✅ Apply Skill Edits"):
        parsed_must = _parse_skill_editor(must_text)
        must_lower = {s.lower() for s in parsed_must}
        parsed_nice = [s for s in _parse_skill_editor(nice_text) if s.lower() not in must_lower]
        st.session_state["approved_must_have"] = parsed_must
        st.session_state["approved_nice_to_have"] = parsed_nice
        if parsed_must or parsed_nice:
            st.session_state["extraction_warning"] = ""
        invalidate_if_stale(st.session_state)
        persist_current_state(st.session_state)
        st.success("Approved skills updated.")
        st.rerun()

    # Live Hard Filter Preview (uses current widget values so changes preview immediately)
    df = st.session_state.get("candidates_df")
    if df is not None and not df.empty:
        f_res = apply_hard_filters(
            df,
            min_experience=float(min_exp_input),
            degree_requirement=str(deg_input),
        )
        st.session_state["filter_result"] = f_res
        st.markdown("---")
        st.markdown("#### Deterministic Hard Filter Preview (Pandas)")
        p1, p2, p3 = st.columns(3)
        p1.metric("Total Candidates", f_res.total_count)
        p2.metric("Eligible Candidates", f_res.eligible_count)
        p3.metric("Excluded Candidates", f_res.excluded_count)

        if f_res.eligible_count == 0:
            st.warning("No candidates match the current minimum experience and degree filters. Adjust filters before running AI analysis.")
        elif f_res.exclusion_records:
            with st.expander(f"View {f_res.excluded_count} Excluded Candidates & Reasons"):
                st.dataframe(f_res.exclusion_records, width="stretch", hide_index=True)

    if continue_clicked:
        st.session_state["current_page"] = "AI Analysis"
        st.rerun()
