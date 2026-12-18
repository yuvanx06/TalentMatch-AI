"""Tests for Pandas scoring, ranking, comparison, export, session state, and V1 vs V2 prompts (T17, T20-T24)."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock
import pandas as pd

from core.ai_engine import CandidateEvaluationRecord, evaluate_candidate
from core.groq_client import GroqClient
from core.scoring_engine import (
    build_ranked_results_dataframe,
    calculate_final_score,
    compare_two_candidates,
)
from core.session_state import (
    NAV_PAGES,
    init_session_state,
    invalidate_if_stale,
    set_active_dataset,
)


def _eval_rec(cid: str, must: int, nice: int, exp: int, proj: int, cert: int, nice_app: bool = True) -> CandidateEvaluationRecord:
    return CandidateEvaluationRecord(
        candidate_id=cid,
        must_have_score=must,
        nice_to_have_score=nice,
        experience_score=exp,
        projects_score=proj,
        certifications_score=cert,
        matched_skills=["Python", "SQL"],
        missing_skills=["Docker"],
        strengths=["Solid Python backend"],
        qualification_gaps=["Docker missing"],
        justification=["Strong Python and SQL match.", "Docker requires verification."],
        nice_to_have_applicable=nice_app,
        prompt_version="v2",
        model_used="llama-3.3-70b-versatile",
    )


def test_local_score_calculation_and_absent_nice_to_have():
    """Pandas/local calculation enforces 0-100 range and consistent scaling when nice-to-have is absent."""
    assert calculate_final_score(45, 10, 18, 9, 5, nice_to_have_applicable=True) == 87.0
    # When nice_to_have is absent: 85/85 -> 100.0
    assert calculate_final_score(50, 0, 20, 10, 5, nice_to_have_applicable=False) == 100.0


def test_t17_t20_t21_ranking_comparison_and_export():
    """T17, T20, T21: Equal ranks for equal scores, side-by-side comparison, and CSV export."""
    eligible_df = pd.DataFrame(
        [
            {"candidate_id": "CAN-059", "degree": "B.S. CS", "experience_years": 3.0, "skills": "Python; SQL", "projects": "API", "certifications": "AWS"},
            {"candidate_id": "CAN-060", "degree": "B.S. CS", "experience_years": 3.0, "skills": "Python; SQL", "projects": "API", "certifications": "AWS"},
            {"candidate_id": "CAN-003", "degree": "M.S. CS", "experience_years": 6.0, "skills": "Python; SQL; Docker", "projects": "EKS", "certifications": "AWS"},
        ]
    )
    evals = {
        "CAN-059": _eval_rec("CAN-059", 40, 10, 16, 8, 4),  # 78
        "CAN-060": _eval_rec("CAN-060", 40, 10, 16, 8, 4),  # 78
        "CAN-003": _eval_rec("CAN-003", 48, 14, 19, 9, 5),  # 95
    }
    ranked = build_ranked_results_dataframe(eligible_df, evals)
    assert list(ranked["candidate_id"]) == ["CAN-003", "CAN-059", "CAN-060"]
    assert list(ranked["rank"]) == [1, 2, 2]

    # T20: CSV export
    csv_out = ranked.drop(columns=["matched_skills", "missing_skills", "strengths", "qualification_gaps"]).to_csv(index=False)
    assert "CAN-003" in csv_out
    assert "95.0" in csv_out

    # T17 & T21: Identical profile comparison
    comp = compare_two_candidates(ranked, "CAN-059", "CAN-060")
    assert comp["identical_qualifications"] is True
    assert comp["abs_score_difference"] == 0.0
    assert comp["shared_matched_skills"] == ["Python", "SQL"]


def test_t22_t23_navigation_persistence_and_stale_invalidation():
    """T22 & T23: Session state persists across page switches and invalidates stale results when inputs change."""
    state: dict = {}
    init_session_state(state)
    df = pd.DataFrame(
        [{"candidate_id": "CAN-001", "degree": "B.S. CS", "experience_years": 3.0, "skills": "Python", "projects": "API", "certifications": "none"}]
    )
    set_active_dataset(state, df, "demo.csv")
    state["job_title"] = "Python Developer"
    state["approved_must_have"] = ["Python"]
    from core.session_state import compute_analysis_config_signature

    state["evaluations"] = {"CAN-001": _eval_rec("CAN-001", 40, 0, 15, 8, 0, nice_app=False)}
    state["results_df"] = build_ranked_results_dataframe(df, state["evaluations"])
    state["analysis_signature"] = compute_analysis_config_signature(state)

    # T22: Switching navigation page preserves results
    state["current_page"] = NAV_PAGES[4]
    assert invalidate_if_stale(state) is False
    assert not state["results_df"].empty

    # T23: Changing approved skills invalidates stale results
    state["approved_must_have"] = ["Python", "Kubernetes"]
    assert invalidate_if_stale(state) is True
    assert state["results_df"].empty
    assert state["evaluations"] == {}


def test_t24_prompt_v1_vs_v2_templates():
    """T24: Prompt V1 and V2 templates both execute cleanly and V2 includes explicit scoring anchors."""
    prompts_seen = {}

    def fake_create(**kwargs):
        content = kwargs["messages"][1]["content"]
        ver = "v2" if "EXPLICIT SCORING ANCHORS" in content else "v1"
        prompts_seen[ver] = content
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps(
                            {
                                "must_have_score": 42,
                                "nice_to_have_score": 10,
                                "experience_score": 16,
                                "projects_score": 8,
                                "certifications_score": 4,
                                "matched_skills": ["Python", "SQL"],
                                "missing_skills": ["Docker"],
                                "strengths": ["Python APIs"],
                                "qualification_gaps": ["Docker missing"],
                                "justification": ["Matches Python and SQL.", "Docker needs verification."],
                            }
                        )
                    )
                )
            ]
        )

    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = fake_create
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    row = {
        "candidate_id": "CAN-001",
        "degree": "B.S. CS",
        "experience_years": 3.0,
        "skills": "Python; SQL",
        "projects": "FastAPI service",
        "certifications": "AWS",
    }
    r_v1 = evaluate_candidate(client, row, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0, prompt_version="v1")
    r_v2 = evaluate_candidate(client, row, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0, prompt_version="v2")
    assert r_v1.prompt_version == "v1"
    assert r_v2.prompt_version == "v2"
    assert "EXPLICIT SCORING ANCHORS" in prompts_seen["v2"]
    assert "EXPLICIT SCORING ANCHORS" not in prompts_seen["v1"]


def test_configurable_score_bands():
    """Custom band thresholds accurately classify candidate match indicators."""
    from core.scoring_engine import classify_score_band

    assert classify_score_band(88.0, excellent_min=85.0, strong_min=70.0, moderate_min=55.0) == "Excellent documented match"
    assert classify_score_band(72.0, excellent_min=85.0, strong_min=70.0, moderate_min=55.0) == "Strong documented match"
