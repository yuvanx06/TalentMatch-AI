"""AI engine for skill extraction, candidate evaluation, and Pydantic validation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError, field_validator

from core.data_validator import extract_ai_safe_candidate_payload
from core.groq_client import GroqClient, GroqResponseError

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"

RUBRIC_MAX_POINTS = {
    "must_have_score": 50,
    "nice_to_have_score": 15,
    "experience_score": 20,
    "projects_score": 10,
    "certifications_score": 5,
}
RUBRIC_SIGNATURE = "50-15-20-10-5"


def load_prompt_template(filename: str) -> str:
    """Load a prompt template from the centralized prompts/ directory."""
    path = PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def compute_prompt_content_hash(prompt_version: str = "v2") -> str:
    """Return SHA-256 hash of the active scoring + skill extraction prompt files."""
    scoring_file = (
        "candidate_scoring_v1.txt" if prompt_version == "v1" else "candidate_scoring_v2.txt"
    )
    scoring_text = load_prompt_template(scoring_file)
    extract_text = load_prompt_template("skill_extraction.txt")
    combined = f"{prompt_version}\n{scoring_text}\n---\n{extract_text}".encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def normalize_skill_list(skills: list[str]) -> list[str]:
    """Deduplicate skills case-insensitively while preserving clean formatting."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in skills:
        text = " ".join(str(item).strip().split())
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class ExtractedSkillsSchema(BaseModel):
    """Validated skill extraction payload returned by Groq."""

    job_title: str = Field(default="")
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)

    @field_validator("must_have_skills", "nice_to_have_skills", mode="before")
    @classmethod
    def _clean_skills(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("Skill lists must be JSON arrays.")
        return normalize_skill_list([str(v) for v in value])


class CandidateEvaluationSchema(BaseModel):
    """Validated component-level candidate evaluation returned by Groq."""

    must_have_score: int = Field(..., ge=0, le=50)
    nice_to_have_score: int = Field(..., ge=0, le=15)
    experience_score: int = Field(..., ge=0, le=20)
    projects_score: int = Field(..., ge=0, le=10)
    certifications_score: int = Field(..., ge=0, le=5)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    qualification_gaps: list[str] = Field(default_factory=list)
    justification: list[str] = Field(..., min_length=2, max_length=2)

    @field_validator("matched_skills", "missing_skills", "strengths", "qualification_gaps", mode="before")
    @classmethod
    def _clean_str_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            # Lossless split if returned as semicolon/comma-separated string
            parts = [p.strip() for p in value.replace(";", ",").split(",") if p.strip()]
            return normalize_skill_list(parts)
        if not isinstance(value, list):
            raise ValueError("Field must be a list of strings.")
        return normalize_skill_list([str(v) for v in value])

    @field_validator("justification", mode="before")
    @classmethod
    def _validate_two_line_justification(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            lines = [line.strip() for line in value.splitlines() if line.strip()]
        elif isinstance(value, list):
            lines = [str(line).strip() for line in value if str(line).strip()]
        else:
            raise ValueError("justification must be a list of two strings.")

        if len(lines) < 2:
            raise ValueError("justification must contain exactly 2 concise lines.")
        return lines[:2]


@dataclass
class SkillExtractionResult:
    """Result wrapper for job description skill extraction."""

    job_title: str
    must_have_skills: list[str]
    nice_to_have_skills: list[str]
    has_clear_skills: bool
    warning_message: str = ""


@dataclass
class CandidateEvaluationRecord:
    """Complete local evaluation record associating AI output with candidate_id."""

    candidate_id: str
    must_have_score: int
    nice_to_have_score: int
    experience_score: int
    projects_score: int
    certifications_score: int
    matched_skills: list[str]
    missing_skills: list[str]
    strengths: list[str]
    qualification_gaps: list[str]
    justification: list[str]
    nice_to_have_applicable: bool = True
    prompt_version: str = "v2"
    model_used: str = ""
    cache_key: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_sec: float = 0.0
    corrective_retried: bool = False


def extract_skills_from_jd(
    client: GroqClient,
    job_title: str,
    job_description: str,
) -> SkillExtractionResult:
    """Extract must-have and nice-to-have skills from a job description using Groq."""
    cleaned_jd = (job_description or "").strip()
    if len(cleaned_jd) < 15:
        return SkillExtractionResult(
            job_title=job_title.strip(),
            must_have_skills=[],
            nice_to_have_skills=[],
            has_clear_skills=False,
            warning_message=(
                "The job description is too short or unclear to extract skills. "
                "Please enter clear technical and role requirements."
            ),
        )

    template = load_prompt_template("skill_extraction.txt")
    prompt = template.format(
        job_title=job_title.strip() or "Untitled Role",
        job_description=cleaned_jd,
    )

    raw_json = client.chat_json(
        system_prompt="You are a strict JSON skill extraction assistant.",
        user_prompt=prompt,
        temperature=0.0,
        max_tokens=1000,
        estimated_tokens=700,
    )

    try:
        validated = ExtractedSkillsSchema.model_validate(raw_json)
    except ValidationError as exc:
        raise GroqResponseError(f"Skill extraction schema validation failed: {exc}") from exc

    must_lower = {s.lower() for s in validated.must_have_skills}
    nice_filtered = [s for s in validated.nice_to_have_skills if s.lower() not in must_lower]

    has_clear = len(validated.must_have_skills) > 0 or len(nice_filtered) > 0
    warning = ""
    if not has_clear:
        warning = (
            "No clear job-relevant skills could be extracted from this job description. "
            "Please clarify the required technical skills before running candidate scoring."
        )

    return SkillExtractionResult(
        job_title=validated.job_title.strip() or job_title.strip(),
        must_have_skills=validated.must_have_skills,
        nice_to_have_skills=nice_filtered,
        has_clear_skills=has_clear,
        warning_message=warning,
    )


def compute_evaluation_cache_key(
    candidate_payload: dict[str, Any],
    job_title: str,
    must_have_skills: list[str],
    nice_to_have_skills: list[str],
    min_experience: float,
    model_name: str,
    prompt_version: str,
    rubric_signature: str = RUBRIC_SIGNATURE,
    prompt_content_hash: str | None = None,
) -> str:
    """Compute a deterministic cache key from allowlisted qualifications and job config."""
    resolved_prompt_hash = prompt_content_hash or compute_prompt_content_hash(prompt_version)
    normalized_payload = {
        "skills": "; ".join(
            sorted(s.strip().lower() for s in str(candidate_payload.get("skills", "")).split(";") if s.strip())
        ),
        "experience_years": float(candidate_payload.get("experience_years", 0.0)),
        "projects": " ".join(str(candidate_payload.get("projects", "")).strip().split()),
        "certifications": " ".join(str(candidate_payload.get("certifications", "")).strip().split()),
    }
    canonical = {
        "candidate": normalized_payload,
        "job_title": job_title.strip().lower(),
        "must_have_skills": sorted({s.strip().lower() for s in must_have_skills if s.strip()}),
        "nice_to_have_skills": sorted({s.strip().lower() for s in nice_to_have_skills if s.strip()}),
        "min_experience": float(min_experience),
        "model": model_name,
        "prompt_version": prompt_version,
        "prompt_content_hash": resolved_prompt_hash,
        "rubric": rubric_signature,
    }
    encoded = json.dumps(canonical, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reconcile_approved_skills(
    approved_skills: list[str],
    reported_matched: list[str],
) -> tuple[list[str], list[str]]:
    """Ensure matched_skills and missing_skills strictly reflect approved skills only."""
    approved_map = {s.lower(): s for s in approved_skills}
    matched_set: set[str] = set()
    matched_clean: list[str] = []

    for item in reported_matched:
        key = item.strip().lower()
        if key in approved_map and key not in matched_set:
            matched_set.add(key)
            matched_clean.append(approved_map[key])

    missing_clean = [
        canonical for key, canonical in approved_map.items() if key not in matched_set
    ]
    return matched_clean, missing_clean


def _format_validation_errors(exc: ValidationError) -> str:
    """Create a concise summary of Pydantic validation errors for corrective feedback."""
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []))
        parts.append(f"{loc}: {err.get('msg')}")
    return "; ".join(parts[:6])


def _run_corrective_retry(
    client: GroqClient,
    original_prompt: str,
    error_feedback: str,
    nice_max: int,
    wait_callback: Callable[[str, float], None] | None = None,
) -> CandidateEvaluationSchema:
    """Perform exactly one bounded corrective retry when schema/JSON validation fails."""
    repair_prompt = (
        f"{original_prompt}\n\n"
        f"PREVIOUS RESPONSE FAILED VALIDATION: {error_feedback}\n"
        "Fix ONLY the schema/type/range issues and return valid JSON with ALL required fields:\n"
        f"- must_have_score: integer 0..50\n"
        f"- nice_to_have_score: integer 0..{nice_max}\n"
        "- experience_score: integer 0..20\n"
        "- projects_score: integer 0..10\n"
        "- certifications_score: integer 0..5\n"
        "- matched_skills, missing_skills, strengths, qualification_gaps: JSON string arrays\n"
        "- justification: JSON array of EXACTLY 2 concise strings."
    )
    repaired_json = client.chat_json(
        system_prompt="Repair the JSON schema/validation errors. Return strict valid JSON only.",
        user_prompt=repair_prompt,
        temperature=0.0,
        max_tokens=800,
        estimated_tokens=950,
        wait_callback=wait_callback,
    )
    return CandidateEvaluationSchema.model_validate(repaired_json)


def evaluate_candidate(
    client: GroqClient,
    candidate_row: dict[str, Any] | Any,
    job_title: str,
    must_have_skills: list[str],
    nice_to_have_skills: list[str],
    min_experience: float,
    prompt_version: str = "v2",
    wait_callback: Callable[[str, float], None] | None = None,
) -> CandidateEvaluationRecord:
    """Evaluate a single eligible candidate using strictly allowlisted fields."""
    if not must_have_skills and not nice_to_have_skills:
        raise ValueError("Cannot evaluate candidates without approved job skills.")

    candidate_id = str(candidate_row["candidate_id"])
    safe_payload = extract_ai_safe_candidate_payload(candidate_row)

    nice_applicable = len(nice_to_have_skills) > 0
    nice_max = 15 if nice_applicable else 0
    nice_note = (
        "Score proportionally against approved nice-to-have skills."
        if nice_applicable
        else "No nice-to-have skills specified; nice_to_have_score MUST be 0."
    )

    prompt_file = (
        "candidate_scoring_v1.txt" if prompt_version == "v1" else "candidate_scoring_v2.txt"
    )
    template = load_prompt_template(prompt_file)
    prompt = template.format(
        job_title=job_title.strip(),
        min_experience=float(min_experience),
        must_have_skills=", ".join(must_have_skills) if must_have_skills else "None",
        nice_to_have_skills=", ".join(nice_to_have_skills) if nice_to_have_skills else "None",
        must_have_count=len(must_have_skills),
        nice_to_have_count=len(nice_to_have_skills),
        candidate_skills=safe_payload["skills"],
        experience_years=safe_payload["experience_years"],
        candidate_projects=safe_payload["projects"],
        candidate_certifications=safe_payload["certifications"],
        nice_to_have_max=nice_max,
        nice_to_have_note=nice_note,
    )

    corrective_retried = False
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_tokens = 0
    total_latency = 0.0

    try:
        raw_json = client.chat_json(
            system_prompt="Return compact valid JSON only matching the exact schema.",
            user_prompt=prompt,
            temperature=0.0,
            max_tokens=800,
            estimated_tokens=1350,
            wait_callback=wait_callback,
        )
        m1 = client.last_call_metrics
        total_prompt_tokens += int(m1.get("prompt_tokens", 0))
        total_completion_tokens += int(m1.get("completion_tokens", 0))
        total_tokens += int(m1.get("total_tokens", 0))
        total_latency += float(m1.get("latency_sec", 0.0))

        validated = CandidateEvaluationSchema.model_validate(raw_json)

    except (ValidationError, GroqResponseError) as first_exc:
        if isinstance(first_exc, ValidationError):
            err_feedback = _format_validation_errors(first_exc)
        else:
            err_feedback = str(first_exc)

        corrective_retried = True
        try:
            validated = _run_corrective_retry(
                client=client,
                original_prompt=prompt,
                error_feedback=err_feedback,
                nice_max=nice_max,
                wait_callback=wait_callback,
            )
            m2 = client.last_call_metrics
            total_prompt_tokens += int(m2.get("prompt_tokens", 0))
            total_completion_tokens += int(m2.get("completion_tokens", 0))
            total_tokens += int(m2.get("total_tokens", 0))
            total_latency += float(m2.get("latency_sec", 0.0))
        except ValidationError as second_exc:
            raise GroqResponseError(
                f"Candidate evaluation failed schema/range validation after corrective retry: "
                f"{_format_validation_errors(second_exc)}"
            ) from second_exc
        except GroqResponseError as second_resp_exc:
            raise GroqResponseError(
                f"Candidate evaluation failed after corrective retry: {second_resp_exc}"
            ) from second_resp_exc

    nice_score = validated.nice_to_have_score if nice_applicable else 0
    if not nice_applicable and validated.nice_to_have_score != 0:
        nice_score = 0

    all_approved = normalize_skill_list(list(must_have_skills) + list(nice_to_have_skills))
    matched_skills, missing_skills = _reconcile_approved_skills(
        all_approved, validated.matched_skills
    )

    cache_key = compute_evaluation_cache_key(
        candidate_payload=safe_payload,
        job_title=job_title,
        must_have_skills=must_have_skills,
        nice_to_have_skills=nice_to_have_skills,
        min_experience=min_experience,
        model_name=client.model,
        prompt_version=prompt_version,
    )

    return CandidateEvaluationRecord(
        candidate_id=candidate_id,
        must_have_score=validated.must_have_score,
        nice_to_have_score=nice_score,
        experience_score=validated.experience_score,
        projects_score=validated.projects_score,
        certifications_score=validated.certifications_score,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        strengths=validated.strengths[:3],
        qualification_gaps=validated.qualification_gaps[:3],
        justification=validated.justification[:2],
        nice_to_have_applicable=nice_applicable,
        prompt_version=prompt_version,
        model_used=client.model,
        cache_key=cache_key,
        prompt_tokens=total_prompt_tokens,
        completion_tokens=total_completion_tokens,
        total_tokens=total_tokens,
        latency_sec=round(total_latency, 3),
        corrective_retried=corrective_retried,
    )


def generate_candidate_justification(
    client: GroqClient,
    job_title: str,
    matched_skills: list[str],
    missing_skills: list[str],
    candidate_row: dict[str, Any] | Any,
) -> list[str]:
    """Generate a two-line justification via candidate_justification.txt when needed."""
    safe_payload = extract_ai_safe_candidate_payload(candidate_row)
    template = load_prompt_template("candidate_justification.txt")
    prompt = template.format(
        job_title=job_title.strip(),
        matched_skills=", ".join(matched_skills) if matched_skills else "None",
        missing_skills=", ".join(missing_skills) if missing_skills else "None",
        experience_years=safe_payload["experience_years"],
        candidate_projects=safe_payload["projects"],
        candidate_certifications=safe_payload["certifications"],
    )
    raw_json = client.chat_json(
        system_prompt="Return ONLY valid JSON with a 2-line justification array.",
        user_prompt=prompt,
        temperature=0.0,
        max_tokens=300,
        estimated_tokens=350,
    )
    lines = [str(x).strip() for x in raw_json.get("justification", []) if str(x).strip()]
    if len(lines) < 2:
        raise GroqResponseError("Justification generation returned fewer than 2 lines.")
    return lines[:2]
