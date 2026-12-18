"""Resumable, checkpointed, rate-limit-aware batch candidate evaluation runner."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, MutableMapping

import pandas as pd

from core.ai_engine import (
    CandidateEvaluationRecord,
    compute_evaluation_cache_key,
    compute_prompt_content_hash,
    evaluate_candidate,
)
from core.data_validator import extract_ai_safe_candidate_payload
from core.groq_client import (
    GroqAuthError,
    GroqClient,
    GroqClientError,
    GroqQuotaExhaustedError,
    GroqRateLimitError,
)
from core.scoring_engine import build_ranked_results_dataframe
from core.session_state import compute_analysis_config_signature, persist_current_state


@dataclass
class BatchRunSummary:
    """Telemetry summary of a batch evaluation run."""

    status: str  # completed, partial, paused, failed
    status_message: str
    total_eligible: int
    succeeded: int
    failed: int
    pending: int
    cache_hits: int
    api_requests: int
    total_tokens: int
    elapsed_sec: float


def get_pending_candidate_ids(
    eligible_df: pd.DataFrame,
    evaluations: dict[str, CandidateEvaluationRecord],
) -> list[str]:
    """Return eligible candidate IDs that do not yet have a successful evaluation."""
    if eligible_df is None or eligible_df.empty:
        return []
    return [
        str(cid)
        for cid in eligible_df["candidate_id"].astype(str).tolist()
        if str(cid) not in evaluations
    ]


def execute_evaluation_queue(
    state: MutableMapping[str, Any],
    client: GroqClient,
    eligible_df: pd.DataFrame,
    candidate_ids_to_run: list[str],
    bypass_cache: bool = False,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> BatchRunSummary:
    """Run candidate evaluations incrementally with checkpointing, cache reuse, and quota safety."""
    if state.get("analysis_in_progress"):
        # Guard against duplicate concurrent execution during Streamlit reruns
        evals = state.get("evaluations", {})
        failed = state.get("failed_evaluations", {})
        total_el = int(len(eligible_df))
        pending = max(0, total_el - len(evals) - len(failed))
        return BatchRunSummary(
            status=str(state.get("analysis_status", "evaluating")),
            status_message="Evaluation already in progress.",
            total_eligible=total_el,
            succeeded=len(evals),
            failed=len(failed),
            pending=pending,
            cache_hits=int(state.get("analysis_cache_hits", 0)),
            api_requests=int(state.get("analysis_api_requests", 0)),
            total_tokens=int(state.get("analysis_total_tokens", 0)),
            elapsed_sec=float(state.get("analysis_elapsed_sec", 0.0)),
        )

    state["analysis_in_progress"] = True
    state["analysis_pause_requested"] = False
    state["analysis_status"] = "preparing"
    state["analysis_status_message"] = "Preparing analysis..."

    job_title = str(state.get("job_title", ""))
    must_have = list(state.get("approved_must_have", []))
    nice_to_have = list(state.get("approved_nice_to_have", []))
    min_exp = float(state.get("min_experience", 0.0))
    prompt_version = str(state.get("prompt_version", "v2"))
    band_cfg = (
        float(state.get("band_excellent_min", 90.0)),
        float(state.get("band_strong_min", 75.0)),
        float(state.get("band_moderate_min", 60.0)),
    )

    cache: dict[str, CandidateEvaluationRecord] = state.setdefault("evaluation_cache", {})
    evaluations: dict[str, CandidateEvaluationRecord] = state.setdefault("evaluations", {})
    failed: dict[str, str] = state.setdefault("failed_evaluations", {})

    subset = eligible_df[eligible_df["candidate_id"].isin(candidate_ids_to_run)]
    total_eligible = int(len(eligible_df))
    total_batch = int(len(subset))

    db_store = None
    workspace_id = str(state.get("workspace_id", "local-default"))
    prompt_content_hash = compute_prompt_content_hash(prompt_version)
    analysis_sig = compute_analysis_config_signature(state)
    state["analysis_signature"] = analysis_sig
    if state.get("persistence_enabled"):
        from core.persistence import PersistenceStore

        db_store = PersistenceStore()
        persist_current_state(state, store=db_store)

    start_ts = time.perf_counter()
    batch_processed = 0
    uncached_calls = 0
    uncached_elapsed = 0.0
    cache_hits_this_run = 0
    tokens_this_run = 0
    stop_status = ""
    stop_message = ""

    def _emit_progress(current_cid: str = "", eta_sec: float | None = None, api_msg: str = "") -> None:
        if not progress_callback:
            return
        pending_now = max(0, total_eligible - len(evaluations) - len(failed))
        progress_callback(
            {
                "status": state["analysis_status"],
                "status_message": api_msg or state["analysis_status_message"],
                "current_candidate": current_cid,
                "batch_done": batch_processed,
                "batch_total": total_batch,
                "total_eligible": total_eligible,
                "succeeded": len(evaluations),
                "failed": len(failed),
                "pending": pending_now,
                "cache_hits": int(state.get("analysis_cache_hits", 0)),
                "api_requests": int(state.get("analysis_api_requests", 0)),
                "total_tokens": int(state.get("analysis_total_tokens", 0)),
                "elapsed_sec": round(time.perf_counter() - start_ts, 2),
                "eta_sec": eta_sec,
                "snapshot": client.rate_limit_snapshot,
            }
        )

    def _wait_cb(msg: str, _wait_sec: float) -> None:
        state["analysis_status"] = "waiting_quota"
        state["analysis_status_message"] = msg
        _emit_progress(api_msg=msg)

    try:
        for _, row in subset.iterrows():
            cid = str(row["candidate_id"])

            if state.get("analysis_pause_requested"):
                stop_status = "paused"
                stop_message = "Analysis paused by user. Successful results were checkpointed."
                break

            state["analysis_status"] = "evaluating"
            state["analysis_status_message"] = f"Evaluating {cid} ({batch_processed + 1}/{total_batch})..."

            eta_val: float | None = None
            if uncached_calls > 0:
                avg_uncached = uncached_elapsed / uncached_calls
                remaining_batch = max(0, total_batch - batch_processed)
                eta_val = round(avg_uncached * remaining_batch, 1)
            _emit_progress(current_cid=cid, eta_sec=eta_val)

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
                cached_rec = cache[c_key]
                # Associate cached qualification evaluation with this candidate_id locally
                evaluations[cid] = CandidateEvaluationRecord(
                    candidate_id=cid,
                    must_have_score=cached_rec.must_have_score,
                    nice_to_have_score=cached_rec.nice_to_have_score,
                    experience_score=cached_rec.experience_score,
                    projects_score=cached_rec.projects_score,
                    certifications_score=cached_rec.certifications_score,
                    matched_skills=list(cached_rec.matched_skills),
                    missing_skills=list(cached_rec.missing_skills),
                    strengths=list(cached_rec.strengths),
                    qualification_gaps=list(cached_rec.qualification_gaps),
                    justification=list(cached_rec.justification),
                    nice_to_have_applicable=cached_rec.nice_to_have_applicable,
                    prompt_version=cached_rec.prompt_version,
                    model_used=cached_rec.model_used,
                    cache_key=c_key,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    latency_sec=0.0,
                    corrective_retried=False,
                )
                failed.pop(cid, None)
                cache_hits_this_run += 1
                state["analysis_cache_hits"] = int(state.get("analysis_cache_hits", 0)) + 1
                if db_store is not None:
                    db_store.save_single_evaluation(workspace_id, evaluations[cid], analysis_sig, prompt_content_hash)
            else:
                call_t0 = time.perf_counter()
                try:
                    rec = evaluate_candidate(
                        client=client,
                        candidate_row=row,
                        job_title=job_title,
                        must_have_skills=must_have,
                        nice_to_have_skills=nice_to_have,
                        min_experience=min_exp,
                        prompt_version=prompt_version,
                        wait_callback=_wait_cb,
                    )
                    uncached_calls += 1
                    uncached_elapsed += time.perf_counter() - call_t0
                    evaluations[cid] = rec
                    cache[c_key] = rec
                    failed.pop(cid, None)
                    tokens_this_run += rec.total_tokens
                    state["analysis_api_requests"] = client.rate_limit_snapshot.total_requests
                    state["analysis_total_tokens"] = int(state.get("analysis_total_tokens", 0)) + rec.total_tokens
                    if db_store is not None:
                        db_store.save_single_evaluation(workspace_id, rec, analysis_sig, prompt_content_hash)
                except GroqQuotaExhaustedError as exc:
                    stop_status = "paused"
                    stop_message = str(exc)
                    failed[cid] = str(exc)
                    if db_store is not None:
                        db_store.save_failed_evaluation(workspace_id, cid, str(exc), analysis_sig)
                    break
                except GroqRateLimitError as exc:
                    stop_status = "paused"
                    stop_message = str(exc)
                    failed[cid] = str(exc)
                    if db_store is not None:
                        db_store.save_failed_evaluation(workspace_id, cid, str(exc), analysis_sig)
                    break
                except GroqAuthError as exc:
                    stop_status = "failed"
                    stop_message = str(exc)
                    failed[cid] = str(exc)
                    if db_store is not None:
                        db_store.save_failed_evaluation(workspace_id, cid, str(exc), analysis_sig)
                    break
                except (GroqClientError, Exception) as exc:
                    failed[cid] = str(exc)
                    if db_store is not None:
                        db_store.save_failed_evaluation(workspace_id, cid, str(exc), analysis_sig)

            # Incremental checkpoint into Pandas results_df after every candidate
            state["results_df"] = build_ranked_results_dataframe(
                eligible_df=eligible_df,
                evaluations=evaluations,
                review_status_map=state.get("review_status", {}),
                band_thresholds=band_cfg,
            )
            state["analysis_signature"] = compute_analysis_config_signature(state)
            state["analysis_completed_count"] = len(evaluations)
            state["rate_limit_snapshot"] = client.rate_limit_snapshot
            batch_processed += 1

        elapsed_total = round(time.perf_counter() - start_ts, 2)
        state["analysis_elapsed_sec"] = elapsed_total

        # Finalize state classification
        pending_after = max(0, total_eligible - len(evaluations) - len(failed))
        if stop_status:
            final_status = stop_status
            final_msg = stop_message
        elif len(evaluations) == total_eligible and len(failed) == 0:
            final_status = "completed"
            final_msg = (
                f"Analysis completed: {len(evaluations)}/{total_eligible} eligible candidates evaluated "
                f"in {elapsed_total:.1f}s."
            )
        elif len(evaluations) > 0:
            final_status = "partial"
            final_msg = (
                f"Analysis partially completed: {len(evaluations)}/{total_eligible} succeeded, "
                f"{len(failed)} failed, {pending_after} pending."
            )
        else:
            final_status = "failed"
            final_msg = "Evaluation failed: no candidates could be evaluated."

        state["analysis_status"] = final_status
        state["analysis_status_message"] = final_msg
        state["results_df"] = build_ranked_results_dataframe(
            eligible_df=eligible_df,
            evaluations=evaluations,
            review_status_map=state.get("review_status", {}),
            band_thresholds=band_cfg,
        )
        state["analysis_signature"] = compute_analysis_config_signature(state)
        state["analysis_completed_count"] = len(evaluations)
        state["rate_limit_snapshot"] = client.rate_limit_snapshot
        if db_store is not None:
            persist_current_state(state, store=db_store)

        return BatchRunSummary(
            status=final_status,
            status_message=final_msg,
            total_eligible=total_eligible,
            succeeded=len(evaluations),
            failed=len(failed),
            pending=pending_after,
            cache_hits=cache_hits_this_run,
            api_requests=client.rate_limit_snapshot.total_requests,
            total_tokens=tokens_this_run,
            elapsed_sec=elapsed_total,
        )
    finally:
        state["analysis_in_progress"] = False
