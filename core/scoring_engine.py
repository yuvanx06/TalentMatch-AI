"""Deterministic Pandas scoring, ranking, and candidate comparison engine."""

from __future__ import annotations

from typing import Any
import pandas as pd

from core.ai_engine import CandidateEvaluationRecord


DEFAULT_SCORE_BANDS = (
    (90.0, "Excellent documented match"),
    (75.0, "Strong documented match"),
    (60.0, "Moderate documented match"),
    (0.0, "Limited documented match"),
)


def classify_score_band(
    score: float,
    excellent_min: float = 90.0,
    strong_min: float = 75.0,
    moderate_min: float = 60.0,
) -> str:
    """Return a descriptive match indicator band (not a hiring decision)."""
    bands = (
        (float(excellent_min), "Excellent documented match"),
        (float(strong_min), "Strong documented match"),
        (float(moderate_min), "Moderate documented match"),
        (0.0, "Limited documented match"),
    )
    for min_val, label in bands:
        if score >= min_val:
            return label
    return "Limited documented match"


def calculate_final_score(
    must_have_score: int,
    nice_to_have_score: int,
    experience_score: int,
    projects_score: int,
    certifications_score: int,
    nice_to_have_applicable: bool = True,
) -> float:
    """Calculate total 0-100 score locally from validated rubric components.

    When nice-to-have skills are absent (nice_to_have_applicable=False),
    the maximum possible component points are 85 (50+20+10+5). To keep all
    scores consistently on a 0-100 scale without inventing free points, the
    raw sum is scaled proportionally: round((raw_sum / 85.0) * 100.0, 1).
    """
    if nice_to_have_applicable:
        total = float(
            must_have_score
            + nice_to_have_score
            + experience_score
            + projects_score
            + certifications_score
        )
    else:
        raw_sum = float(
            must_have_score
            + experience_score
            + projects_score
            + certifications_score
        )
        total = round((raw_sum / 85.0) * 100.0, 1)

    return max(0.0, min(100.0, total))


def build_ranked_results_dataframe(
    eligible_df: pd.DataFrame,
    evaluations: dict[str, CandidateEvaluationRecord],
    review_status_map: dict[str, str] | None = None,
    band_thresholds: tuple[float, float, float] = (90.0, 75.0, 60.0),
) -> pd.DataFrame:
    """Merge candidate metadata with validated AI component scores and rank via Pandas."""
    if eligible_df is None or eligible_df.empty or not evaluations:
        return pd.DataFrame()

    review_map = review_status_map or {}
    rows: list[dict[str, Any]] = []

    for _, cand in eligible_df.iterrows():
        cid = str(cand["candidate_id"])
        rec = evaluations.get(cid)
        if rec is None:
            continue
        rows.append(
            {
                "candidate_id": cid,
                "degree": str(cand["degree"]),
                "experience_years": float(cand["experience_years"]),
                "skills": str(cand["skills"]),
                "projects": str(cand["projects"]),
                "certifications": str(cand["certifications"]),
                "must_have_score": int(rec.must_have_score),
                "nice_to_have_score": int(rec.nice_to_have_score),
                "experience_score": int(rec.experience_score),
                "projects_score": int(rec.projects_score),
                "certifications_score": int(rec.certifications_score),
                "nice_to_have_applicable": bool(rec.nice_to_have_applicable),
                "matched_skills": list(rec.matched_skills),
                "missing_skills": list(rec.missing_skills),
                "matched_skills_str": "; ".join(rec.matched_skills) if rec.matched_skills else "None",
                "missing_skills_str": "; ".join(rec.missing_skills) if rec.missing_skills else "None",
                "strengths": list(rec.strengths),
                "qualification_gaps": list(rec.qualification_gaps),
                "justification_line_1": rec.justification[0] if len(rec.justification) > 0 else "",
                "justification_line_2": rec.justification[1] if len(rec.justification) > 1 else "",
                "justification_text": " | ".join(rec.justification[:2]),
                "prompt_version": rec.prompt_version,
                "model_used": rec.model_used,
                "review_status": review_map.get(cid, "Pending Review"),
            }
        )

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    # Calculate final match_score strictly via Pandas from component scores
    if df["nice_to_have_applicable"].all():
        df["match_score"] = (
            df["must_have_score"]
            + df["nice_to_have_score"]
            + df["experience_score"]
            + df["projects_score"]
            + df["certifications_score"]
        ).astype(float).clip(0.0, 100.0)
    else:
        df["match_score"] = df.apply(
            lambda r: calculate_final_score(
                int(r["must_have_score"]),
                int(r["nice_to_have_score"]),
                int(r["experience_score"]),
                int(r["projects_score"]),
                int(r["certifications_score"]),
                bool(r["nice_to_have_applicable"]),
            ),
            axis=1,
        )

    df["match_band"] = df["match_score"].apply(
        lambda s: classify_score_band(
            float(s),
            excellent_min=band_thresholds[0],
            strong_min=band_thresholds[1],
            moderate_min=band_thresholds[2],
        )
    )

    # Equal ranks for equal scores (competition ranking: 1, 2, 2, 4)
    df["rank"] = df["match_score"].rank(method="min", ascending=False).astype(int)

    # Deterministic display sort (tie-breaker is strictly for display stability)
    df = df.sort_values(
        by=["match_score", "must_have_score", "experience_years", "candidate_id"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)

    return df


def compare_two_candidates(
    results_df: pd.DataFrame,
    candidate_a_id: str,
    candidate_b_id: str,
) -> dict[str, Any]:
    """Compare any two evaluated candidates using Pandas and Python set operations."""
    row_a = results_df.loc[results_df["candidate_id"] == candidate_a_id].iloc[0]
    row_b = results_df.loc[results_df["candidate_id"] == candidate_b_id].iloc[0]

    matched_a = set(row_a["matched_skills"])
    matched_b = set(row_b["matched_skills"])
    missing_a = set(row_a["missing_skills"])
    missing_b = set(row_b["missing_skills"])

    identical_qualifications = (
        str(row_a["degree"]).strip() == str(row_b["degree"]).strip()
        and float(row_a["experience_years"]) == float(row_b["experience_years"])
        and str(row_a["skills"]).strip() == str(row_b["skills"]).strip()
        and str(row_a["projects"]).strip() == str(row_b["projects"]).strip()
        and str(row_a["certifications"]).strip() == str(row_b["certifications"]).strip()
    )

    score_diff = round(float(row_a["match_score"]) - float(row_b["match_score"]), 2)

    comparison_table = pd.DataFrame(
        [
            {"Attribute": "Candidate ID", candidate_a_id: row_a["candidate_id"], candidate_b_id: row_b["candidate_id"]},
            {"Attribute": "Rank", candidate_a_id: f"#{int(row_a['rank'])}", candidate_b_id: f"#{int(row_b['rank'])}"},
            {"Attribute": "Degree", candidate_a_id: row_a["degree"], candidate_b_id: row_b["degree"]},
            {"Attribute": "Experience (years)", candidate_a_id: f"{row_a['experience_years']:.1f}", candidate_b_id: f"{row_b['experience_years']:.1f}"},
            {"Attribute": "Overall Score", candidate_a_id: f"{row_a['match_score']:.1f} / 100", candidate_b_id: f"{row_b['match_score']:.1f} / 100"},
            {"Attribute": "Must-Have Skills (50)", candidate_a_id: str(int(row_a["must_have_score"])), candidate_b_id: str(int(row_b["must_have_score"]))},
            {"Attribute": "Nice-to-Have Skills (15)", candidate_a_id: str(int(row_a["nice_to_have_score"])), candidate_b_id: str(int(row_b["nice_to_have_score"]))},
            {"Attribute": "Experience Score (20)", candidate_a_id: str(int(row_a["experience_score"])), candidate_b_id: str(int(row_b["experience_score"]))},
            {"Attribute": "Project Relevance (10)", candidate_a_id: str(int(row_a["projects_score"])), candidate_b_id: str(int(row_b["projects_score"]))},
            {"Attribute": "Certifications Score (5)", candidate_a_id: str(int(row_a["certifications_score"])), candidate_b_id: str(int(row_b["certifications_score"]))},
            {"Attribute": "Documented Certifications", candidate_a_id: row_a["certifications"], candidate_b_id: row_b["certifications"]},
            {"Attribute": "Matched Skills", candidate_a_id: row_a["matched_skills_str"], candidate_b_id: row_b["matched_skills_str"]},
            {"Attribute": "Missing Skills", candidate_a_id: row_a["missing_skills_str"], candidate_b_id: row_b["missing_skills_str"]},
            {"Attribute": "AI Justification", candidate_a_id: row_a["justification_text"], candidate_b_id: row_b["justification_text"]},
        ]
    )

    return {
        "candidate_a": row_a.to_dict(),
        "candidate_b": row_b.to_dict(),
        "comparison_table": comparison_table,
        "score_difference": score_diff,
        "abs_score_difference": abs(score_diff),
        "shared_matched_skills": sorted(matched_a & matched_b),
        "unique_a_skills": sorted(matched_a - matched_b),
        "unique_b_skills": sorted(matched_b - matched_a),
        "shared_missing_skills": sorted(missing_a & missing_b),
        "identical_qualifications": identical_qualifications,
    }
