"""CSV validation, schema enforcement, and privacy protection for TalentMatch AI."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import BinaryIO

import pandas as pd

REQUIRED_COLUMNS: tuple[str, ...] = (
    "candidate_id",
    "degree",
    "experience_years",
    "skills",
    "projects",
    "certifications",
)

# Strict allowlist of candidate fields permitted in Groq AI scoring prompts.
# candidate_id and degree are intentionally excluded from AI prompts.
AI_ALLOWED_COLUMNS: tuple[str, ...] = (
    "skills",
    "experience_years",
    "projects",
    "certifications",
)

PROHIBITED_ATTRIBUTE_BASES: tuple[str, ...] = (
    "name",
    "first_name",
    "last_name",
    "full_name",
    "candidate_name",
    "applicant_name",
    "age",
    "date_of_birth",
    "dob",
    "birth_date",
    "gender",
    "sex",
    "photo",
    "photograph",
    "profile_picture",
    "picture",
    "avatar",
    "headshot",
    "race",
    "ethnicity",
    "religion",
    "marital_status",
    "disability",
    "phone",
    "phone_number",
    "mobile",
    "telephone",
    "email",
    "email_address",
    "e_mail",
    "address",
    "home_address",
    "street_address",
    "ssn",
    "social_security",
    "nationality",
    "citizenship",
)

MAX_TEXT_FIELD_LENGTH = 2000
MAX_EXPERIENCE_YEARS = 60.0

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_LINKEDIN_RE = re.compile(r"linkedin\.com/in/[A-Za-z0-9\-_%]+", re.IGNORECASE)
_SELF_ID_RE = re.compile(r"\bmy name is\s+[A-Za-z]+\b", re.IGNORECASE)


@dataclass
class ValidationResult:
    """Structured result of CSV validation and privacy checks."""

    is_valid: bool
    dataframe: pd.DataFrame | None = None
    errors: list[str] = field(default_factory=list)
    privacy_violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, int | list[str]] = field(default_factory=dict)


def _normalize_column_name(col: str) -> str:
    """Normalize harmless whitespace and capitalization in column headers."""
    cleaned = re.sub(r"[\s\-]+", "_", str(col).strip().lower())
    return re.sub(r"_+", "_", cleaned).strip("_")


def _detect_prohibited_columns(raw_columns: list[str]) -> list[str]:
    """Identify any column headers that correspond to prohibited personal attributes."""
    flagged: list[str] = []
    for raw_col in raw_columns:
        norm = _normalize_column_name(raw_col)
        if norm in PROHIBITED_ATTRIBUTE_BASES:
            flagged.append(str(raw_col).strip())
            continue
        tokens = set(norm.split("_"))
        if any(
            base in tokens
            for base in (
                "name",
                "email",
                "phone",
                "mobile",
                "telephone",
                "gender",
                "sex",
                "age",
                "dob",
                "birthdate",
                "race",
                "ethnicity",
                "religion",
                "marital",
                "photo",
                "photograph",
                "avatar",
                "headshot",
                "disability",
                "address",
                "ssn",
                "nationality",
                "citizenship",
            )
        ):
            # Exclude legitimate technical words if any; candidate_id is allowed
            if norm != "candidate_id":
                flagged.append(str(raw_col).strip())
    return flagged


def detect_pii_in_text(text: str) -> list[str]:
    """Detect obvious personal or confidential patterns inside text fields."""
    findings: list[str] = []
    if _EMAIL_RE.search(text):
        findings.append("email address pattern")
    if _PHONE_RE.search(text):
        findings.append("phone number pattern")
    if _SSN_RE.search(text):
        findings.append("SSN-like pattern")
    if _LINKEDIN_RE.search(text):
        findings.append("personal profile URL pattern")
    if _SELF_ID_RE.search(text):
        findings.append("self-identifying name phrase")
    return findings


def validate_candidates_csv(source: bytes | str | BinaryIO) -> ValidationResult:
    """Validate an uploaded or local CSV file against schema and privacy rules."""
    errors: list[str] = []
    privacy_violations: list[str] = []
    warnings: list[str] = []

    try:
        if isinstance(source, bytes):
            if len(source.strip()) == 0:
                return ValidationResult(
                    is_valid=False,
                    errors=["The uploaded CSV file is empty."],
                )
            text_stream = io.StringIO(source.decode("utf-8-sig"))
        elif isinstance(source, str):
            if len(source.strip()) == 0:
                return ValidationResult(
                    is_valid=False,
                    errors=["The CSV file is empty."],
                )
            text_stream = io.StringIO(source)
        else:
            raw_bytes = source.read()
            if isinstance(raw_bytes, str):
                raw_bytes = raw_bytes.encode("utf-8")
            if len(raw_bytes.strip()) == 0:
                return ValidationResult(
                    is_valid=False,
                    errors=["The uploaded CSV file is empty."],
                )
            text_stream = io.StringIO(raw_bytes.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return ValidationResult(
            is_valid=False,
            errors=["File encoding error: CSV must be UTF-8 encoded."],
        )

    try:
        df = pd.read_csv(
            text_stream,
            dtype=str,
            keep_default_na=False,
            on_bad_lines="error",
        )
    except pd.errors.EmptyDataError:
        return ValidationResult(
            is_valid=False,
            errors=["The CSV file contains no data or headers."],
        )
    except pd.errors.ParserError as exc:
        return ValidationResult(
            is_valid=False,
            errors=[f"Malformed CSV record detected: {exc}"],
        )
    except Exception as exc:
        return ValidationResult(
            is_valid=False,
            errors=[f"Unable to parse CSV file: {exc}"],
        )

    if df.empty:
        return ValidationResult(
            is_valid=False,
            errors=["The CSV file contains headers but zero candidate rows."],
        )

    raw_columns = list(df.columns)
    prohibited = _detect_prohibited_columns(raw_columns)
    if prohibited:
        privacy_violations.append(
            "Privacy violation: prohibited personal-attribute column(s) detected: "
            + ", ".join(prohibited)
            + ". Remove personal attributes before uploading."
        )
        return ValidationResult(
            is_valid=False,
            errors=privacy_violations.copy(),
            privacy_violations=privacy_violations,
        )

    # Normalize harmless whitespace & capitalization in column headers
    normalized_cols = [_normalize_column_name(c) for c in raw_columns]
    if len(set(normalized_cols)) != len(normalized_cols):
        return ValidationResult(
            is_valid=False,
            errors=["Duplicate column headers detected after normalizing whitespace and case."],
        )
    df.columns = normalized_cols

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        errors.append(
            "Missing required column(s): " + ", ".join(missing_cols) + "."
        )
        return ValidationResult(is_valid=False, errors=errors)

    extra_cols = [col for col in df.columns if col not in REQUIRED_COLUMNS]
    if extra_cols:
        warnings.append(
            "Non-standard columns ignored for AI evaluation: " + ", ".join(extra_cols)
        )

    # Keep only mandatory schema columns in canonical order
    df = df[list(REQUIRED_COLUMNS)].copy()

    # Trim harmless whitespace across string columns
    for col in REQUIRED_COLUMNS:
        df[col] = df[col].astype(str).str.strip()

    # Check missing/empty values
    for col in REQUIRED_COLUMNS:
        empty_rows = df.index[df[col] == ""].tolist()
        if empty_rows:
            row_nums = ", ".join(str(idx + 2) for idx in empty_rows[:5])
            suffix = "..." if len(empty_rows) > 5 else ""
            errors.append(
                f"Missing value(s) in column '{col}' at CSV line(s): {row_nums}{suffix}."
            )

    # Duplicate candidate IDs (case-insensitive check)
    id_upper = df["candidate_id"].str.upper()
    dup_ids = df.loc[id_upper.duplicated(keep=False), "candidate_id"].unique().tolist()
    if dup_ids:
        errors.append(
            "Duplicate candidate_id value(s) detected: " + ", ".join(dup_ids[:10])
        )

    # Experience numeric validation
    exp_numeric = pd.to_numeric(df["experience_years"], errors="coerce")
    invalid_exp_mask = exp_numeric.isna()
    if invalid_exp_mask.any():
        bad_rows = ", ".join(str(i + 2) for i in df.index[invalid_exp_mask].tolist()[:5])
        errors.append(
            f"Invalid non-numeric experience_years at CSV line(s): {bad_rows}."
        )
    else:
        neg_mask = exp_numeric < 0
        if neg_mask.any():
            bad_rows = ", ".join(str(i + 2) for i in df.index[neg_mask].tolist()[:5])
            errors.append(
                f"Negative experience_years is not permitted (CSV line(s): {bad_rows})."
            )
        too_high_mask = exp_numeric > MAX_EXPERIENCE_YEARS
        if too_high_mask.any():
            bad_rows = ", ".join(str(i + 2) for i in df.index[too_high_mask].tolist()[:5])
            errors.append(
                f"Unrealistic experience_years (> {MAX_EXPERIENCE_YEARS}) at CSV line(s): {bad_rows}."
            )

    # Text length, control chars, and PII scanning
    for col in ("candidate_id", "degree", "skills", "projects", "certifications"):
        too_long = df[col].str.len() > MAX_TEXT_FIELD_LENGTH
        if too_long.any():
            bad_rows = ", ".join(str(i + 2) for i in df.index[too_long].tolist()[:5])
            errors.append(
                f"Excessively large text in '{col}' (> {MAX_TEXT_FIELD_LENGTH} chars) at CSV line(s): {bad_rows}."
            )
        has_ctrl = df[col].str.contains(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", regex=True)
        if has_ctrl.any():
            bad_rows = ", ".join(str(i + 2) for i in df.index[has_ctrl].tolist()[:5])
            errors.append(
                f"Malformed control characters in '{col}' at CSV line(s): {bad_rows}."
            )

    for idx, row in df.iterrows():
        for col in ("degree", "skills", "projects", "certifications"):
            pii_hits = detect_pii_in_text(row[col])
            if pii_hits:
                msg = (
                    f"Privacy violation at CSV line {idx + 2} ({row['candidate_id']}, '{col}'): "
                    f"detected {', '.join(pii_hits)}."
                )
                privacy_violations.append(msg)
                errors.append(msg)

    if errors:
        return ValidationResult(
            is_valid=False,
            errors=errors,
            privacy_violations=privacy_violations,
            warnings=warnings,
        )

    df["experience_years"] = exp_numeric.astype(float)

    summary: dict[str, int | list[str]] = {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "unique_degrees": int(df["degree"].nunique()),
        "columns": list(df.columns),
    }

    return ValidationResult(
        is_valid=True,
        dataframe=df,
        errors=[],
        privacy_violations=[],
        warnings=warnings,
        summary=summary,
    )


def extract_ai_safe_candidate_payload(row: pd.Series | dict) -> dict[str, str | float]:
    """Return strictly allowlisted candidate fields safe to send to Groq."""
    return {
        "skills": str(row["skills"]),
        "experience_years": float(row["experience_years"]),
        "projects": str(row["projects"]),
        "certifications": str(row["certifications"]),
    }
