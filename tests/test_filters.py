"""Tests for Pandas deterministic hard filtering (T08, T09, T12)."""

import pandas as pd

from core.data_processor import apply_hard_filters, filter_candidates_view


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"candidate_id": "CAN-001", "degree": "Associate in IT", "experience_years": 1.0, "skills": "Linux", "projects": "Lab", "certifications": "none"},
            {"candidate_id": "CAN-002", "degree": "B.S. Computer Science", "experience_years": 2.5, "skills": "Python; SQL", "projects": "API", "certifications": "none"},
            {"candidate_id": "CAN-003", "degree": "M.S. Data Science", "experience_years": 4.0, "skills": "Python; ML", "projects": "Model", "certifications": "AWS"},
            {"candidate_id": "CAN-004", "degree": "Ph.D. Machine Learning", "experience_years": 6.0, "skills": "PyTorch", "projects": "Research", "certifications": "none"},
        ]
    )


def test_t08_minimum_experience_filter():
    """T08: Minimum experience filter excludes candidates below threshold with reasons."""
    df = _sample_df()
    res = apply_hard_filters(df, min_experience=3.0, degree_requirement="Any")
    assert res.total_count == 4
    assert res.eligible_count == 2
    assert res.excluded_count == 2
    assert list(res.eligible_df["candidate_id"]) == ["CAN-003", "CAN-004"]
    assert all("below minimum" in rec["exclusion_reason"].lower() for rec in res.exclusion_records)


def test_t09_degree_filter():
    """T09: Degree hierarchy filter enforces Bachelor's or Master's requirements accurately."""
    df = _sample_df()
    res_bach = apply_hard_filters(df, min_experience=0.0, degree_requirement="Bachelor's or higher")
    assert list(res_bach.eligible_df["candidate_id"]) == ["CAN-002", "CAN-003", "CAN-004"]

    res_mast = apply_hard_filters(df, min_experience=0.0, degree_requirement="Master's or higher")
    assert list(res_mast.eligible_df["candidate_id"]) == ["CAN-003", "CAN-004"]


def test_t12_no_eligible_candidates():
    """T12: Strict filters yielding zero eligible candidates return empty eligible_df cleanly."""
    df = _sample_df()
    res = apply_hard_filters(df, min_experience=10.0, degree_requirement="Ph.D. / Doctorate")
    assert res.eligible_count == 0
    assert res.excluded_count == 4
    assert res.eligible_df.empty


def test_candidate_view_search_and_filter():
    """Candidate browsing search and filters operate accurately."""
    df = _sample_df()
    view = filter_candidates_view(df, search_id="can-002")
    assert len(view) == 1
    assert view.iloc[0]["candidate_id"] == "CAN-002"
