"""Tests for Responsible AI checks: identical profiles, stability test, and privacy verification (T17, T18)."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock
import pandas as pd

from core.groq_client import GroqClient
from core.responsible_ai import (
    HUMAN_OVERSIGHT_STATEMENT,
    find_identical_qualification_pair,
    run_identical_pair_test,
    run_stability_test,
    verify_ai_payload_privacy,
)


def _mock_eval_response(must_score: int = 44) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "must_have_score": must_score,
                            "nice_to_have_score": 10,
                            "experience_score": 16,
                            "projects_score": 8,
                            "certifications_score": 4,
                            "matched_skills": ["Python", "SQL"],
                            "missing_skills": ["Docker"],
                            "strengths": ["Python APIs"],
                            "qualification_gaps": ["Docker missing"],
                            "justification": ["Matches Python and SQL.", "Docker requires verification."],
                        }
                    )
                )
            )
        ]
    )


def test_t18_same_candidate_evaluated_twice_stability():
    """T18: Evaluating same candidate twice uncached checks score stability within 5-point tolerance."""
    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = [
        _mock_eval_response(44),
        _mock_eval_response(42),
    ]
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    row = {
        "candidate_id": "CAN-001",
        "degree": "B.S. CS",
        "experience_years": 4.0,
        "skills": "Python; SQL",
        "projects": "FastAPI service",
        "certifications": "AWS",
    }
    res = run_stability_test(client, row, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0)
    assert res.score_run_1 == 82.0
    assert res.score_run_2 == 80.0
    assert res.abs_difference == 2.0
    assert res.within_tolerance is True
    assert mock_sdk.chat.completions.create.call_count == 2


def test_t17_controlled_identical_pair_in_dataset():
    """T17: Synthetic dataset contains identical qualification pair and identical pair test passes."""
    from pathlib import Path

    df = pd.read_csv(Path(__file__).resolve().parents[1] / "data" / "candidates.csv")
    pair = find_identical_qualification_pair(df)
    assert pair is not None
    r1, r2 = pair
    assert r1["candidate_id"] != r2["candidate_id"]

    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = [
        _mock_eval_response(45),
        _mock_eval_response(45),
    ]
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    pair_res = run_identical_pair_test(client, r1, r2, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0)
    assert pair_res.qualifications_identical is True
    assert pair_res.abs_difference == 0.0
    assert pair_res.within_tolerance is True


def test_privacy_audit_and_human_oversight():
    """Privacy audit excludes candidate_id/degree and oversight statement is preserved."""
    audit = verify_ai_payload_privacy(
        {
            "candidate_id": "CAN-001",
            "degree": "B.S. CS",
            "experience_years": 3.0,
            "skills": "Python",
            "projects": "API",
            "certifications": "none",
        }
    )
    assert "candidate_id" in audit["excluded_fields"]
    assert "degree" in audit["excluded_fields"]
    assert "human reviewers" in HUMAN_OVERSIGHT_STATEMENT.lower()
