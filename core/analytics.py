"""Pandas-based recruitment analytics and summary statistics."""

from __future__ import annotations

from typing import Any
import pandas as pd


def compute_dashboard_kpis(
    candidates_df: pd.DataFrame | None,
    eligible_df: pd.DataFrame | None,
    results_df: pd.DataFrame | None,
    threshold: float = 60.0,
) -> dict[str, Any]:
    """Compute real KPI metrics strictly via Pandas."""
    total_candidates = int(len(candidates_df)) if candidates_df is not None else 0
    eligible_candidates = int(len(eligible_df)) if eligible_df is not None else 0
    evaluated_candidates = int(len(results_df)) if results_df is not None and not results_df.empty else 0

    if evaluated_candidates > 0 and results_df is not None:
        shortlisted_candidates = int((results_df["match_score"] >= float(threshold)).sum())
        avg_score = round(float(results_df["match_score"].mean()), 1)
        highest_score = round(float(results_df["match_score"].max()), 1)
    else:
        shortlisted_candidates = 0
        avg_score = 0.0
        highest_score = 0.0

    return {
        "total_candidates": total_candidates,
        "eligible_candidates": eligible_candidates,
        "evaluated_candidates": evaluated_candidates,
        "shortlisted_candidates": shortlisted_candidates,
        "avg_match_score": avg_score,
        "highest_match_score": highest_score,
    }


def compute_skill_frequencies(df: pd.DataFrame, top_n: int = 15) -> pd.DataFrame:
    """Compute semicolon-separated skill counts across the candidate dataset via Pandas."""
    if df is None or df.empty or "skills" not in df.columns:
        return pd.DataFrame(columns=["skill", "count"])
    exploded = (
        df["skills"]
        .astype(str)
        .str.split(";")
        .explode()
        .str.strip()
    )
    exploded = exploded[exploded != ""]
    if exploded.empty:
        return pd.DataFrame(columns=["skill", "count"])
    counts = exploded.value_counts().head(top_n).reset_index()
    counts.columns = ["skill", "count"]
    return counts


def compute_degree_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Compute degree distribution via Pandas."""
    if df is None or df.empty or "degree" not in df.columns:
        return pd.DataFrame(columns=["degree", "count"])
    counts = df["degree"].astype(str).str.strip().value_counts().reset_index()
    counts.columns = ["degree", "count"]
    return counts


def compute_experience_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Compute experience distribution buckets via Pandas."""
    if df is None or df.empty or "experience_years" not in df.columns:
        return pd.DataFrame(columns=["experience_band", "count"])
    bins = [-0.01, 2.0, 4.0, 6.0, 100.0]
    labels = ["0 - 2 yrs", "2.1 - 4 yrs", "4.1 - 6 yrs", "6+ yrs"]
    bucketed = pd.cut(df["experience_years"], bins=bins, labels=labels)
    counts = bucketed.value_counts().reindex(labels, fill_value=0).reset_index()
    counts.columns = ["experience_band", "count"]
    return counts


def compute_matched_missing_counts(
    results_df: pd.DataFrame,
    top_n: int = 12,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute top matched skills and most frequently missing skills via Pandas."""
    if results_df is None or results_df.empty:
        empty = pd.DataFrame(columns=["skill", "count"])
        return empty, empty

    matched_series = results_df["matched_skills"].explode().dropna().astype(str).str.strip()
    matched_series = matched_series[matched_series != ""]
    matched_df = (
        matched_series.value_counts().head(top_n).reset_index()
        if not matched_series.empty
        else pd.DataFrame(columns=["skill", "count"])
    )
    if not matched_df.empty:
        matched_df.columns = ["skill", "count"]

    missing_series = results_df["missing_skills"].explode().dropna().astype(str).str.strip()
    missing_series = missing_series[missing_series != ""]
    missing_df = (
        missing_series.value_counts().head(top_n).reset_index()
        if not missing_series.empty
        else pd.DataFrame(columns=["skill", "count"])
    )
    if not missing_df.empty:
        missing_df.columns = ["skill", "count"]

    return matched_df, missing_df


def compute_component_averages(results_df: pd.DataFrame) -> pd.DataFrame:
    """Compute mean score per rubric criterion via Pandas."""
    if results_df is None or results_df.empty:
        return pd.DataFrame(columns=["criterion", "average_score", "max_points"])

    criteria = [
        ("Must-Have Skills", "must_have_score", 50),
        ("Nice-to-Have Skills", "nice_to_have_score", 15),
        ("Relevant Experience", "experience_score", 20),
        ("Relevant Projects", "projects_score", 10),
        ("Certifications", "certifications_score", 5),
    ]
    rows = [
        {
            "criterion": label,
            "average_score": round(float(results_df[col].mean()), 2),
            "max_points": max_pts,
        }
        for label, col, max_pts in criteria
    ]
    return pd.DataFrame(rows)


def compute_funnel_dataframe(
    total_candidates: int,
    eligible_candidates: int,
    evaluated_candidates: int,
    shortlisted_candidates: int,
) -> pd.DataFrame:
    """Build recruitment funnel stages dataframe."""
    return pd.DataFrame(
        [
            {"stage": "Uploaded / Loaded", "count": int(total_candidates)},
            {"stage": "Passed Hard Filters", "count": int(eligible_candidates)},
            {"stage": "AI Evaluated", "count": int(evaluated_candidates)},
            {"stage": "Above Match Threshold", "count": int(shortlisted_candidates)},
        ]
    )


def build_analysis_summary_report(
    job_title: str,
    kpis: dict[str, Any],
    threshold: float,
    failed_count: int,
    model_used: str,
    prompt_version: str,
    results_df: pd.DataFrame | None,
) -> str:
    """Generate a downloadable Markdown recruitment analysis summary report."""
    lines = [
        "# TalentMatch AI — Recruitment Analysis Summary",
        "",
        f"- **Job Title:** {job_title or 'N/A'}",
        f"- **Groq Model:** {model_used or 'N/A'}",
        f"- **Prompt Version:** {prompt_version}",
        f"- **Match Score Threshold:** {threshold:.1f}",
        "",
        "## Pipeline Metrics",
        f"- Total Candidates: {kpis['total_candidates']}",
        f"- Eligible Candidates (After Hard Filters): {kpis['eligible_candidates']}",
        f"- Successfully Evaluated: {kpis['evaluated_candidates']}",
        f"- Failed Evaluations: {failed_count}",
        f"- Meeting Threshold (>= {threshold:.1f}): {kpis['shortlisted_candidates']}",
        f"- Average Match Score: {kpis['avg_match_score']:.1f}",
        f"- Highest Match Score: {kpis['highest_match_score']:.1f}",
        "",
    ]

    if results_df is not None and not results_df.empty:
        lines.append("## Top Ranked Candidates")
        top = results_df.head(10)
        for _, row in top.iterrows():
            lines.append(
                f"- **Rank #{int(row['rank'])} | {row['candidate_id']}**: "
                f"Score {row['match_score']:.1f}/100 ({row['match_band']}) — "
                f"{row['degree']}, {row['experience_years']:.1f} yrs"
            )
        lines.append("")

    lines.extend(
        [
            "## Human Oversight Notice",
            "TalentMatch AI is a recruitment decision-support tool. Final hiring decisions must remain with qualified human reviewers. AI-generated scores are not definitive measures of candidate ability.",
        ]
    )
    return "\n".join(lines)
