"""Centralized session state initialization and stale-result invalidation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, MutableMapping

import pandas as pd

from core.ai_engine import compute_prompt_content_hash
from core.groq_client import DEFAULT_GROQ_MODEL, get_groq_config


NAV_PAGES: tuple[str, ...] = (
    "Overview",
    "Candidate Management",
    "Job Description",
    "AI Analysis",
    "Ranked Shortlist",
    "Candidate Comparison",
    "Reports & Analytics",
    "Responsible AI",
    "Settings",
)


def init_session_state(state: MutableMapping[str, Any]) -> None:
    """Initialize all TalentMatch AI session state keys without overwriting existing values."""
    cfg = get_groq_config()

    defaults: dict[str, Any] = {
        "current_page": "Overview",
        "theme_mode": "dark",
        "reduced_motion": False,
        # Dataset state
        "candidates_df": None,
        "dataset_source_name": "",
        "validation_result": None,
        "dataset_signature": "",
        # Job configuration state
        "job_title": "",
        "job_description": "",
        "min_experience": 0.0,
        "degree_requirement": "Any",
        "max_shortlist": 0,  # 0 means no cap
        "score_threshold": 60.0,
        "extracted_must_have": [],
        "extracted_nice_to_have": [],
        "approved_must_have": [],
        "approved_nice_to_have": [],
        "extraction_warning": "",
        "jd_signature": "",
        # Hard filtering & AI evaluation state
        "filter_result": None,
        "evaluations": {},  # candidate_id -> CandidateEvaluationRecord
        "evaluation_cache": {},  # cache_key -> CandidateEvaluationRecord
        "failed_evaluations": {},  # candidate_id -> error message
        "results_df": pd.DataFrame(),
        "analysis_signature": "",
        "analysis_elapsed_sec": 0.0,
        "analysis_completed_count": 0,
        "analysis_status": "idle",  # idle, preparing, evaluating, waiting_quota, paused, completed, partial, failed
        "analysis_status_message": "",
        "analysis_pause_requested": False,
        "analysis_in_progress": False,
        "analysis_cache_hits": 0,
        "analysis_api_requests": 0,
        "analysis_total_tokens": 0,
        "rate_limit_snapshot": None,
        # Shortlist & Comparison state
        "review_status": {},  # candidate_id -> str
        "selected_detail_candidate": None,
        "compare_candidate_a": None,
        "compare_candidate_b": None,
        # Responsible AI experiment state
        "stability_test_result": None,
        "identical_pair_result": None,
        # Settings
        "groq_model": cfg["model"] or DEFAULT_GROQ_MODEL,
        "prompt_version": "v2",
        "band_excellent_min": 90.0,
        "band_strong_min": 75.0,
        "band_moderate_min": 60.0,
        "confirm_clear_results": False,
        "confirm_reset_app": False,
        "confirm_clear_saved": False,
        # Persistence metadata
        "workspace_id": "local-default",
        "persistence_enabled": False,
        "last_saved_at": "",
        "_persistence_restored": False,
        "_restored_notice": "",
        "_restored_warning": "",
    }

    for key, default_val in defaults.items():
        if key not in state:
            state[key] = default_val


def compute_dataset_signature(df: pd.DataFrame | None) -> str:
    """Compute a lightweight deterministic signature for the active dataset."""
    if df is None or df.empty:
        return ""
    payload = df.to_json(orient="records")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_analysis_config_signature(state: MutableMapping[str, Any]) -> str:
    """Compute signature of all inputs that affect AI evaluation validity."""
    payload = {
        "dataset_signature": state.get("dataset_signature", ""),
        "job_title": str(state.get("job_title", "")).strip(),
        "job_description": str(state.get("job_description", "")).strip(),
        "min_experience": float(state.get("min_experience", 0.0)),
        "degree_requirement": str(state.get("degree_requirement", "Any")),
        "approved_must_have": [s.lower() for s in state.get("approved_must_have", [])],
        "approved_nice_to_have": [s.lower() for s in state.get("approved_nice_to_have", [])],
        "groq_model": str(state.get("groq_model", DEFAULT_GROQ_MODEL)),
        "prompt_version": str(state.get("prompt_version", "v2")),
        "prompt_content_hash": compute_prompt_content_hash(str(state.get("prompt_version", "v2"))),
        "rubric": "50-15-20-10-5",
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def invalidate_analysis_results(state: MutableMapping[str, Any]) -> None:
    """Clear stale AI evaluation and ranking results while keeping cache intact."""
    state["filter_result"] = None
    state["evaluations"] = {}
    state["failed_evaluations"] = {}
    state["results_df"] = pd.DataFrame()
    state["analysis_signature"] = ""
    state["analysis_elapsed_sec"] = 0.0
    state["analysis_completed_count"] = 0
    state["analysis_status"] = "idle"
    state["analysis_status_message"] = ""
    state["analysis_pause_requested"] = False
    state["analysis_in_progress"] = False
    state["analysis_cache_hits"] = 0
    state["analysis_api_requests"] = 0
    state["analysis_total_tokens"] = 0
    state["selected_detail_candidate"] = None
    state["compare_candidate_a"] = None
    state["compare_candidate_b"] = None
    state["stability_test_result"] = None
    state["identical_pair_result"] = None


def persist_current_state(state: MutableMapping[str, Any], store: Any | None = None) -> str:
    """Persist current workspace state to local SQLite when persistence is enabled."""
    if not state.get("persistence_enabled"):
        return ""
    from core.persistence import PersistenceStore, is_local_persistence_enabled

    if not is_local_persistence_enabled():
        return ""
    db = store or PersistenceStore()
    saved_at = db.save_workspace_state(str(state.get("workspace_id", "local-default")), state)
    state["last_saved_at"] = saved_at
    return saved_at


def invalidate_if_stale(state: MutableMapping[str, Any]) -> bool:
    """Check if job/dataset/model/prompt changed since last analysis; invalidate if stale."""
    current_sig = compute_analysis_config_signature(state)
    last_sig = state.get("analysis_signature", "")
    has_results = bool(state.get("evaluations")) or (
        isinstance(state.get("results_df"), pd.DataFrame) and not state["results_df"].empty
    )
    if last_sig and last_sig != current_sig and has_results:
        invalidate_analysis_results(state)
        if state.get("persistence_enabled"):
            from core.persistence import PersistenceStore

            PersistenceStore().clear_saved_analysis(
                str(state.get("workspace_id", "local-default")),
                keep_dataset_and_jd=True,
            )
            persist_current_state(state)
        return True
    return False


def set_active_dataset(
    state: MutableMapping[str, Any],
    df: pd.DataFrame,
    source_name: str,
    validation_result: Any = None,
) -> None:
    """Store validated candidate dataset and invalidate stale analysis results."""
    new_sig = compute_dataset_signature(df)
    old_sig = state.get("dataset_signature", "")
    state["candidates_df"] = df.copy()
    state["dataset_source_name"] = source_name
    state["validation_result"] = validation_result
    state["dataset_signature"] = new_sig
    if new_sig != old_sig:
        state["review_status"] = {}
        invalidate_analysis_results(state)
        if state.get("persistence_enabled"):
            from core.persistence import PersistenceStore

            PersistenceStore().clear_saved_analysis(
                str(state.get("workspace_id", "local-default")),
                keep_dataset_and_jd=True,
            )
    persist_current_state(state)


def clear_active_dataset(state: MutableMapping[str, Any]) -> None:
    """Remove active dataset and all dependent results."""
    state["candidates_df"] = None
    state["dataset_source_name"] = ""
    state["validation_result"] = None
    state["dataset_signature"] = ""
    state["review_status"] = {}
    invalidate_analysis_results(state)
    if state.get("persistence_enabled"):
        from core.persistence import PersistenceStore

        PersistenceStore().clear_saved_analysis(
            str(state.get("workspace_id", "local-default")),
            keep_dataset_and_jd=True,
        )
    persist_current_state(state)


def reset_entire_session(state: MutableMapping[str, Any]) -> None:
    """Reset the entire application session state cleanly."""
    ws = str(state.get("workspace_id", "local-default"))
    pers_enabled = bool(state.get("persistence_enabled", False))
    if pers_enabled:
        from core.persistence import PersistenceStore

        PersistenceStore().clear_saved_analysis(ws, keep_dataset_and_jd=False)
    keys = list(state.keys())
    for k in keys:
        del state[k]
    init_session_state(state)
    state["workspace_id"] = ws
    state["persistence_enabled"] = pers_enabled
    state["_persistence_restored"] = True


def get_demo_dataset_path() -> Path:
    """Return cross-platform relative path to the built-in synthetic dataset."""
    return Path(__file__).resolve().parents[1] / "data" / "candidates.csv"


def get_sample_jds_path() -> Path:
    """Return cross-platform relative path to the sample job descriptions JSON."""
    return Path(__file__).resolve().parents[1] / "data" / "sample_job_descriptions.json"
