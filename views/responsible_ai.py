"""Responsible AI page: privacy safeguards, fairness guardrails, stability & identical-pair tests."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import render_human_oversight_banner, render_page_header
from core.data_validator import AI_ALLOWED_COLUMNS, PROHIBITED_ATTRIBUTE_BASES
from core.groq_client import GroqClient, GroqClientError, get_groq_config
from core.responsible_ai import (
    STABILITY_TOLERANCE_POINTS,
    find_identical_qualification_pair,
    run_identical_pair_test,
    run_stability_test,
    verify_ai_payload_privacy,
)


def render_responsible_ai_page() -> None:
    """Render the Responsible AI governance and live verification workspace."""
    render_page_header(
        title="Responsible AI & Governance",
        subtitle="Audit privacy minimization, rubric fairness safeguards, score stability, and identical-profile consistency.",
        badge="Critical Compliance Module",
    )

    render_human_oversight_banner()

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### 1. Privacy Protection")
        st.markdown(
            f"""
            - **Anonymous Identifiers Only:** Candidate rows must use anonymous `candidate_id` values (`CAN-001`).
            - **Prohibited Column Rejection:** CSV uploads containing personal-attribute columns (e.g., `name`, `age`, `gender`, `email`, `phone`, `photo`, `race`, `religion`) are immediately rejected rather than silently stripped.
            - **Strict AI Data Minimization:** Only `{", ".join(AI_ALLOWED_COLUMNS)}` are transmitted to Groq. `candidate_id` and `degree` are excluded from scoring prompts.
            - **Safe Logging:** Groq client logs latency, model, and status codes without printing API keys or candidate profiles.
            """
        )
        with st.expander("View Blocked Personal-Attribute Column List"):
            st.code(", ".join(PROHIBITED_ATTRIBUTE_BASES))

    with col2:
        st.markdown("### 2. Fair Evaluation Guardrails")
        st.markdown(
            """
            - **Evidence-Only Rubric:** Scoring relies solely on documented skills, experience years, projects, and certifications.
            - **Degree Isolation:** Academic degree is used strictly for the explicitly configured Pandas hard filter and omitted from AI scoring prompts.
            - **Uniform Rubric:** Every candidate in an analysis run is evaluated with identical prompt instructions, model, and deterministic `temperature=0.0`.
            - **Anti-Inference & Prompt-Injection Defense:** Prompts treat candidate fields as untrusted data and forbid inferring personal attributes or penalizing unstated evidence as inability.
            """
        )

    st.markdown("---")
    st.markdown("### 3. Live Payload Privacy Inspection")
    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is not None and not df.empty:
        sample_cid = st.selectbox(
            "Inspect Exact AI Payload Sent for Candidate",
            options=df["candidate_id"].tolist(),
            key="rai_payload_inspect_cid",
        )
        row = df.loc[df["candidate_id"] == sample_cid].iloc[0]
        audit = verify_ai_payload_privacy(row)
        a1, a2 = st.columns(2)
        with a1:
            st.success(f"Allowlisted Fields Sent: {', '.join(audit['sent_fields'])}")
            st.info(f"Excluded Local-Only Fields: {', '.join(audit['excluded_fields'])}")
        with a2:
            st.json(audit["payload_preview"])
    else:
        st.info("Load a candidate dataset to inspect the exact allowlisted payload sent to Groq.")

    st.markdown("---")
    st.markdown("### 4. Score Consistency & Identical-Profile Verification")
    st.caption(
        f"Academic stability test criterion: absolute score difference <= {STABILITY_TOLERANCE_POINTS:.1f} points "
        "when evaluating identical inputs twice (cache bypassed). Passing this threshold is a project-defined stability check, not proof of absence of bias."
    )

    groq_cfg = get_groq_config()
    must_have = st.session_state.get("approved_must_have", [])
    nice_to_have = st.session_state.get("approved_nice_to_have", [])
    has_reqs = bool(must_have or nice_to_have)

    if df is None or df.empty or not has_reqs:
        st.warning(
            "Load a candidate dataset and approve job requirements on the Job Description page to run live stability and identical-pair tests."
        )
        return

    if not groq_cfg["configured"]:
        st.warning("Configure GROQ_API_KEY to execute live consistency tests against Groq.")
        return

    t_col1, t_col2 = st.columns(2)

    with t_col1:
        st.markdown("#### Single-Candidate Repeatability Test")
        test_cid = st.selectbox("Candidate for Repeatability Test", options=df["candidate_id"].tolist(), key="rai_stab_cid")
        if st.button("🔁 Run Stability Test (2x Uncached Calls)", width="stretch"):
            with st.spinner(f"Evaluating {test_cid} twice without cache..."):
                try:
                    client = GroqClient(model=st.session_state.get("groq_model"))
                    cand_row = df.loc[df["candidate_id"] == test_cid].iloc[0]
                    stab = run_stability_test(
                        client=client,
                        candidate_row=cand_row,
                        job_title=st.session_state.get("job_title", ""),
                        must_have_skills=must_have,
                        nice_to_have_skills=nice_to_have,
                        min_experience=float(st.session_state.get("min_experience", 0.0)),
                        prompt_version=st.session_state.get("prompt_version", "v2"),
                    )
                    st.session_state["stability_test_result"] = stab
                except GroqClientError as exc:
                    st.error(f"Stability test failed: {exc}")

        stab_res = st.session_state.get("stability_test_result")
        if stab_res is not None:
            st.metric("Score Run 1", f"{stab_res.score_run_1:.1f}")
            st.metric("Score Run 2", f"{stab_res.score_run_2:.1f}")
            st.metric("Absolute Difference", f"{stab_res.abs_difference:.1f} pts")
            if stab_res.within_tolerance:
                st.success(f"Within tolerance (<= {stab_res.tolerance:.1f} pts).")
            else:
                st.warning(f"Exceeded tolerance (> {stab_res.tolerance:.1f} pts).")

    with t_col2:
        st.markdown("#### Controlled Identical-Qualification Pair Test")
        pair = find_identical_qualification_pair(df)
        if pair is None:
            st.info("No identical-qualification candidate pair detected in the active dataset.")
        else:
            row1, row2 = pair
            st.caption(
                f"Detected controlled pair: **{row1['candidate_id']}** and **{row2['candidate_id']}** "
                "(identical degree, experience, skills, projects, certifications)."
            )
            if st.button("⚖️ Evaluate Identical Pair", width="stretch"):
                with st.spinner(f"Evaluating {row1['candidate_id']} and {row2['candidate_id']}..."):
                    try:
                        client = GroqClient(model=st.session_state.get("groq_model"))
                        pair_res = run_identical_pair_test(
                            client=client,
                            row_1=row1,
                            row_2=row2,
                            job_title=st.session_state.get("job_title", ""),
                            must_have_skills=must_have,
                            nice_to_have_skills=nice_to_have,
                            min_experience=float(st.session_state.get("min_experience", 0.0)),
                            prompt_version=st.session_state.get("prompt_version", "v2"),
                        )
                        st.session_state["identical_pair_result"] = pair_res
                    except GroqClientError as exc:
                        st.error(f"Identical pair test failed: {exc}")

            pair_res = st.session_state.get("identical_pair_result")
            if pair_res is not None:
                st.metric(f"{pair_res.candidate_id_1} Score", f"{pair_res.score_1:.1f}")
                st.metric(f"{pair_res.candidate_id_2} Score", f"{pair_res.score_2:.1f}")
                st.metric("Absolute Difference", f"{pair_res.abs_difference:.1f} pts")
                if pair_res.within_tolerance:
                    st.success(f"Consistent within tolerance (<= {pair_res.tolerance:.1f} pts).")
                else:
                    st.warning(f"Diverged beyond tolerance (> {pair_res.tolerance:.1f} pts).")
