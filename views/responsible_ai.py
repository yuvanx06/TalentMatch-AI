"""Page 8 — Responsible AI Transparency, Safeguards & Consistency Governance."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_human_oversight_banner,
    render_page_header,
    render_status_pill,
)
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
    """Render the Responsible AI governance, safeguards, and live consistency workspace."""
    render_page_header(
        title="Responsible AI & Governance",
        subtitle="Audit privacy minimization, rubric fairness safeguards, validation controls, empirical test evidence, and live score repeatability.",
        badge="AI Transparency & Compliance",
    )

    render_human_oversight_banner()

    # Governance Pillars
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### 1. Data Privacy & Prohibited Attributes")
        st.markdown(
            f"""
            - **Permitted AI Fields:** Strictly `{", ".join(AI_ALLOWED_COLUMNS)}` (`candidate_id` and `degree` are omitted from AI prompts).
            - **Prohibited Personal Attributes:** CSV uploads containing `name`, `age`, `gender`, `sex`, `photo`, `race`, `ethnicity`, `religion`, `marital_status`, `disability`, `phone`, `email`, `address`, or embedded PII patterns are rejected immediately.
            - **No Credential Storage:** `GROQ_API_KEY` is never persisted in SQLite, session JSON exports, or application logs.
            """
        )
        with st.expander("View Full Blocked Personal-Attribute Column List"):
            st.code(", ".join(PROHIBITED_ATTRIBUTE_BASES))

    with col2:
        st.markdown("### 2. Scoring Methodology, Validation & Injection Defense")
        st.markdown(
            """
            - **100-Point Transparent Rubric:** Must-Have (`50`), Nice-to-Have (`15`), Experience (`20`), Projects (`10`), Certifications (`5`). Totals are computed locally via Pandas, never trusted from the LLM.
            - **Degree Isolation:** Academic degree is used solely for the configured Pandas hard filter and excluded from Groq scoring prompts.
            - **Prompt Injection Boundary:** Job descriptions and candidate fields are wrapped in XML tags (`<job_requirements>`, `<candidate_profile>`) and explicitly marked as untrusted data.
            - **Strict Schema Validation:** Pydantic enforces integer types, range limits, approved skill reconciliation, and 2-line justifications (with 1 bounded corrective retry, never silent clamping).
            """
        )

    st.markdown("---")
    st.markdown("### 3. Recorded Test & Verification Evidence")
    st.caption(
        "Empirical results recorded in `test-log.md` and `AI_ANALYSIS_OPTIMIZATION_REPORT.md` — clearly separating "
        "automated unit/mocked tests from live Groq API runs. These checks do not guarantee absence of bias."
    )

    evidence_rows = [
        {
            "Verification": "Automated Regression & Persistence Suite",
            "Type": "Automated Unit + Mocked Integration",
            "Observed Outcome": "41 / 41 passed (5.21s) covering CSV privacy rejections, hard filters, mocked Groq 401/429/JSON errors, corrective retry, pause/resume, and SQLite workspace isolation.",
        },
        {
            "Verification": "Full-Scale Live Benchmark (Python Developer JD)",
            "Type": "Live Groq API (openai/gpt-oss-20b)",
            "Observed Outcome": "52 / 52 eligible candidates evaluated (0 failed, 0 rate-limit errors, 540.68s, 65,088 tokens, 1 cache hit on CAN-059/CAN-060).",
        },
        {
            "Verification": "Prompt V1 vs. V2 Repeatability Experiment",
            "Type": "Live Groq API (qwen/qwen3.8-27b, 5 profiles x 2 uncached runs)",
            "Observed Outcome": "Mean absolute difference 0.0 on both V1 and V2 at temperature=0.0; V2 proportional anchoring tightened partial-match calibration (CAN-059/CAN-060: 87.0 -> 77.0).",
        },
        {
            "Verification": "Controlled Identical Pair (CAN-059 vs. CAN-060)",
            "Type": "Live Groq API (Uncached)",
            "Observed Outcome": "77.0 vs. 77.0 (diff = 0.0 <= 5.0 tolerance) on qwen/qwen3.8-27b; note that normal batch evaluation reuses cache for identical qualifications, which is efficiency caching, not independent stability proof.",
        },
        {
            "Verification": "Browser Refresh & Restart Recovery",
            "Type": "Automated AppTest + Manual Verification",
            "Observed Outcome": "Verified AppTest restoration of 60 candidates, JD, evaluations, shortlist & analytics with 0 Groq calls; interactive Chrome DevTools visual clicking unavailable in this environment.",
        },
    ]
    st.dataframe(evidence_rows, width="stretch", hide_index=True)

    with st.expander("Known Model Limitations & Unresolved Risks", expanded=False):
        st.markdown(
            """
            - **Not Guaranteed Bias-Free:** Passing the 5-point academic stability tolerance or identical-pair check does not prove absence of subtle semantic biases in LLM weights.
            - **Summary Profiles Only:** Short synthetic CSV summaries omit deep portfolio context and cannot replace structured human interviews.
            - **Free-Tier Quota Constraints:** Groq free-tier models impose `8,000 TPM` and `100 RPD` limits; large batches require rate-limit pacing or quota resets.
            - **Human Decision Authority:** TalentMatch AI never issues automated hire/reject decisions.
            """
        )

    st.markdown("---")
    st.markdown("### 4. Live Payload Privacy Inspection")
    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is not None and not df.empty:
        sample_cid = st.selectbox(
            "Inspect Exact Allowlisted AI Payload for Candidate",
            options=df["candidate_id"].tolist(),
            key="rai_payload_inspect_cid",
        )
        row = df.loc[df["candidate_id"] == sample_cid].iloc[0]
        audit = verify_ai_payload_privacy(row)
        a1, a2 = st.columns(2)
        with a1:
            render_status_pill(f"Allowed Fields: {', '.join(audit['sent_fields'])}", tone="success")
            st.info(f"Excluded Local-Only Fields: {', '.join(audit['excluded_fields'])}")
        with a2:
            st.json(audit["payload_preview"])
    else:
        st.info("Load a candidate dataset to inspect the exact allowlisted payload sent to Groq.")

    st.markdown("---")
    st.markdown("### 5. Live Uncached Score Consistency & Identical-Pair Tests")
    st.caption(
        f"Stability tests explicitly bypass the evaluation cache (tolerance <= {STABILITY_TOLERANCE_POINTS:.1f} pts). "
        "Identical-profile batch cache hits are never presented as stability evidence."
    )

    groq_cfg = get_groq_config()
    must_have = st.session_state.get("approved_must_have", [])
    nice_to_have = st.session_state.get("approved_nice_to_have", [])
    has_reqs = bool(must_have or nice_to_have)

    if df is None or df.empty or not has_reqs:
        st.warning("Load a candidate dataset and approve job requirements to run live uncached consistency tests.")
        return

    if not groq_cfg["configured"]:
        st.warning("Configure GROQ_API_KEY to execute live consistency tests against Groq.")
        return

    t_col1, t_col2 = st.columns(2)
    with t_col1:
        st.markdown("#### Single-Candidate Repeatability Test (Uncached)")
        test_cid = st.selectbox("Select Candidate", options=df["candidate_id"].tolist(), key="rai_stab_cid")
        if st.button("🔁 Run Stability Test (2x Uncached Calls)", width="stretch"):
            with st.spinner(f"Evaluating {test_cid} twice bypassing cache..."):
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
            m1, m2, m3 = st.columns(3)
            m1.metric("Run 1", f"{stab_res.score_run_1:.1f}")
            m2.metric("Run 2", f"{stab_res.score_run_2:.1f}")
            m3.metric("Abs Diff", f"{stab_res.abs_difference:.1f} pts")
            if stab_res.within_tolerance:
                render_status_pill(f"Within tolerance (<= {stab_res.tolerance:.1f} pts)", tone="success")
            else:
                render_status_pill(f"Exceeded tolerance (> {stab_res.tolerance:.1f} pts)", tone="warning")

    with t_col2:
        st.markdown("#### Controlled Identical-Qualification Pair Test (Uncached)")
        pair = find_identical_qualification_pair(df)
        if pair is None:
            st.info("No identical-qualification pair detected in the active dataset.")
        else:
            row1, row2 = pair
            st.caption(
                f"Detected pair: **{row1['candidate_id']}** & **{row2['candidate_id']}** "
                "(identical degree, experience, skills, projects, certifications)."
            )
            if st.button("⚖ Evaluate Identical Pair (Uncached)", width="stretch"):
                with st.spinner(f"Evaluating {row1['candidate_id']} and {row2['candidate_id']} independently..."):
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
                p1, p2, p3 = st.columns(3)
                p1.metric(pair_res.candidate_id_1, f"{pair_res.score_1:.1f}")
                p2.metric(pair_res.candidate_id_2, f"{pair_res.score_2:.1f}")
                p3.metric("Abs Diff", f"{pair_res.abs_difference:.1f} pts")
                if pair_res.within_tolerance:
                    render_status_pill(f"Consistent (<= {pair_res.tolerance:.1f} pts)", tone="success")
                else:
                    render_status_pill(f"Diverged (> {pair_res.tolerance:.1f} pts)", tone="warning")
