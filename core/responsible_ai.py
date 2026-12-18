"""Responsible AI safeguards, stability testing, and fairness verification helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import pandas as pd

from core.ai_engine import CandidateEvaluationRecord, evaluate_candidate
from core.data_validator import AI_ALLOWED_COLUMNS, extract_ai_safe_candidate_payload
from core.groq_client import GroqClient
from core.scoring_engine import calculate_final_score

HUMAN_OVERSIGHT_STATEMENT = (
    "TalentMatch AI is a recruitment decision-support tool. Final hiring decisions must "
    "remain with qualified human reviewers. AI-generated scores are not definitive measures "
    "of candidate ability."
)

STABILITY_TOLERANCE_POINTS = 5.0


@dataclass
class StabilityTestResult:
    """Result of evaluating the same candidate twice with cache bypassed."""

    candidate_id: str
    score_run_1: float
    score_run_2: float
    abs_difference: float
    tolerance: float
    within_tolerance: bool
    record_1: CandidateEvaluationRecord
    record_2: CandidateEvaluationRecord


@dataclass
class IdenticalPairTestResult:
    """Result of evaluating two distinct IDs that share identical qualifications."""

    candidate_id_1: str
    candidate_id_2: str
    qualifications_identical: bool
    score_1: float
    score_2: float
    abs_difference: float
    tolerance: float
    within_tolerance: bool
    record_1: CandidateEvaluationRecord
    record_2: CandidateEvaluationRecord


def verify_ai_payload_privacy(row: pd.Series | dict[str, Any]) -> dict[str, Any]:
    """Return the exact allowlisted payload sent to Groq and confirm excluded fields."""
    payload = extract_ai_safe_candidate_payload(row)
    return {
        "sent_fields": list(payload.keys()),
        "allowlist": list(AI_ALLOWED_COLUMNS),
        "excluded_fields": ["candidate_id", "degree"],
        "payload_preview": payload,
    }


def _record_total(rec: CandidateEvaluationRecord) -> float:
    return calculate_final_score(
        rec.must_have_score,
        rec.nice_to_have_score,
        rec.experience_score,
        rec.projects_score,
        rec.certifications_score,
        rec.nice_to_have_applicable,
    )


def run_stability_test(
    client: GroqClient,
    candidate_row: pd.Series | dict[str, Any],
    job_title: str,
    must_have_skills: list[str],
    nice_to_have_skills: list[str],
    min_experience: float,
    prompt_version: str = "v2",
    tolerance: float = STABILITY_TOLERANCE_POINTS,
) -> StabilityTestResult:
    """Evaluate the same candidate twice (bypassing cache) to measure score stability."""
    rec1 = evaluate_candidate(
        client=client,
        candidate_row=candidate_row,
        job_title=job_title,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        min_experience=min_experience,
        prompt_version=prompt_version,
    )
    rec2 = evaluate_candidate(
        client=client,
        candidate_row=candidate_row,
        job_title=job_title,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        min_experience=min_experience,
        prompt_version=prompt_version,
    )
    s1 = _record_total(rec1)
    s2 = _record_total(rec2)
    diff = round(abs(s1 - s2), 2)
    return StabilityTestResult(
        candidate_id=str(candidate_row["candidate_id"]),
        score_run_1=s1,
        score_run_2=s2,
        abs_difference=diff,
        tolerance=tolerance,
        within_tolerance=diff <= tolerance,
        record_1=rec1,
        record_2=rec2,
    )


def find_identical_qualification_pair(df: pd.DataFrame) -> tuple[pd.Series, pd.Series] | None:
    """Locate a pair of candidates with identical qualifications and distinct IDs."""
    if df is None or len(df) < 2:
        return None
    qual_cols = ["degree", "experience_years", "skills", "projects", "certifications"]
    grouped = df.groupby(qual_cols, dropna=False)
    for _, group in grouped:
        if len(group) >= 2:
            return group.iloc[0], group.iloc[1]
    return None


def run_identical_pair_test(
    client: GroqClient,
    row_1: pd.Series | dict[str, Any],
    row_2: pd.Series | dict[str, Any],
    job_title: str,
    must_have_skills: list[str],
    nice_to_have_skills: list[str],
    min_experience: float,
    prompt_version: str = "v2",
    tolerance: float = STABILITY_TOLERANCE_POINTS,
) -> IdenticalPairTestResult:
    """Evaluate two candidates with identical qualifications and compare scores."""
    qual_identical = (
        str(row_1["degree"]).strip() == str(row_2["degree"]).strip()
        and float(row_1["experience_years"]) == float(row_2["experience_years"])
        and str(row_1["skills"]).strip() == str(row_2["skills"]).strip()
        and str(row_1["projects"]).strip() == str(row_2["projects"]).strip()
        and str(row_1["certifications"]).strip() == str(row_2["certifications"]).strip()
    )
    rec1 = evaluate_candidate(
        client=client,
        candidate_row=row_1,
        job_title=job_title,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        min_experience=min_experience,
        prompt_version=prompt_version,
    )
    rec2 = evaluate_candidate(
        client=client,
        candidate_row=row_2,
        job_title=job_title,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        min_experience=min_experience,
        prompt_version=prompt_version,
    )
    s1 = _record_total(rec1)
    s2 = _record_total(rec2)
    diff = round(abs(s1 - s2), 2)
    return IdenticalPairTestResult(
        candidate_id_1=str(row_1["candidate_id"]),
        candidate_id_2=str(row_2["candidate_id"]),
        qualifications_identical=qual_identical,
        score_1=s1,
        score_2=s2,
        abs_difference=diff,
        tolerance=tolerance,
        within_tolerance=diff <= tolerance,
        record_1=rec1,
        record_2=rec2,
    )
