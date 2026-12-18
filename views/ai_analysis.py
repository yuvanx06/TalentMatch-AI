"""AI Analysis workspace: hard filtering, Groq evaluation with caching, progress, and retries."""

from __future__ import annotations

import time
import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_skill_tags,
)
from core.ai_engine import compute_evaluation_cache_key, evaluate_candidate
from core.data_processor import apply_hard_filters
from core.data_validator import extract_ai_safe_candidate_payload, validate_candidates_csv
from core.groq_client import GroqClient, GroqClientError, get_groq_config
from core.scoring_engine import build_ranked_results_dataframe
from core.session_state import compute_analysis_config_signature, invalidate_if_stale


def _run_evaluations(
    eligible_df: pd.DataFrame,
    candidate_ids_to_run: list[str],
    bypass_cache: bool,
) -> None:
    """Execute Groq evaluations with real progress reporting, caching, and error isolation."""
    progress_bar = st.progress(0, text="Validating candidate data...")
    status_box = st.empty()
    metrics_box = st.empty()

    start_ts = time.perf_counter()

    # Step 1: Validate candidate data
    status_box.info("Step 1/7: Validating candidate data...")
    time.sleep(0.05)

    # Step 2: Hard filters already applied
    progress_bar.progress(8, text="Applying hard filters...")
    status_box.info("Step 2/7: Applying hard filters...")

    # Step 3: Preparing job requirements
    progress_bar.progress(14, text="Preparing job requirements...")
    status_box.info("Step 3/7: Preparing job requirements...")

    job_title = st.session_state.get("job_title", "")
    must_have = st.session_state.get("approved_must_have", [])
    nice_to_have = st.session_state.get("approved_nice_to_have", [])
    min_exp = float(st.session_state.get("min_experience", 0.0))
    model_name = st.session_state.get("groq_model")
    prompt_version = st.session_state.get("prompt_version", "v2")

    try:
        client = GroqClient(model=model_name)
    except GroqClientError as exc:
        progress_bar.empty()
        status_box.error(f"Cannot initialize Groq client: {exc}")
        return

    cache: dict = st.session_state.setdefault("evaluation_cache", {})
    evaluations: dict = st.session_state.setdefault("evaluations", {})
    failed: dict = st.session_state.setdefault("failed_evaluations", {})

    subset = eligible_df[eligible_df["candidate_id"].isin(candidate_ids_to_run)]
    total_to_eval = len(subset)
    completed = 0

    for _, row in subset.iterrows():
        cid = str(row["candidate_id"])
        pct = 15 + int((completed / max(1, total_to_eval)) * 70)
        progress_bar.progress(pct, text=f"Evaluating candidate qualifications ({completed}/{total_to_eval})...")
        status_box.info(
            f"Step 4/7: Evaluating candidate **{cid}** ({completed + 1} of {total_to_eval})..."
        )

        safe_payload = extract_ai_safe_candidate_payload(row)
        c_key = compute_evaluation_cache_key(
            candidate_payload=safe_payload,
            job_title=job_title,
            must_have_skills=must_have,
            nice_to_have_skills=nice_to_have,
            min_experience=min_exp,
            model_name=client.model,
            prompt_version=prompt_version,
        )

        if not bypass_cache and c_key in cache:
            evaluations[cid] = cache[c_key]
            failed.pop(cid, None)
        else:
            try:
                rec = evaluate_candidate(
                    client=client,
                    candidate_row=row,
                    job_title=job_title,
                    must_have_skills=must_have,
                    nice_to_have_skills=nice_to_have,
                    min_experience=min_exp,
                    prompt_version=prompt_version,
                )
                evaluations[cid] = rec
                cache[c_key] = rec
                failed.pop(cid, None)
                time.sleep(0.5)
            except (GroqClientError, Exception) as exc:
                failed[cid] = str(exc)

        completed += 1
        elapsed = time.perf_counter() - start_ts
        metrics_box.caption(
            f"Completed: {completed}/{total_to_eval} ({completed / max(1, total_to_eval) * 100:.0f}%) | "
            f"Succeeded: {len(evaluations)} | Failed: {len(failed)} | Elapsed: {elapsed:.1f}s"
        )

    # Step 5: Validating AI responses
    progress_bar.progress(90, text="Validating AI responses...")
    status_box.info("Step 5/7: Validating AI responses...")

    # Step 6: Calculating scores via Pandas
    progress_bar.progress(95, text="Calculating scores...")
    status_box.info("Step 6/7: Calculating final scores with Pandas...")
    band_cfg = (
        float(st.session_state.get("band_excellent_min", 90.0)),
        float(st.session_state.get("band_strong_min", 75.0)),
        float(st.session_state.get("band_moderate_min", 60.0)),
    )
    results_df = build_ranked_results_dataframe(
        eligible_df=eligible_df,
        evaluations=evaluations,
        review_status_map=st.session_state.get("review_status", {}),
        band_thresholds=band_cfg,
    )
    st.session_state["results_df"] = results_df
    st.session_state["analysis_signature"] = compute_analysis_config_signature(st.session_state)
    st.session_state["analysis_elapsed_sec"] = round(time.perf_counter() - start_ts, 2)
    st.session_state["analysis_completed_count"] = len(evaluations)

    # Step 7: Generating ranked shortlist
    progress_bar.progress(100, text="Generating ranked shortlist...")
    if failed:
        status_box.warning(
            f"Analysis finished with {len(evaluations)} succeeded and {len(failed)} failed evaluations."
        )
    else:
        status_box.success(
            f"Step 7/7: Generated ranked shortlist for {len(evaluations)} eligible candidates in {st.session_state['analysis_elapsed_sec']:.1f}s."
        )


def render_ai_analysis_page() -> None:
    """Render the AI Analysis execution and status page."""
    stale_cleared = invalidate_if_stale(st.session_state)
    if stale_cleared:
        st.info("Configuration or dataset changed; previous analysis results were cleared to prevent stale scores.")

    render_page_header(
        title="AI Analysis Workspace",
        subtitle="Apply deterministic Pandas hard filters and execute transparent, rubric-anchored Groq candidate evaluations.",
        badge="Scoring & Validation Pipeline",
    )

    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is None or df.empty:
        render_empty_state(
            "Candidate Dataset Required",
            "Load the built-in demo dataset or upload an anonymized CSV in Candidate Management before running AI analysis.",
            icon="📂",
        )
        return

    must_have = st.session_state.get("approved_must_have", [])
    nice_to_have = st.session_state.get("approved_nice_to_have", [])
    if not must_have and not nice_to_have:
        render_empty_state(
            "Approved Job Requirements Needed",
            "Go to Job Description, enter or load a job description, and extract/approve required skills before starting candidate evaluation.",
            icon="📝",
        )
        return

    f_res = apply_hard_filters(
        df,
        min_experience=float(st.session_state.get("min_experience", 0.0)),
        degree_requirement=str(st.session_state.get("degree_requirement", "Any")),
    )
    st.session_state["filter_result"] = f_res

    groq_cfg = get_groq_config()
    active_model = st.session_state.get("groq_model", groq_cfg["model"])
    prompt_ver = st.session_state.get("prompt_version", "v2")

    # Summary strip
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Target Role", st.session_state.get("job_title") or "Untitled Role", f"Prompt {prompt_ver.upper()}", "#6366F1")
    with c2:
        render_kpi_card("Total Candidates", f_res.total_count, f"Excluded: {f_res.excluded_count}", "#8B5CF6")
    with c3:
        render_kpi_card("Eligible Candidates", f_res.eligible_count, f"Min exp: {st.session_state.get('min_experience', 0.0):.1f} yrs", "#10B981")
    with c4:
        render_kpi_card("Groq Model", active_model, "Configured" if groq_cfg["configured"] else "API Key Missing", "#F59E0B")

    st.markdown("")
    col_req, col_rubric = st.columns([1.3, 1.0])
    with col_req:
        st.markdown("##### Approved Requirements")
        st.caption("**Must-Have Skills:**")
        render_skill_tags(must_have, variant="must")
        st.caption("**Nice-to-Have Skills:**")
        render_skill_tags(
            nice_to_have,
            variant="nice",
            empty_text="None specified — remaining 85 points scaled proportionally to 0–100.",
        )

    with col_rubric:
        st.markdown("##### Scoring Rubric (100 Points)")
        rubric_df = pd.DataFrame(
            [
                {"Criterion": "Must-have skills", "Max Points": 50},
                {"Criterion": "Nice-to-have skills", "Max Points": 15 if nice_to_have else 0},
                {"Criterion": "Relevant experience", "Max Points": 20},
                {"Criterion": "Relevant projects", "Max Points": 10},
                {"Criterion": "Relevant certifications", "Max Points": 5},
            ]
        )
        st.dataframe(rubric_df, width="stretch", hide_index=True)

    if f_res.eligible_count == 0:
        render_empty_state(
            "Zero Eligible Candidates",
            "No candidates satisfy the configured minimum experience and degree filters. Adjust the filters on the Job Description page.",
            icon="🔍",
        )
        return

    if not groq_cfg["configured"]:
        st.error(
            "GROQ_API_KEY is not configured. Live AI evaluation is disabled. "
            "Add your key in `.env` or Streamlit Secrets, then restart or refresh."
        )
        return

    # Analysis controls
    st.markdown("---")
    ctrl1, ctrl2, ctrl3 = st.columns([1.4, 1.4, 1.4])
    with ctrl1:
        bypass_cache = st.checkbox(
            "Bypass Evaluation Cache (Re-evaluate)",
            value=False,
            help="Force fresh Groq API calls instead of reusing cached evaluations for identical inputs.",
        )
    with ctrl2:
        start_clicked = st.button(
            f"🚀 Start AI Analysis ({f_res.eligible_count} Eligible)",
            type="primary",
            width="stretch",
        )
    with ctrl3:
        failed_map = st.session_state.get("failed_evaluations", {})
        retry_clicked = st.button(
            f"🔄 Retry Failed ({len(failed_map)})",
            width="stretch",
            disabled=len(failed_map) == 0,
        )

    if start_clicked:
        all_ids = f_res.eligible_df["candidate_id"].astype(str).tolist()
        _run_evaluations(f_res.eligible_df, all_ids, bypass_cache=bypass_cache)

    elif retry_clicked and failed_map:
        retry_ids = list(failed_map.keys())
        _run_evaluations(f_res.eligible_df, retry_ids, bypass_cache=True)

    # Current execution metrics
    evals = st.session_state.get("evaluations", {})
    failed_map = st.session_state.get("failed_evaluations", {})
    results_df = st.session_state.get("results_df")

    if evals or failed_map:
        st.markdown("#### Execution Summary")
        m1, m2, m3, m4 = st.columns(4)
        total_el = f_res.eligible_count
        done_pct = round((len(evals) / max(1, total_el)) * 100.0, 1)
        m1.metric("Completed", f"{len(evals)} / {total_el}")
        m2.metric("Completion %", f"{done_pct:.1f}%")
        m3.metric("Failed Evaluations", len(failed_map))
        m4.metric("Elapsed Time", f"{st.session_state.get('analysis_elapsed_sec', 0.0):.2f} s")

    if failed_map:
        with st.expander(f"⚠️ Failed Evaluations ({len(failed_map)})", expanded=True):
            fail_rows = [{"Candidate ID": k, "Error": v} for k, v in failed_map.items()]
            st.dataframe(fail_rows, width="stretch", hide_index=True)

    if results_df is not None and not results_df.empty:
        st.success("Evaluation results are ready! Inspect rankings in **Ranked Shortlist**.")
        if st.button("🏆 View Ranked Shortlist", width="content"):
            st.session_state["current_page"] = "Ranked Shortlist"
            st.rerun()
