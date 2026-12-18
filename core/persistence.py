"""Local SQLite persistence and portable validated JSON session recovery."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, MutableMapping

import pandas as pd
from pydantic import BaseModel, Field, ValidationError

from core.ai_engine import (
    RUBRIC_SIGNATURE,
    CandidateEvaluationRecord,
    CandidateEvaluationSchema,
    compute_evaluation_cache_key,
    compute_prompt_content_hash,
)
from core.data_processor import apply_hard_filters
from core.data_validator import (
    REQUIRED_COLUMNS,
    detect_pii_in_text,
    extract_ai_safe_candidate_payload,
    validate_candidates_csv,
)
from core.scoring_engine import build_ranked_results_dataframe
from core.session_state import (
    compute_analysis_config_signature,
    compute_dataset_signature,
    invalidate_analysis_results,
)

DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / ".local_state"
    / "talentmatch_local.db"
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def sanitize_workspace_id(raw_id: str | None) -> str:
    """Sanitize a workspace identifier to safe alphanumeric/dash/underscore characters."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", (raw_id or "").strip())
    return cleaned[:64] or "local-default"


def is_local_persistence_enabled() -> bool:
    """Disable shared SQLite persistence on Streamlit Cloud or when explicitly disabled."""
    if os.getenv("TALENTMATCH_DISABLE_SHARED_DB", "").strip() == "1":
        return False
    if os.getenv("STREAMLIT_SHARING_MODE", "").strip():
        return False
    # Streamlit Community Cloud mounts repos under /mount/src/
    cwd_str = str(Path(__file__).resolve()).replace("\\", "/")
    if "/mount/src/" in cwd_str:
        return False
    return True


def _record_to_dict(rec: CandidateEvaluationRecord) -> dict[str, Any]:
    return {
        "candidate_id": rec.candidate_id,
        "must_have_score": int(rec.must_have_score),
        "nice_to_have_score": int(rec.nice_to_have_score),
        "experience_score": int(rec.experience_score),
        "projects_score": int(rec.projects_score),
        "certifications_score": int(rec.certifications_score),
        "matched_skills": list(rec.matched_skills),
        "missing_skills": list(rec.missing_skills),
        "strengths": list(rec.strengths),
        "qualification_gaps": list(rec.qualification_gaps),
        "justification": list(rec.justification[:2]),
        "nice_to_have_applicable": bool(rec.nice_to_have_applicable),
        "prompt_version": str(rec.prompt_version),
        "model_used": str(rec.model_used),
        "cache_key": str(rec.cache_key),
        "prompt_tokens": int(rec.prompt_tokens),
        "completion_tokens": int(rec.completion_tokens),
        "total_tokens": int(rec.total_tokens),
        "latency_sec": float(rec.latency_sec),
        "corrective_retried": bool(rec.corrective_retried),
    }


def _dict_to_record(data: dict[str, Any]) -> CandidateEvaluationRecord:
    return CandidateEvaluationRecord(
        candidate_id=str(data["candidate_id"]),
        must_have_score=int(data["must_have_score"]),
        nice_to_have_score=int(data["nice_to_have_score"]),
        experience_score=int(data["experience_score"]),
        projects_score=int(data["projects_score"]),
        certifications_score=int(data["certifications_score"]),
        matched_skills=list(data.get("matched_skills", [])),
        missing_skills=list(data.get("missing_skills", [])),
        strengths=list(data.get("strengths", [])),
        qualification_gaps=list(data.get("qualification_gaps", [])),
        justification=list(data.get("justification", []))[:2],
        nice_to_have_applicable=bool(data.get("nice_to_have_applicable", True)),
        prompt_version=str(data.get("prompt_version", "v2")),
        model_used=str(data.get("model_used", "")),
        cache_key=str(data.get("cache_key", "")),
        prompt_tokens=int(data.get("prompt_tokens", 0)),
        completion_tokens=int(data.get("completion_tokens", 0)),
        total_tokens=int(data.get("total_tokens", 0)),
        latency_sec=float(data.get("latency_sec", 0.0)),
        corrective_retried=bool(data.get("corrective_retried", False)),
    )


class PersistenceStore:
    """Atomic, parameterized SQLite storage isolated by workspace_id."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspace_state (
                    workspace_id TEXT PRIMARY KEY,
                    dataset_source_name TEXT NOT NULL DEFAULT '',
                    dataset_signature TEXT NOT NULL DEFAULT '',
                    candidates_json TEXT NOT NULL DEFAULT '[]',
                    job_title TEXT NOT NULL DEFAULT '',
                    job_description TEXT NOT NULL DEFAULT '',
                    min_experience REAL NOT NULL DEFAULT 0.0,
                    degree_requirement TEXT NOT NULL DEFAULT 'Any',
                    max_shortlist INTEGER NOT NULL DEFAULT 0,
                    score_threshold REAL NOT NULL DEFAULT 60.0,
                    extracted_must_have_json TEXT NOT NULL DEFAULT '[]',
                    extracted_nice_to_have_json TEXT NOT NULL DEFAULT '[]',
                    approved_must_have_json TEXT NOT NULL DEFAULT '[]',
                    approved_nice_to_have_json TEXT NOT NULL DEFAULT '[]',
                    groq_model TEXT NOT NULL DEFAULT '',
                    prompt_version TEXT NOT NULL DEFAULT 'v2',
                    prompt_content_hash TEXT NOT NULL DEFAULT '',
                    rubric_signature TEXT NOT NULL DEFAULT '50-15-20-10-5',
                    band_excellent_min REAL NOT NULL DEFAULT 90.0,
                    band_strong_min REAL NOT NULL DEFAULT 75.0,
                    band_moderate_min REAL NOT NULL DEFAULT 60.0,
                    analysis_signature TEXT NOT NULL DEFAULT '',
                    analysis_status TEXT NOT NULL DEFAULT 'idle',
                    analysis_status_message TEXT NOT NULL DEFAULT '',
                    analysis_elapsed_sec REAL NOT NULL DEFAULT 0.0,
                    analysis_cache_hits INTEGER NOT NULL DEFAULT 0,
                    analysis_api_requests INTEGER NOT NULL DEFAULT 0,
                    analysis_total_tokens INTEGER NOT NULL DEFAULT 0,
                    review_status_json TEXT NOT NULL DEFAULT '{}',
                    compare_candidate_a TEXT,
                    compare_candidate_b TEXT,
                    selected_detail_candidate TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS candidate_evaluations (
                    workspace_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    must_have_score INTEGER NOT NULL,
                    nice_to_have_score INTEGER NOT NULL,
                    experience_score INTEGER NOT NULL,
                    projects_score INTEGER NOT NULL,
                    certifications_score INTEGER NOT NULL,
                    matched_skills_json TEXT NOT NULL,
                    missing_skills_json TEXT NOT NULL,
                    strengths_json TEXT NOT NULL,
                    qualification_gaps_json TEXT NOT NULL,
                    justification_json TEXT NOT NULL,
                    nice_to_have_applicable INTEGER NOT NULL,
                    prompt_version TEXT NOT NULL,
                    prompt_content_hash TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    cache_key TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    latency_sec REAL NOT NULL DEFAULT 0.0,
                    corrective_retried INTEGER NOT NULL DEFAULT 0,
                    analysis_signature TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, candidate_id)
                );

                CREATE TABLE IF NOT EXISTS failed_evaluations (
                    workspace_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    analysis_signature TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, candidate_id)
                );

                CREATE TABLE IF NOT EXISTS evaluation_cache (
                    workspace_id TEXT NOT NULL,
                    cache_key TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    prompt_content_hash TEXT NOT NULL,
                    rubric_signature TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, cache_key)
                );
                """
            )

    def save_workspace_state(self, workspace_id: str, state: MutableMapping[str, Any]) -> str:
        """Persist non-sensitive workspace dataset, job config, settings, and progress."""
        ws = sanitize_workspace_id(workspace_id)
        df = state.get("candidates_df")
        if df is not None and not df.empty:
            safe_df = df[list(REQUIRED_COLUMNS)].copy()
            candidates_json = safe_df.to_json(orient="records")
        else:
            candidates_json = "[]"

        prompt_ver = str(state.get("prompt_version", "v2"))
        prompt_hash = compute_prompt_content_hash(prompt_ver)
        now = _utc_now_iso()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspace_state (
                    workspace_id, dataset_source_name, dataset_signature, candidates_json,
                    job_title, job_description, min_experience, degree_requirement,
                    max_shortlist, score_threshold,
                    extracted_must_have_json, extracted_nice_to_have_json,
                    approved_must_have_json, approved_nice_to_have_json,
                    groq_model, prompt_version, prompt_content_hash, rubric_signature,
                    band_excellent_min, band_strong_min, band_moderate_min,
                    analysis_signature, analysis_status, analysis_status_message,
                    analysis_elapsed_sec, analysis_cache_hits, analysis_api_requests, analysis_total_tokens,
                    review_status_json, compare_candidate_a, compare_candidate_b,
                    selected_detail_candidate, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    dataset_source_name=excluded.dataset_source_name,
                    dataset_signature=excluded.dataset_signature,
                    candidates_json=excluded.candidates_json,
                    job_title=excluded.job_title,
                    job_description=excluded.job_description,
                    min_experience=excluded.min_experience,
                    degree_requirement=excluded.degree_requirement,
                    max_shortlist=excluded.max_shortlist,
                    score_threshold=excluded.score_threshold,
                    extracted_must_have_json=excluded.extracted_must_have_json,
                    extracted_nice_to_have_json=excluded.extracted_nice_to_have_json,
                    approved_must_have_json=excluded.approved_must_have_json,
                    approved_nice_to_have_json=excluded.approved_nice_to_have_json,
                    groq_model=excluded.groq_model,
                    prompt_version=excluded.prompt_version,
                    prompt_content_hash=excluded.prompt_content_hash,
                    rubric_signature=excluded.rubric_signature,
                    band_excellent_min=excluded.band_excellent_min,
                    band_strong_min=excluded.band_strong_min,
                    band_moderate_min=excluded.band_moderate_min,
                    analysis_signature=excluded.analysis_signature,
                    analysis_status=excluded.analysis_status,
                    analysis_status_message=excluded.analysis_status_message,
                    analysis_elapsed_sec=excluded.analysis_elapsed_sec,
                    analysis_cache_hits=excluded.analysis_cache_hits,
                    analysis_api_requests=excluded.analysis_api_requests,
                    analysis_total_tokens=excluded.analysis_total_tokens,
                    review_status_json=excluded.review_status_json,
                    compare_candidate_a=excluded.compare_candidate_a,
                    compare_candidate_b=excluded.compare_candidate_b,
                    selected_detail_candidate=excluded.selected_detail_candidate,
                    updated_at=excluded.updated_at
                """,
                (
                    ws,
                    str(state.get("dataset_source_name", "")),
                    str(state.get("dataset_signature", "")),
                    candidates_json,
                    str(state.get("job_title", "")),
                    str(state.get("job_description", "")),
                    float(state.get("min_experience", 0.0)),
                    str(state.get("degree_requirement", "Any")),
                    int(state.get("max_shortlist", 0)),
                    float(state.get("score_threshold", 60.0)),
                    json.dumps(list(state.get("extracted_must_have", []))),
                    json.dumps(list(state.get("extracted_nice_to_have", []))),
                    json.dumps(list(state.get("approved_must_have", []))),
                    json.dumps(list(state.get("approved_nice_to_have", []))),
                    str(state.get("groq_model", "")),
                    prompt_ver,
                    prompt_hash,
                    RUBRIC_SIGNATURE,
                    float(state.get("band_excellent_min", 90.0)),
                    float(state.get("band_strong_min", 75.0)),
                    float(state.get("band_moderate_min", 60.0)),
                    str(state.get("analysis_signature", "")),
                    str(state.get("analysis_status", "idle")),
                    str(state.get("analysis_status_message", "")),
                    float(state.get("analysis_elapsed_sec", 0.0)),
                    int(state.get("analysis_cache_hits", 0)),
                    int(state.get("analysis_api_requests", 0)),
                    int(state.get("analysis_total_tokens", 0)),
                    json.dumps(dict(state.get("review_status", {}))),
                    state.get("compare_candidate_a"),
                    state.get("compare_candidate_b"),
                    state.get("selected_detail_candidate"),
                    now,
                ),
            )
        return now

    def save_single_evaluation(
        self,
        workspace_id: str,
        rec: CandidateEvaluationRecord,
        analysis_signature: str,
        prompt_content_hash: str,
    ) -> str:
        """Atomically persist one successful candidate evaluation and its cache entry immediately."""
        ws = sanitize_workspace_id(workspace_id)
        now = _utc_now_iso()
        cache_payload = json.dumps(_record_to_dict(rec))

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO candidate_evaluations (
                    workspace_id, candidate_id,
                    must_have_score, nice_to_have_score, experience_score,
                    projects_score, certifications_score,
                    matched_skills_json, missing_skills_json,
                    strengths_json, qualification_gaps_json, justification_json,
                    nice_to_have_applicable, prompt_version, prompt_content_hash,
                    model_used, cache_key,
                    prompt_tokens, completion_tokens, total_tokens,
                    latency_sec, corrective_retried, analysis_signature, saved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id, candidate_id) DO UPDATE SET
                    must_have_score=excluded.must_have_score,
                    nice_to_have_score=excluded.nice_to_have_score,
                    experience_score=excluded.experience_score,
                    projects_score=excluded.projects_score,
                    certifications_score=excluded.certifications_score,
                    matched_skills_json=excluded.matched_skills_json,
                    missing_skills_json=excluded.missing_skills_json,
                    strengths_json=excluded.strengths_json,
                    qualification_gaps_json=excluded.qualification_gaps_json,
                    justification_json=excluded.justification_json,
                    nice_to_have_applicable=excluded.nice_to_have_applicable,
                    prompt_version=excluded.prompt_version,
                    prompt_content_hash=excluded.prompt_content_hash,
                    model_used=excluded.model_used,
                    cache_key=excluded.cache_key,
                    prompt_tokens=excluded.prompt_tokens,
                    completion_tokens=excluded.completion_tokens,
                    total_tokens=excluded.total_tokens,
                    latency_sec=excluded.latency_sec,
                    corrective_retried=excluded.corrective_retried,
                    analysis_signature=excluded.analysis_signature,
                    saved_at=excluded.saved_at
                """,
                (
                    ws,
                    rec.candidate_id,
                    int(rec.must_have_score),
                    int(rec.nice_to_have_score),
                    int(rec.experience_score),
                    int(rec.projects_score),
                    int(rec.certifications_score),
                    json.dumps(rec.matched_skills),
                    json.dumps(rec.missing_skills),
                    json.dumps(rec.strengths),
                    json.dumps(rec.qualification_gaps),
                    json.dumps(rec.justification[:2]),
                    1 if rec.nice_to_have_applicable else 0,
                    rec.prompt_version,
                    prompt_content_hash,
                    rec.model_used,
                    rec.cache_key,
                    int(rec.prompt_tokens),
                    int(rec.completion_tokens),
                    int(rec.total_tokens),
                    float(rec.latency_sec),
                    1 if rec.corrective_retried else 0,
                    analysis_signature,
                    now,
                ),
            )
            conn.execute(
                "DELETE FROM failed_evaluations WHERE workspace_id = ? AND candidate_id = ?",
                (ws, rec.candidate_id),
            )
            if rec.cache_key:
                conn.execute(
                    """
                    INSERT INTO evaluation_cache (
                        workspace_id, cache_key, payload_json, model_used,
                        prompt_version, prompt_content_hash, rubric_signature, saved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(workspace_id, cache_key) DO UPDATE SET
                        payload_json=excluded.payload_json,
                        model_used=excluded.model_used,
                        prompt_version=excluded.prompt_version,
                        prompt_content_hash=excluded.prompt_content_hash,
                        rubric_signature=excluded.rubric_signature,
                        saved_at=excluded.saved_at
                    """,
                    (
                        ws,
                        rec.cache_key,
                        cache_payload,
                        rec.model_used,
                        rec.prompt_version,
                        prompt_content_hash,
                        RUBRIC_SIGNATURE,
                        now,
                    ),
                )
        return now

    def save_failed_evaluation(
        self,
        workspace_id: str,
        candidate_id: str,
        error_message: str,
        analysis_signature: str,
    ) -> str:
        """Persist a single failed evaluation record immediately."""
        ws = sanitize_workspace_id(workspace_id)
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO failed_evaluations (
                    workspace_id, candidate_id, error_message, analysis_signature, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id, candidate_id) DO UPDATE SET
                    error_message=excluded.error_message,
                    analysis_signature=excluded.analysis_signature,
                    updated_at=excluded.updated_at
                """,
                (ws, candidate_id, str(error_message), analysis_signature, now),
            )
        return now

    def clear_saved_analysis(self, workspace_id: str, keep_dataset_and_jd: bool = True) -> None:
        """Clear saved evaluations/failures (and optionally dataset/JD) for this workspace only."""
        ws = sanitize_workspace_id(workspace_id)
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute("DELETE FROM candidate_evaluations WHERE workspace_id = ?", (ws,))
            conn.execute("DELETE FROM failed_evaluations WHERE workspace_id = ?", (ws,))
            if keep_dataset_and_jd:
                conn.execute(
                    """
                    UPDATE workspace_state
                    SET analysis_signature = '',
                        analysis_status = 'idle',
                        analysis_status_message = '',
                        analysis_elapsed_sec = 0.0,
                        analysis_cache_hits = 0,
                        analysis_api_requests = 0,
                        analysis_total_tokens = 0,
                        selected_detail_candidate = NULL,
                        compare_candidate_a = NULL,
                        compare_candidate_b = NULL,
                        updated_at = ?
                    WHERE workspace_id = ?
                    """,
                    (now, ws),
                )
            else:
                conn.execute("DELETE FROM evaluation_cache WHERE workspace_id = ?", (ws,))
                conn.execute("DELETE FROM workspace_state WHERE workspace_id = ?", (ws,))

    def load_workspace(self, workspace_id: str) -> dict[str, Any] | None:
        """Load raw workspace snapshot, evaluations, failures, and cache for workspace_id only."""
        ws = sanitize_workspace_id(workspace_id)
        with self._connect() as conn:
            ws_row = conn.execute(
                "SELECT * FROM workspace_state WHERE workspace_id = ?", (ws,)
            ).fetchone()
            if ws_row is None:
                return None
            eval_rows = conn.execute(
                "SELECT * FROM candidate_evaluations WHERE workspace_id = ?", (ws,)
            ).fetchall()
            fail_rows = conn.execute(
                "SELECT * FROM failed_evaluations WHERE workspace_id = ?", (ws,)
            ).fetchall()
            cache_rows = conn.execute(
                "SELECT * FROM evaluation_cache WHERE workspace_id = ?", (ws,)
            ).fetchall()

        return {
            "workspace": dict(ws_row),
            "evaluations": [dict(r) for r in eval_rows],
            "failed_evaluations": [dict(r) for r in fail_rows],
            "evaluation_cache": [dict(r) for r in cache_rows],
        }


def restore_workspace_into_state(
    state: MutableMapping[str, Any],
    workspace_id: str,
    store: PersistenceStore | None = None,
) -> dict[str, Any]:
    """Rebuild session state from SQLite storage with full compatibility validation."""
    ws = sanitize_workspace_id(workspace_id)
    state["workspace_id"] = ws
    state["_persistence_restored"] = True

    if not is_local_persistence_enabled():
        state["persistence_enabled"] = False
        return {"restored": False, "reason": "Local shared DB disabled in cloud mode."}

    state["persistence_enabled"] = True
    db = store or PersistenceStore()
    loaded = db.load_workspace(ws)
    if loaded is None:
        return {"restored": False, "reason": "No saved workspace found."}

    ws_data = loaded["workspace"]
    restored_candidates = 0
    restored_evals = 0
    incompatible_cleared = False

    # 1. Restore & re-validate dataset
    raw_cands = json.loads(ws_data.get("candidates_json") or "[]")
    if raw_cands:
        cand_df = pd.DataFrame(raw_cands)
        csv_text = cand_df.to_csv(index=False)
        val_res = validate_candidates_csv(csv_text)
        if val_res.is_valid and val_res.dataframe is not None:
            state["candidates_df"] = val_res.dataframe
            state["dataset_source_name"] = ws_data.get("dataset_source_name", "Restored Dataset")
            state["validation_result"] = val_res
            state["dataset_signature"] = compute_dataset_signature(val_res.dataframe)
            restored_candidates = len(val_res.dataframe)

    # 2. Restore job configuration, filters, settings (never API keys)
    state["job_title"] = ws_data.get("job_title", "")
    state["job_description"] = ws_data.get("job_description", "")
    state["min_experience"] = float(ws_data.get("min_experience", 0.0))
    state["degree_requirement"] = ws_data.get("degree_requirement", "Any")
    state["max_shortlist"] = int(ws_data.get("max_shortlist", 0))
    state["score_threshold"] = float(ws_data.get("score_threshold", 60.0))
    state["extracted_must_have"] = json.loads(ws_data.get("extracted_must_have_json") or "[]")
    state["extracted_nice_to_have"] = json.loads(ws_data.get("extracted_nice_to_have_json") or "[]")
    state["approved_must_have"] = json.loads(ws_data.get("approved_must_have_json") or "[]")
    state["approved_nice_to_have"] = json.loads(ws_data.get("approved_nice_to_have_json") or "[]")
    if ws_data.get("groq_model"):
        state["groq_model"] = ws_data["groq_model"]
    if ws_data.get("prompt_version"):
        state["prompt_version"] = ws_data["prompt_version"]
    state["band_excellent_min"] = float(ws_data.get("band_excellent_min", 90.0))
    state["band_strong_min"] = float(ws_data.get("band_strong_min", 75.0))
    state["band_moderate_min"] = float(ws_data.get("band_moderate_min", 60.0))
    state["review_status"] = json.loads(ws_data.get("review_status_json") or "{}")
    state["compare_candidate_a"] = ws_data.get("compare_candidate_a")
    state["compare_candidate_b"] = ws_data.get("compare_candidate_b")
    state["selected_detail_candidate"] = ws_data.get("selected_detail_candidate")
    state["last_saved_at"] = ws_data.get("updated_at", "")

    # 3. Restore compatible evaluation cache
    prompt_ver = str(state.get("prompt_version", "v2"))
    current_prompt_hash = compute_prompt_content_hash(prompt_ver)
    restored_cache: dict[str, CandidateEvaluationRecord] = {}
    for c_row in loaded["evaluation_cache"]:
        if (
            c_row.get("prompt_content_hash") == current_prompt_hash
            and c_row.get("model_used") == state.get("groq_model")
            and c_row.get("rubric_signature") == RUBRIC_SIGNATURE
        ):
            payload = json.loads(c_row["payload_json"])
            restored_cache[c_row["cache_key"]] = _dict_to_record(payload)
    state["evaluation_cache"] = restored_cache

    # 4. Compute hard filter & verify stored evaluations against current signature + candidate payloads
    df = state.get("candidates_df")
    if df is not None and not df.empty:
        f_res = apply_hard_filters(
            df,
            min_experience=float(state.get("min_experience", 0.0)),
            degree_requirement=str(state.get("degree_requirement", "Any")),
        )
        state["filter_result"] = f_res
    else:
        f_res = None

    current_sig = compute_analysis_config_signature(state)
    stored_evals_raw = loaded["evaluations"]
    stored_fails_raw = loaded["failed_evaluations"]

    compatible_evals: dict[str, CandidateEvaluationRecord] = {}
    eligible_lookup = (
        {str(r["candidate_id"]): r for _, r in f_res.eligible_df.iterrows()}
        if f_res is not None and not f_res.eligible_df.empty
        else {}
    )

    for e_row in stored_evals_raw:
        cid = str(e_row["candidate_id"])
        if cid not in eligible_lookup:
            incompatible_cleared = True
            continue
        if (
            e_row.get("analysis_signature") != current_sig
            or e_row.get("prompt_content_hash") != current_prompt_hash
            or e_row.get("model_used") != state.get("groq_model")
        ):
            incompatible_cleared = True
            continue

        expected_key = compute_evaluation_cache_key(
            candidate_payload=extract_ai_safe_candidate_payload(eligible_lookup[cid]),
            job_title=str(state.get("job_title", "")),
            must_have_skills=list(state.get("approved_must_have", [])),
            nice_to_have_skills=list(state.get("approved_nice_to_have", [])),
            min_experience=float(state.get("min_experience", 0.0)),
            model_name=str(state.get("groq_model", "")),
            prompt_version=prompt_ver,
            prompt_content_hash=current_prompt_hash,
        )
        if e_row.get("cache_key") != expected_key:
            incompatible_cleared = True
            continue

        rec = CandidateEvaluationRecord(
            candidate_id=cid,
            must_have_score=int(e_row["must_have_score"]),
            nice_to_have_score=int(e_row["nice_to_have_score"]),
            experience_score=int(e_row["experience_score"]),
            projects_score=int(e_row["projects_score"]),
            certifications_score=int(e_row["certifications_score"]),
            matched_skills=json.loads(e_row["matched_skills_json"]),
            missing_skills=json.loads(e_row["missing_skills_json"]),
            strengths=json.loads(e_row["strengths_json"]),
            qualification_gaps=json.loads(e_row["qualification_gaps_json"]),
            justification=json.loads(e_row["justification_json"])[:2],
            nice_to_have_applicable=bool(e_row["nice_to_have_applicable"]),
            prompt_version=e_row["prompt_version"],
            model_used=e_row["model_used"],
            cache_key=e_row["cache_key"],
            prompt_tokens=int(e_row["prompt_tokens"]),
            completion_tokens=int(e_row["completion_tokens"]),
            total_tokens=int(e_row["total_tokens"]),
            latency_sec=float(e_row["latency_sec"]),
            corrective_retried=bool(e_row["corrective_retried"]),
        )
        compatible_evals[cid] = rec

    compatible_fails = {
        str(f_row["candidate_id"]): str(f_row["error_message"])
        for f_row in stored_fails_raw
        if f_row.get("analysis_signature") == current_sig and str(f_row["candidate_id"]) in eligible_lookup
    }

    if incompatible_cleared and not compatible_evals and stored_evals_raw:
        invalidate_analysis_results(state)
        state["filter_result"] = f_res
        db.clear_saved_analysis(ws, keep_dataset_and_jd=True)
        state["_restored_warning"] = (
            "Saved evaluation results were invalidated because the dataset, job requirements, "
            "model, or prompt template changed."
        )
    elif compatible_evals and f_res is not None:
        state["evaluations"] = compatible_evals
        state["failed_evaluations"] = compatible_fails
        band_cfg = (
            float(state.get("band_excellent_min", 90.0)),
            float(state.get("band_strong_min", 75.0)),
            float(state.get("band_moderate_min", 60.0)),
        )
        state["results_df"] = build_ranked_results_dataframe(
            eligible_df=f_res.eligible_df,
            evaluations=compatible_evals,
            review_status_map=state.get("review_status", {}),
            band_thresholds=band_cfg,
        )
        state["analysis_signature"] = current_sig
        state["analysis_completed_count"] = len(compatible_evals)
        state["analysis_elapsed_sec"] = float(ws_data.get("analysis_elapsed_sec", 0.0))
        state["analysis_cache_hits"] = int(ws_data.get("analysis_cache_hits", 0))
        state["analysis_api_requests"] = int(ws_data.get("analysis_api_requests", 0))
        state["analysis_total_tokens"] = int(ws_data.get("analysis_total_tokens", 0))
        pending_cnt = max(0, f_res.eligible_count - len(compatible_evals) - len(compatible_fails))
        if len(compatible_evals) == f_res.eligible_count and not compatible_fails:
            state["analysis_status"] = "completed"
        elif compatible_evals:
            state["analysis_status"] = "partial"
        else:
            state["analysis_status"] = ws_data.get("analysis_status", "idle")
        state["analysis_status_message"] = (
            f"Restored {len(compatible_evals)}/{f_res.eligible_count} compatible evaluations "
            f"(saved {ws_data.get('updated_at', '')})."
        )
        restored_evals = len(compatible_evals)
        state["_restored_notice"] = (
            f"Restored workspace '{ws}': {restored_candidates} candidates, "
            f"{restored_evals} evaluations, {pending_cnt} pending (last saved {ws_data.get('updated_at', '')})."
        )
    elif restored_candidates > 0 or state.get("job_title"):
        state["_restored_notice"] = (
            f"Restored workspace '{ws}': {restored_candidates} candidates"
            + (f" and job config '{state['job_title']}'" if state.get("job_title") else "")
            + f" (last saved {ws_data.get('updated_at', '')})."
        )

    return {
        "restored": True,
        "workspace_id": ws,
        "candidates": restored_candidates,
        "evaluations": restored_evals,
        "failed": len(compatible_fails),
        "incompatible_cleared": incompatible_cleared,
        "last_saved_at": ws_data.get("updated_at", ""),
    }


class SessionExportSchema(BaseModel):
    """Strict schema for portable JSON session export/import (excludes credentials)."""

    schema_version: str = Field(default="1.0")
    exported_at: str = Field(default="")
    dataset_source_name: str = Field(default="")
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    job_config: dict[str, Any] = Field(default_factory=dict)
    settings: dict[str, Any] = Field(default_factory=dict)
    evaluations: list[dict[str, Any]] = Field(default_factory=list)
    failed_evaluations: dict[str, str] = Field(default_factory=dict)
    review_status: dict[str, str] = Field(default_factory=dict)
    analysis_elapsed_sec: float = 0.0


def export_session_json(state: MutableMapping[str, Any]) -> bytes:
    """Export current non-sensitive session state as a validated portable JSON file."""
    df = state.get("candidates_df")
    cand_records = (
        df[list(REQUIRED_COLUMNS)].to_dict(orient="records")
        if df is not None and not df.empty
        else []
    )
    eval_records = [
        _record_to_dict(rec) for rec in state.get("evaluations", {}).values()
    ]
    bundle = SessionExportSchema(
        schema_version="1.0",
        exported_at=_utc_now_iso(),
        dataset_source_name=str(state.get("dataset_source_name", "")),
        candidates=cand_records,
        job_config={
            "job_title": str(state.get("job_title", "")),
            "job_description": str(state.get("job_description", "")),
            "min_experience": float(state.get("min_experience", 0.0)),
            "degree_requirement": str(state.get("degree_requirement", "Any")),
            "max_shortlist": int(state.get("max_shortlist", 0)),
            "score_threshold": float(state.get("score_threshold", 60.0)),
            "extracted_must_have": list(state.get("extracted_must_have", [])),
            "extracted_nice_to_have": list(state.get("extracted_nice_to_have", [])),
            "approved_must_have": list(state.get("approved_must_have", [])),
            "approved_nice_to_have": list(state.get("approved_nice_to_have", [])),
        },
        settings={
            "groq_model": str(state.get("groq_model", "")),
            "prompt_version": str(state.get("prompt_version", "v2")),
            "prompt_content_hash": compute_prompt_content_hash(str(state.get("prompt_version", "v2"))),
            "rubric_signature": RUBRIC_SIGNATURE,
            "band_excellent_min": float(state.get("band_excellent_min", 90.0)),
            "band_strong_min": float(state.get("band_strong_min", 75.0)),
            "band_moderate_min": float(state.get("band_moderate_min", 60.0)),
        },
        evaluations=eval_records,
        failed_evaluations=dict(state.get("failed_evaluations", {})),
        review_status=dict(state.get("review_status", {})),
        analysis_elapsed_sec=float(state.get("analysis_elapsed_sec", 0.0)),
    )
    return json.dumps(bundle.model_dump(), indent=2).encode("utf-8")


def import_session_json(
    raw_bytes: bytes,
    state: MutableMapping[str, Any],
    workspace_id: str | None = None,
    store: PersistenceStore | None = None,
) -> tuple[bool, str]:
    """Validate and import a portable session JSON bundle into state and SQLite."""
    try:
        parsed = json.loads(raw_bytes.decode("utf-8-sig"))
    except Exception as exc:
        return False, f"Invalid JSON session file: {exc}"

    if not isinstance(parsed, dict):
        return False, "Session file must contain a JSON object."

    # Reject files attempting to inject credentials
    lower_keys = {str(k).lower() for k in parsed.keys()}
    if lower_keys & {"groq_api_key", "api_key", "secrets"}:
        return False, "Rejected: session files must not contain API credentials."

    try:
        bundle = SessionExportSchema.model_validate(parsed)
    except ValidationError as exc:
        return False, f"Invalid session schema: {exc}"

    # Validate candidate dataset strictly via existing CSV/privacy validator
    if bundle.candidates:
        cand_df = pd.DataFrame(bundle.candidates)
        val_res = validate_candidates_csv(cand_df.to_csv(index=False))
        if not val_res.is_valid or val_res.dataframe is None:
            return False, "Imported dataset rejected: " + "; ".join(val_res.errors)
        validated_df = val_res.dataframe
    else:
        val_res = None
        validated_df = None

    # Validate job & text fields for obvious PII
    jc = bundle.job_config
    for field_name in ("job_title", "job_description"):
        if detect_pii_in_text(str(jc.get(field_name, ""))):
            return False, f"Privacy violation: PII detected in imported '{field_name}'."

    # Validate every evaluation record via CandidateEvaluationSchema
    validated_evals: dict[str, CandidateEvaluationRecord] = {}
    for ev in bundle.evaluations:
        try:
            CandidateEvaluationSchema.model_validate(ev)
            rec = _dict_to_record(ev)
            validated_evals[rec.candidate_id] = rec
        except Exception as exc:
            return False, f"Invalid evaluation record for '{ev.get('candidate_id', '?')}': {exc}"

    # Apply validated bundle into state
    state["candidates_df"] = validated_df
    state["dataset_source_name"] = bundle.dataset_source_name or "Imported Session"
    state["validation_result"] = val_res
    state["dataset_signature"] = compute_dataset_signature(validated_df)

    state["job_title"] = str(jc.get("job_title", ""))
    state["job_description"] = str(jc.get("job_description", ""))
    state["min_experience"] = float(jc.get("min_experience", 0.0))
    state["degree_requirement"] = str(jc.get("degree_requirement", "Any"))
    state["max_shortlist"] = int(jc.get("max_shortlist", 0))
    state["score_threshold"] = float(jc.get("score_threshold", 60.0))
    state["extracted_must_have"] = list(jc.get("extracted_must_have", []))
    state["extracted_nice_to_have"] = list(jc.get("extracted_nice_to_have", []))
    state["approved_must_have"] = list(jc.get("approved_must_have", []))
    state["approved_nice_to_have"] = list(jc.get("approved_nice_to_have", []))

    st_cfg = bundle.settings
    if st_cfg.get("groq_model"):
        state["groq_model"] = str(st_cfg["groq_model"])
    if st_cfg.get("prompt_version"):
        state["prompt_version"] = str(st_cfg["prompt_version"])
    state["band_excellent_min"] = float(st_cfg.get("band_excellent_min", 90.0))
    state["band_strong_min"] = float(st_cfg.get("band_strong_min", 75.0))
    state["band_moderate_min"] = float(st_cfg.get("band_moderate_min", 60.0))
    state["review_status"] = dict(bundle.review_status)
    state["analysis_elapsed_sec"] = float(bundle.analysis_elapsed_sec)

    # Verify compatibility of imported evaluations against current prompts & hard filters
    compatible_evals: dict[str, CandidateEvaluationRecord] = {}
    prompt_ver = str(state.get("prompt_version", "v2"))
    current_prompt_hash = compute_prompt_content_hash(prompt_ver)

    if validated_df is not None and not validated_df.empty:
        f_res = apply_hard_filters(
            validated_df,
            min_experience=float(state["min_experience"]),
            degree_requirement=str(state["degree_requirement"]),
        )
        state["filter_result"] = f_res
        eligible_lookup = {str(r["candidate_id"]): r for _, r in f_res.eligible_df.iterrows()}
        for cid, rec in validated_evals.items():
            if cid in eligible_lookup:
                rec.cache_key = compute_evaluation_cache_key(
                    candidate_payload=extract_ai_safe_candidate_payload(eligible_lookup[cid]),
                    job_title=state["job_title"],
                    must_have_skills=state["approved_must_have"],
                    nice_to_have_skills=state["approved_nice_to_have"],
                    min_experience=state["min_experience"],
                    model_name=state["groq_model"],
                    prompt_version=prompt_ver,
                    prompt_content_hash=current_prompt_hash,
                )
                compatible_evals[cid] = rec

        state["evaluations"] = compatible_evals
        state["failed_evaluations"] = {
            k: v for k, v in bundle.failed_evaluations.items() if k in eligible_lookup
        }
        state["results_df"] = build_ranked_results_dataframe(
            eligible_df=f_res.eligible_df,
            evaluations=compatible_evals,
            review_status_map=state["review_status"],
            band_thresholds=(
                state["band_excellent_min"],
                state["band_strong_min"],
                state["band_moderate_min"],
            ),
        )
        state["analysis_signature"] = compute_analysis_config_signature(state)
        state["analysis_completed_count"] = len(compatible_evals)
        state["analysis_status"] = (
            "completed"
            if compatible_evals and len(compatible_evals) == f_res.eligible_count
            else ("partial" if compatible_evals else "idle")
        )
    else:
        invalidate_analysis_results(state)

    # Persist imported session into SQLite if local persistence enabled
    ws = sanitize_workspace_id(workspace_id or state.get("workspace_id"))
    if is_local_persistence_enabled():
        db = store or PersistenceStore()
        db.save_workspace_state(ws, state)
        sig = str(state.get("analysis_signature", ""))
        for rec in state.get("evaluations", {}).values():
            db.save_single_evaluation(ws, rec, sig, current_prompt_hash)
        for f_cid, f_err in state.get("failed_evaluations", {}).items():
            db.save_failed_evaluation(ws, f_cid, f_err, sig)

    return True, (
        f"Imported session: {len(validated_df) if validated_df is not None else 0} candidates "
        f"and {len(state.get('evaluations', {}))} evaluations."
    )
