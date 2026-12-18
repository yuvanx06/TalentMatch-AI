"""AI Analysis workspace: quota-aware Groq evaluation, checkpointing, pause/resume, and retries."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_skill_tags,
)
from core.data_processor import apply_hard_filters
from core.evaluation_runner import execute_evaluation_queue, get_pending_candidate_ids
from core.groq_client import GroqClient, GroqClientError, get_groq_config
from core.persistence import (
    PersistenceStore,
    export_session_json,
    import_session_json,
    restore_workspace_into_state,
    sanitize_workspace_id,
)
from core.session_state import (
    invalidate_analysis_results,
    invalidate_if_stale,
    persist_current_state,
)

STATUS_LABELS = {
    "idle": "Ready to evaluate",
    "preparing": "Preparing analysis",
    "evaluating": "Evaluating candidates",
    "waiting_quota": "Waiting for API quota",
    "paused": "Analysis paused",
    "completed": "Analysis completed",
    "partial": "Analysis partially completed",
    "failed": "Evaluation failed",
}


def _run_batch(eligible_df: pd.DataFrame, candidate_ids: list[str], bypass_cache: bool) -> None:
    """Execute evaluation queue with real-time Streamlit progress and quota updates."""
    progress_bar = st.progress(0, text="Preparing analysis...")
    status_box = st.empty()
    telemetry_box = st.empty()

    model_name = st.session_state.get("groq_model")
    try:
        client = GroqClient(model=model_name)
    except GroqClientError as exc:
        progress_bar.empty()
        status_box.error(f"Cannot initialize Groq client: {exc}")
        return

    def _on_progress(info: dict) -> None:
        batch_done = info["batch_done"]
        batch_total = max(1, info["batch_total"])
        pct = min(99, int((batch_done / batch_total) * 100))
        label = STATUS_LABELS.get(info["status"], "Evaluating candidates")
        progress_bar.progress(pct, text=f"{label}: {info['status_message']}")

        if info["status"] == "waiting_quota":
            status_box.warning(f"⏳ **{label}:** {info['status_message']}")
        else:
            status_box.info(f"⚙️ **{label}:** {info['status_message']}")

        eta_str = f" | ETA: ~{info['eta_sec']:.0f}s" if info.get("eta_sec") is not None else ""
        snap = info.get("snapshot")
        quota_str = ""
        if snap and snap.limit_requests is not None:
            quota_str = (
                f" | Quota: {snap.remaining_requests}/{snap.limit_requests} reqs, "
                f"{snap.remaining_tokens or '?'}/{snap.limit_tokens or '?'} TPM"
            )
        telemetry_box.caption(
            f"Progress: {batch_done}/{info['batch_total']} | "
            f"Succeeded: {info['succeeded']}/{info['total_eligible']} | "
            f"Failed: {info['failed']} | Pending: {info['pending']} | "
            f"Cache Hits: {info['cache_hits']} | Elapsed: {info['elapsed_sec']:.1f}s{eta_str}{quota_str}"
        )

    summary = execute_evaluation_queue(
        state=st.session_state,
        client=client,
        eligible_df=eligible_df,
        candidate_ids_to_run=candidate_ids,
        bypass_cache=bypass_cache,
        progress_callback=_on_progress,
    )

    progress_bar.progress(
        100 if summary.status == "completed" else max(5, int((summary.succeeded / max(1, summary.total_eligible)) * 100)),
        text=STATUS_LABELS.get(summary.status, summary.status),
    )

    if summary.status == "completed":
        status_box.success(f"✅ {summary.status_message}")
    elif summary.status in ("partial", "paused"):
        status_box.warning(f"⏸️ {summary.status_message}")
    else:
        status_box.error(f"❌ {summary.status_message}")


def render_ai_analysis_page() -> None:
    """Render the AI Analysis execution, quota telemetry, and resume controls page."""
    stale_cleared = invalidate_if_stale(st.session_state)
    if stale_cleared:
        st.info("Configuration or dataset changed; previous analysis results were cleared to prevent stale scores.")

    render_page_header(
        title="AI Analysis Workspace",
        subtitle="Apply deterministic Pandas hard filters and execute quota-aware, checkpointed Groq candidate evaluations.",
        badge="Scoring & Validation Pipeline",
    )

    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is None or df.empty:
        render_empty_state(
            "Candidate Dataset Required",
            "Load the built-in demo dataset or upload an anonymized CSV in Candidate Management, or restore/import a saved session below.",
            icon="📂",
        )
        _render_session_recovery_panel(eligible_count=0)
        return

    must_have = st.session_state.get("approved_must_have", [])
    nice_to_have = st.session_state.get("approved_nice_to_have", [])
    if not must_have and not nice_to_have:
        render_empty_state(
            "Approved Job Requirements Needed",
            "Go to Job Description, enter or load a job description, and extract/approve required skills before starting candidate evaluation.",
            icon="📝",
        )
        _render_session_recovery_panel(eligible_count=0)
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

    # Summary KPIs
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

    evals = st.session_state.get("evaluations", {})
    failed_map = st.session_state.get("failed_evaluations", {})
    pending_ids = get_pending_candidate_ids(f_res.eligible_df, evals)
    unfailed_pending_ids = [cid for cid in pending_ids if cid not in failed_map]

    # Action controls
    st.markdown("---")
    bypass_cache = st.checkbox(
        "Bypass Evaluation Cache (Force Re-evaluate All)",
        value=False,
        help="Force fresh Groq API calls instead of reusing cached evaluations for identical inputs.",
    )

    b1, b2, b3, b4 = st.columns(4)
    with b1:
        start_clicked = st.button(
            f"🚀 Start Analysis ({f_res.eligible_count})",
            type="primary",
            width="stretch",
        )
    with b2:
        resume_clicked = st.button(
            f"▶️ Resume Pending ({len(pending_ids)})",
            width="stretch",
            disabled=len(pending_ids) == 0,
        )
    with b3:
        retry_clicked = st.button(
            f"🔄 Retry Failed ({len(failed_map)})",
            width="stretch",
            disabled=len(failed_map) == 0,
        )
    with b4:
        pause_clicked = st.button(
            "⏸️ Pause Analysis",
            width="stretch",
            disabled=not st.session_state.get("analysis_in_progress", False),
        )

    if pause_clicked:
        st.session_state["analysis_pause_requested"] = True
        st.session_state["analysis_status"] = "paused"
        st.info("Pause requested; current candidate will finish and checkpoint before stopping.")

    if start_clicked:
        target_ids = (
            f_res.eligible_df["candidate_id"].astype(str).tolist()
            if bypass_cache
            else (pending_ids or f_res.eligible_df["candidate_id"].astype(str).tolist())
        )
        _run_batch(f_res.eligible_df, target_ids, bypass_cache=bypass_cache)
    elif resume_clicked and pending_ids:
        _run_batch(f_res.eligible_df, unfailed_pending_ids or pending_ids, bypass_cache=False)
    elif retry_clicked and failed_map:
        _run_batch(f_res.eligible_df, list(failed_map.keys()), bypass_cache=True)

    # Refresh state after batch run
    evals = st.session_state.get("evaluations", {})
    failed_map = st.session_state.get("failed_evaluations", {})
    pending_ids = get_pending_candidate_ids(f_res.eligible_df, evals)
    results_df = st.session_state.get("results_df")
    curr_status = st.session_state.get("analysis_status", "idle")

    if evals or failed_map or curr_status != "idle":
        st.markdown("#### Execution Summary & Quota Status")
        st.caption(
            f"**State:** {STATUS_LABELS.get(curr_status, curr_status)} — "
            f"{st.session_state.get('analysis_status_message', 'Ready')}"
        )

        m1, m2, m3, m4, m5, m6 = st.columns(6)
        total_el = f_res.eligible_count
        success_rate = round((len(evals) / max(1, total_el)) * 100.0, 1)
        m1.metric("Eligible", total_el)
        m2.metric("Evaluated", f"{len(evals)} ({success_rate:.0f}%)")
        m3.metric("Failed", len(failed_map))
        m4.metric("Pending", max(0, len(pending_ids) - len(failed_map)))
        m5.metric("Cache Hits", int(st.session_state.get("analysis_cache_hits", 0)))
        m6.metric("Elapsed", f"{st.session_state.get('analysis_elapsed_sec', 0.0):.1f} s")

        snap = st.session_state.get("rate_limit_snapshot")
        if snap is not None and snap.total_requests > 0:
            req_txt = f"{snap.remaining_requests}/{snap.limit_requests}" if snap.limit_requests is not None else "N/A"
            tok_txt = f"{snap.remaining_tokens}/{snap.limit_tokens}" if snap.limit_tokens is not None else "N/A"
            st.info(
                f"**API Telemetry:** Requests Sent: `{snap.total_requests}` | "
                f"Total Tokens Used: `{snap.total_tokens}` | "
                f"Remaining Daily Requests (RPD): `{req_txt}` (resets in `{snap.reset_requests_raw or 'N/A'}`) | "
                f"Remaining TPM: `{tok_txt}`"
            )

    if failed_map:
        with st.expander(f"⚠️ Failed Evaluations ({len(failed_map)}) — Excluded from Ranking (Not Zero-Scored)", expanded=True):
            fail_rows = [{"Candidate ID": k, "Reason": v} for k, v in failed_map.items()]
            st.dataframe(fail_rows, width="stretch", hide_index=True)

    if results_df is not None and not results_df.empty:
        if len(results_df) < f_res.eligible_count:
            st.warning(
                f"Partial results ready: {len(results_df)} of {f_res.eligible_count} eligible candidates evaluated so far."
            )
        else:
            st.success(f"All {len(results_df)} eligible candidates evaluated and ranked.")

        a1, a2 = st.columns(2)
        with a1:
            if st.button("🏆 View Successful Results in Ranked Shortlist", width="stretch"):
                st.session_state["current_page"] = "Ranked Shortlist"
                st.rerun()
        with a2:
            export_csv = (
                results_df.drop(columns=["matched_skills", "missing_skills", "strengths", "qualification_gaps"], errors="ignore")
                .to_csv(index=False)
                .encode("utf-8")
            )
            st.download_button(
                "⬇️ Export Successful Results (CSV)",
                data=export_csv,
                file_name="talentmatch_evaluated_results.csv",
                mime="text/csv",
                width="stretch",
            )

    _render_session_recovery_panel(eligible_count=f_res.eligible_count)


def _render_session_recovery_panel(eligible_count: int) -> None:
    """Render persistent storage status, workspace isolation, and JSON session export/import."""
    st.markdown("---")
    st.markdown("#### Persistent Storage & Session Recovery")

    ws_id = str(st.session_state.get("workspace_id", "local-default"))
    pers_enabled = bool(st.session_state.get("persistence_enabled", False))
    last_saved = st.session_state.get("last_saved_at") or "Not saved yet"
    cand_df = st.session_state.get("candidates_df")
    cand_count = int(len(cand_df)) if cand_df is not None and not cand_df.empty else 0
    eval_count = len(st.session_state.get("evaluations", {}))
    failed_count = len(st.session_state.get("failed_evaluations", {}))
    pending_count = max(0, eligible_count - eval_count - failed_count) if eligible_count > 0 else 0
    saved_status = STATUS_LABELS.get(st.session_state.get("analysis_status", "idle"), "Idle")

    s1, s2, s3, s4, s5, s6 = st.columns(6)
    s1.metric("Workspace", ws_id)
    s2.metric("Saved Status", saved_status)
    s3.metric("Candidates", cand_count)
    s4.metric("Evaluated", eval_count)
    s5.metric("Pending", pending_count)
    s6.metric("Storage Mode", "SQLite Local" if pers_enabled else "Cloud JSON")
    st.caption(f"**Last Saved:** {last_saved} | **Note:** Local SQLite persists across refreshes/restarts; use JSON Export/Import for portable or cloud recovery.")

    # Workspace switcher (isolated per ID; never lists other workspaces)
    w1, w2 = st.columns([2.2, 1.0])
    with w1:
        ws_input = st.text_input(
            "Switch / Create Isolated Workspace ID",
            value=ws_id,
            key="ws_id_switcher_input",
            help="Each workspace ID maintains isolated SQLite state and never exposes other workspaces.",
        )
    with w2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if st.button("🔀 Switch Workspace", width="stretch"):
            target_ws = sanitize_workspace_id(ws_input)
            if target_ws != ws_id:
                st.query_params["ws"] = target_ws
                invalidate_analysis_results(st.session_state)
                st.session_state["candidates_df"] = None
                st.session_state["dataset_source_name"] = ""
                st.session_state["dataset_signature"] = ""
                st.session_state["job_title"] = ""
                st.session_state["job_description"] = ""
                st.session_state["approved_must_have"] = []
                st.session_state["approved_nice_to_have"] = []
                st.session_state["extracted_must_have"] = []
                st.session_state["extracted_nice_to_have"] = []
                st.session_state["review_status"] = {}
                restore_workspace_into_state(st.session_state, target_ws)
                st.rerun()

    # Recovery actions
    r1, r2, r3, r4 = st.columns(4)
    with r1:
        if st.button("♻️ Restore Previous Analysis", width="stretch", disabled=not pers_enabled):
            info = restore_workspace_into_state(st.session_state, ws_id)
            if info.get("restored"):
                st.success(
                    f"Restored {info.get('candidates', 0)} candidates and {info.get('evaluations', 0)} compatible evaluations."
                )
            else:
                st.info(info.get("reason", "Nothing to restore for this workspace."))
            st.rerun()
    with r2:
        session_bytes = export_session_json(st.session_state)
        st.download_button(
            "📦 Export Analysis Session",
            data=session_bytes,
            file_name=f"talentmatch_session_{ws_id}.json",
            mime="application/json",
            width="stretch",
        )
    with r3:
        if st.button("🗑️ Clear Saved Analysis", width="stretch"):
            st.session_state["confirm_clear_saved"] = True
    with r4:
        if st.button("🆕 Start New Analysis", width="stretch"):
            st.session_state["confirm_new_analysis"] = True

    if st.session_state.get("confirm_clear_saved"):
        st.warning("Confirm permanently deleting saved evaluation results for this workspace? (Dataset & JD are preserved.)")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Yes, Clear Saved Analysis", type="primary", width="stretch"):
                invalidate_analysis_results(st.session_state)
                if pers_enabled:
                    PersistenceStore().clear_saved_analysis(ws_id, keep_dataset_and_jd=True)
                    persist_current_state(st.session_state)
                st.session_state["confirm_clear_saved"] = False
                st.success("Saved analysis cleared.")
                st.rerun()
        with c2:
            if st.button("Cancel", key="cancel_clear_saved", width="stretch"):
                st.session_state["confirm_clear_saved"] = False
                st.rerun()

    if st.session_state.get("confirm_new_analysis"):
        st.warning("Confirm starting a new analysis? Current evaluation scores will be cleared.")
        n1, n2 = st.columns(2)
        with n1:
            if st.button("Yes, Start New Analysis", type="primary", width="stretch"):
                invalidate_analysis_results(st.session_state)
                if pers_enabled:
                    PersistenceStore().clear_saved_analysis(ws_id, keep_dataset_and_jd=True)
                    persist_current_state(st.session_state)
                st.session_state["confirm_new_analysis"] = False
                st.success("Ready for new analysis.")
                st.rerun()
        with n2:
            if st.button("Cancel", key="cancel_new_analysis", width="stretch"):
                st.session_state["confirm_new_analysis"] = False
                st.rerun()

    # Portable JSON Import
    uploaded_session = st.file_uploader(
        "Import Analysis Session (.json)",
        type=["json"],
        key="session_json_uploader",
        help="Restore a previously exported TalentMatch AI session JSON (validated for schema & privacy).",
    )
    if uploaded_session is not None:
        if st.button("📥 Import Analysis Session", width="content"):
            ok, msg = import_session_json(
                uploaded_session.getvalue(),
                st.session_state,
                workspace_id=ws_id,
            )
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
