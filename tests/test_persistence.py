"""Tests for SQLite persistent storage, browser refresh restoration, workspace isolation, and JSON export/import."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pandas as pd

from core.ai_engine import CandidateEvaluationRecord, compute_evaluation_cache_key, compute_prompt_content_hash
from core.data_validator import extract_ai_safe_candidate_payload, validate_candidates_csv
from core.evaluation_runner import execute_evaluation_queue, get_pending_candidate_ids
from core.groq_client import GroqClient
from core.persistence import (
    PersistenceStore,
    export_session_json,
    import_session_json,
    is_local_persistence_enabled,
    restore_workspace_into_state,
)
from core.session_state import (
    compute_analysis_config_signature,
    init_session_state,
    persist_current_state,
    set_active_dataset,
)


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"candidate_id": "CAN-001", "degree": "B.S. CS", "experience_years": 4.0, "skills": "Python; SQL; FastAPI", "projects": "Built REST APIs", "certifications": "AWS"},
            {"candidate_id": "CAN-002", "degree": "B.Tech IT", "experience_years": 3.0, "skills": "Python; Django", "projects": "Built web app", "certifications": "none"},
            {"candidate_id": "CAN-003", "degree": "M.S. CS", "experience_years": 5.0, "skills": "Python; SQL; Docker", "projects": "Microservices", "certifications": "AWS"},
        ]
    )


def _make_record(cid: str, row: pd.Series, model: str = "openai/gpt-oss-20b") -> CandidateEvaluationRecord:
    key = compute_evaluation_cache_key(
        candidate_payload=extract_ai_safe_candidate_payload(row),
        job_title="Python Developer",
        must_have_skills=["Python", "SQL"],
        nice_to_have_skills=["Docker"],
        min_experience=2.0,
        model_name=model,
        prompt_version="v2",
    )
    return CandidateEvaluationRecord(
        candidate_id=cid,
        must_have_score=44,
        nice_to_have_score=10,
        experience_score=16,
        projects_score=8,
        certifications_score=4,
        matched_skills=["Python", "SQL"],
        missing_skills=["Docker"],
        strengths=["Python APIs"],
        qualification_gaps=["Docker missing"],
        justification=["Strong Python and SQL match.", "Docker requires verification."],
        nice_to_have_applicable=True,
        prompt_version="v2",
        model_used=model,
        cache_key=key,
    )


def test_p01_to_p09_dataset_jd_shortlist_analytics_restore_without_groq_calls(tmp_path: Path):
    """Tests 1-9: Dataset, JD, evaluations, shortlist, and analytics survive refresh/restart with 0 Groq calls."""
    db_file = tmp_path / "test_tm.db"
    store = PersistenceStore(db_path=db_file)
    ws = "ws-refresh-test"

    # Initial session: load dataset, configure JD, save 2 of 3 evaluations
    s1: dict = {}
    init_session_state(s1)
    s1["workspace_id"] = ws
    s1["persistence_enabled"] = True
    s1["groq_model"] = "openai/gpt-oss-20b"
    df = _sample_df()
    set_active_dataset(s1, df, "demo.csv")
    s1["job_title"] = "Python Developer"
    s1["job_description"] = "Need Python, SQL, and Docker."
    s1["min_experience"] = 2.0
    s1["degree_requirement"] = "Bachelor's or higher"
    s1["approved_must_have"] = ["Python", "SQL"]
    s1["approved_nice_to_have"] = ["Docker"]
    s1["review_status"] = {"CAN-001": "Shortlisted for Review"}
    sig = compute_analysis_config_signature(s1)
    s1["analysis_signature"] = sig
    store.save_workspace_state(ws, s1)

    p_hash = compute_prompt_content_hash("v2")
    rec1 = _make_record("CAN-001", df.iloc[0])
    rec2 = _make_record("CAN-002", df.iloc[1])
    store.save_single_evaluation(ws, rec1, sig, p_hash)
    store.save_single_evaluation(ws, rec2, sig, p_hash)

    # Simulate browser refresh / server restart: brand new empty state + fresh PersistenceStore pointing to same SQLite file
    s2: dict = {}
    init_session_state(s2)
    store_restarted = PersistenceStore(db_path=db_file)
    with patch("core.groq_client.Groq") as mock_groq:
        info = restore_workspace_into_state(s2, ws, store=store_restarted)
        assert mock_groq.call_count == 0  # Zero Groq requests during restoration

    assert info["restored"] is True
    assert len(s2["candidates_df"]) == 3
    assert s2["job_title"] == "Python Developer"
    assert s2["approved_must_have"] == ["Python", "SQL"]
    assert len(s2["evaluations"]) == 2
    assert len(s2["results_df"]) == 2
    assert s2["results_df"].iloc[0]["review_status"] == "Shortlisted for Review" or "Shortlisted for Review" in s2["results_df"]["review_status"].tolist()
    assert get_pending_candidate_ids(s2["filter_result"].eligible_df, s2["evaluations"]) == ["CAN-003"]


def test_p10_incompatible_cached_results_invalidated(tmp_path: Path):
    """Test 10: Changing prompt hash or model invalidates incompatible stored evaluations."""
    db_file = tmp_path / "test_incompat.db"
    store = PersistenceStore(db_path=db_file)
    ws = "ws-incompat"

    s1: dict = {}
    init_session_state(s1)
    s1["workspace_id"] = ws
    s1["persistence_enabled"] = True
    s1["groq_model"] = "openai/gpt-oss-20b"
    df = _sample_df()
    set_active_dataset(s1, df, "demo.csv")
    s1["job_title"] = "Python Developer"
    s1["min_experience"] = 2.0
    s1["approved_must_have"] = ["Python", "SQL"]
    s1["approved_nice_to_have"] = ["Docker"]
    sig = compute_analysis_config_signature(s1)
    s1["analysis_signature"] = sig
    store.save_workspace_state(ws, s1)
    store.save_single_evaluation(ws, _make_record("CAN-001", df.iloc[0]), sig, "outdated_prompt_hash")

    # Simulate prompt template change on disk / hash mismatch
    s2: dict = {}
    init_session_state(s2)
    info = restore_workspace_into_state(s2, ws, store=store)
    assert info["incompatible_cleared"] is True
    assert s2["evaluations"] == {}
    assert s2["results_df"].empty
    assert "invalidated" in s2["_restored_warning"].lower()


def test_p11_resume_pending_after_restore(tmp_path: Path):
    """Test 11: Pending candidates resume without re-evaluating already restored candidates."""
    db_file = tmp_path / "test_resume.db"
    store = PersistenceStore(db_path=db_file)
    ws = "ws-resume"

    s1: dict = {}
    init_session_state(s1)
    s1["workspace_id"] = ws
    s1["persistence_enabled"] = True
    s1["groq_model"] = "openai/gpt-oss-20b"
    df = _sample_df()
    set_active_dataset(s1, df, "demo.csv")
    s1["job_title"] = "Python Developer"
    s1["min_experience"] = 2.0
    s1["approved_must_have"] = ["Python", "SQL"]
    s1["approved_nice_to_have"] = ["Docker"]
    sig = compute_analysis_config_signature(s1)
    s1["analysis_signature"] = sig
    store.save_workspace_state(ws, s1)
    store.save_single_evaluation(ws, _make_record("CAN-001", df.iloc[0]), sig, compute_prompt_content_hash("v2"))

    # Restore in fresh state
    s2: dict = {}
    init_session_state(s2)
    restore_workspace_into_state(s2, ws, store=store)
    pending = get_pending_candidate_ids(s2["filter_result"].eligible_df, s2["evaluations"])
    assert pending == ["CAN-002", "CAN-003"]

    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "must_have_score": 45,
                            "nice_to_have_score": 12,
                            "experience_score": 17,
                            "projects_score": 8,
                            "certifications_score": 4,
                            "matched_skills": ["Python", "SQL", "Docker"],
                            "missing_skills": [],
                            "strengths": ["Microservices"],
                            "qualification_gaps": [],
                            "justification": ["Strong backend fit.", "Verify system scale."],
                        }
                    )
                )
            )
        ]
    )
    client = GroqClient(api_key="test_key", model="openai/gpt-oss-20b", sdk_client=mock_sdk)
    # Disable global DB write side effect on DEFAULT_DB_PATH during unit test
    s2["persistence_enabled"] = False
    summary = execute_evaluation_queue(s2, client, s2["filter_result"].eligible_df, pending)
    assert summary.succeeded == 3
    assert mock_sdk.chat.completions.create.call_count == 2  # Only CAN-002 and CAN-003 called!


def test_p12_export_import_session_and_reject_pii_or_secrets(tmp_path: Path):
    """Test 12: Portable JSON export/import restores valid sessions and rejects PII/credentials."""
    s1: dict = {}
    init_session_state(s1)
    df = _sample_df()
    s1["candidates_df"] = df
    s1["dataset_source_name"] = "demo.csv"
    s1["job_title"] = "Python Developer"
    s1["approved_must_have"] = ["Python", "SQL"]
    s1["approved_nice_to_have"] = ["Docker"]
    s1["evaluations"] = {"CAN-001": _make_record("CAN-001", df.iloc[0])}

    raw_export = export_session_json(s1)
    exported_obj = json.loads(raw_export.decode("utf-8"))
    assert "api_key" not in exported_obj
    assert "GROQ_API_KEY" not in raw_export.decode("utf-8")

    # Import into fresh state (with local persistence redirected to tmp_path)
    store = PersistenceStore(db_path=tmp_path / "import_test.db")
    s2: dict = {}
    init_session_state(s2)
    s2["persistence_enabled"] = True
    ok, msg = import_session_json(raw_export, s2, workspace_id="ws-imported", store=store)
    assert ok is True, msg
    assert len(s2["candidates_df"]) == 3
    assert "CAN-001" in s2["evaluations"]
    assert not s2["results_df"].empty

    # Reject prohibited personal column in imported JSON
    bad_pii = dict(exported_obj)
    bad_pii["candidates"] = [{**exported_obj["candidates"][0], "name": "Alice Smith"}]
    ok_pii, msg_pii = import_session_json(json.dumps(bad_pii).encode("utf-8"), s2, workspace_id="ws-imported", store=store)
    assert ok_pii is False
    assert "privacy" in msg_pii.lower() or "rejected" in msg_pii.lower()

    # Reject embedded API key injection
    bad_key = dict(exported_obj)
    bad_key["GROQ_API_KEY"] = "secret"
    ok_key, _ = import_session_json(json.dumps(bad_key).encode("utf-8"), s2, workspace_id="ws-imported", store=store)
    assert ok_key is False


def test_p13_p14_workspace_isolation_and_clear(tmp_path: Path):
    """Tests 13-14: Separate workspaces are isolated and clearing one never affects another."""
    db_file = tmp_path / "test_iso.db"
    store = PersistenceStore(db_path=db_file)

    s_a: dict = {}
    init_session_state(s_a)
    s_a["workspace_id"] = "ws-alpha"
    s_a["candidates_df"] = _sample_df()
    s_a["job_title"] = "Alpha Role"
    store.save_workspace_state("ws-alpha", s_a)
    store.save_single_evaluation("ws-alpha", _make_record("CAN-001", _sample_df().iloc[0]), "sig_a", "hash_a")

    s_b: dict = {}
    init_session_state(s_b)
    info_b = restore_workspace_into_state(s_b, "ws-beta", store=store)
    assert info_b["restored"] is False
    assert s_b["candidates_df"] is None
    assert s_b["job_title"] == ""
    assert s_b["evaluations"] == {}

    # Clear ws-alpha saved analysis; ws-alpha dataset remains, evaluations cleared
    store.clear_saved_analysis("ws-alpha", keep_dataset_and_jd=True)
    loaded_a = store.load_workspace("ws-alpha")
    assert loaded_a is not None
    assert loaded_a["evaluations"] == []
    assert loaded_a["workspace"]["job_title"] == "Alpha Role"


def test_cloud_mode_disables_shared_sqlite(monkeypatch):
    """Cloud environment flag disables shared SQLite persistence safely."""
    monkeypatch.setenv("TALENTMATCH_DISABLE_SHARED_DB", "1")
    assert is_local_persistence_enabled() is False
    s: dict = {}
    init_session_state(s)
    res = restore_workspace_into_state(s, "local-default")
    assert res["restored"] is False
    assert s["persistence_enabled"] is False
