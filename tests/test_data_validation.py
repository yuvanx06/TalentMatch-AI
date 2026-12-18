"""Tests for CSV validation, schema enforcement, and privacy guardrails (T01-T07)."""

from pathlib import Path
import pandas as pd

from core.data_validator import (
    AI_ALLOWED_COLUMNS,
    REQUIRED_COLUMNS,
    extract_ai_safe_candidate_payload,
    validate_candidates_csv,
)


def test_t01_valid_synthetic_csv_upload():
    """T01: Built-in 60-candidate synthetic CSV passes all schema and privacy checks."""
    csv_path = Path(__file__).resolve().parents[1] / "data" / "candidates.csv"
    result = validate_candidates_csv(csv_path.read_bytes())
    assert result.is_valid is True
    assert result.dataframe is not None
    assert len(result.dataframe) == 60
    assert list(result.dataframe.columns) == list(REQUIRED_COLUMNS)
    assert result.privacy_violations == []


def test_t02_empty_csv_upload():
    """T02: Empty CSV or header-only CSV is rejected."""
    empty_res = validate_candidates_csv(b"")
    assert empty_res.is_valid is False
    assert empty_res.errors

    header_only = b"candidate_id,degree,experience_years,skills,projects,certifications\n"
    header_res = validate_candidates_csv(header_only)
    assert header_res.is_valid is False


def test_t03_missing_required_column():
    """T03: CSV missing a mandatory column is rejected."""
    csv_data = (
        "candidate_id,degree,experience_years,skills,projects\n"
        "CAN-001,B.S. CS,3.0,Python; SQL,Built API\n"
    )
    res = validate_candidates_csv(csv_data)
    assert res.is_valid is False
    assert any("certifications" in err.lower() for err in res.errors)


def test_t04_csv_containing_name_column_rejected():
    """T04: CSV with a personal name column raises privacy violation and refuses processing."""
    csv_data = (
        "candidate_id,name,degree,experience_years,skills,projects,certifications\n"
        "CAN-001,Alice,B.S. CS,3.0,Python; SQL,Built API,none\n"
    )
    res = validate_candidates_csv(csv_data)
    assert res.is_valid is False
    assert res.privacy_violations
    assert "name" in res.privacy_violations[0].lower()


def test_t05_csv_containing_gender_or_age_rejected():
    """T05: CSV containing gender, age, email, or phone columns is rejected."""
    for bad_col, val in [("gender", "Female"), ("age", "28"), ("Email", "a@b.com"), ("profile_picture", "x.jpg")]:
        csv_data = (
            f"candidate_id,{bad_col},degree,experience_years,skills,projects,certifications\n"
            f"CAN-001,{val},B.S. CS,3.0,Python; SQL,Built API,none\n"
        )
        res = validate_candidates_csv(csv_data)
        assert res.is_valid is False
        assert res.privacy_violations


def test_t06_duplicate_candidate_id():
    """T06: Duplicate candidate IDs are detected and rejected."""
    csv_data = (
        "candidate_id,degree,experience_years,skills,projects,certifications\n"
        "CAN-001,B.S. CS,3.0,Python; SQL,Built API,none\n"
        "CAN-001,M.S. CS,4.0,Java; Spring,Built Gateway,none\n"
    )
    res = validate_candidates_csv(csv_data)
    assert res.is_valid is False
    assert any("duplicate" in err.lower() for err in res.errors)


def test_t07_invalid_or_negative_experience():
    """T07: Non-numeric or negative experience values are rejected."""
    neg_csv = (
        "candidate_id,degree,experience_years,skills,projects,certifications\n"
        "CAN-001,B.S. CS,-2.0,Python; SQL,Built API,none\n"
    )
    neg_res = validate_candidates_csv(neg_csv)
    assert neg_res.is_valid is False
    assert any("negative" in err.lower() for err in neg_res.errors)

    bad_type_csv = (
        "candidate_id,degree,experience_years,skills,projects,certifications\n"
        "CAN-001,B.S. CS,three,Python; SQL,Built API,none\n"
    )
    bad_res = validate_candidates_csv(bad_type_csv)
    assert bad_res.is_valid is False
    assert any("non-numeric" in err.lower() for err in bad_res.errors)


def test_whitespace_and_header_normalization():
    """Harmless whitespace and capitalization in headers are normalized cleanly."""
    csv_data = (
        " Candidate_ID , Degree , Experience_Years , Skills , Projects , Certifications \n"
        " CAN-010 , B.S. CS , 3.5 , Python; SQL , Built API , none \n"
    )
    res = validate_candidates_csv(csv_data)
    assert res.is_valid is True
    assert res.dataframe is not None
    assert res.dataframe.iloc[0]["candidate_id"] == "CAN-010"
    assert res.dataframe.iloc[0]["experience_years"] == 3.5


def test_pii_inside_text_field_blocked():
    """Obvious email/phone PII embedded inside text fields triggers a privacy error."""
    csv_data = (
        "candidate_id,degree,experience_years,skills,projects,certifications\n"
        "CAN-001,B.S. CS,3.0,Python; SQL,Contact me at dev@example.com,none\n"
    )
    res = validate_candidates_csv(csv_data)
    assert res.is_valid is False
    assert res.privacy_violations


def test_ai_payload_strict_allowlist():
    """Only allowlisted fields are extracted for Groq; candidate_id and degree are excluded."""
    row = pd.Series(
        {
            "candidate_id": "CAN-001",
            "degree": "M.S. Computer Science",
            "experience_years": 4.0,
            "skills": "Python; SQL",
            "projects": "API service",
            "certifications": "AWS",
        }
    )
    payload = extract_ai_safe_candidate_payload(row)
    assert tuple(payload.keys()) == AI_ALLOWED_COLUMNS
    assert "candidate_id" not in payload
    assert "degree" not in payload
