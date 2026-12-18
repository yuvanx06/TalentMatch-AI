"""Pandas-based candidate filtering, searching, and data preparation."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import pandas as pd


DEGREE_REQUIREMENT_OPTIONS: tuple[str, ...] = (
    "Any",
    "Associate or higher",
    "Bachelor's or higher",
    "Master's or higher",
    "Ph.D. / Doctorate",
)

_DEGREE_LEVEL_MAP = {
    "Any": 0,
    "Associate or higher": 1,
    "Bachelor's or higher": 2,
    "Master's or higher": 3,
    "Ph.D. / Doctorate": 4,
}


def infer_degree_level(degree_text: str) -> int:
    """Map degree string to ordinal education level (0=unknown, 1=Assoc, 2=Bach, 3=Mast, 4=PhD)."""
    text = str(degree_text).strip().lower()
    if re.search(r"\b(ph\.?d|doctor|doctorate|d\.?phil)\b", text):
        return 4
    if re.search(r"\b(m\.?s\.?|m\.?sc|m\.?tech|m\.?e\.?|m\.?c\.?a|mba|master)\b", text):
        return 3
    if re.search(r"\b(b\.?s\.?|b\.?sc|b\.?tech|b\.?e\.?|b\.?com|b\.?a\.?|bachelor)\b", text):
        return 2
    if re.search(r"\b(associate|a\.?s\.?|a\.?a\.?|diploma)\b", text):
        return 1
    return 0


@dataclass
class HardFilterResult:
    """Results of applying deterministic Pandas hard filters."""

    eligible_df: pd.DataFrame
    excluded_df: pd.DataFrame
    total_count: int
    eligible_count: int
    excluded_count: int
    exclusion_records: list[dict[str, str | float]] = field(default_factory=list)


def apply_hard_filters(
    df: pd.DataFrame,
    min_experience: float = 0.0,
    degree_requirement: str = "Any",
) -> HardFilterResult:
    """Apply minimum experience and degree filters deterministically with Pandas."""
    if df is None or df.empty:
        empty = pd.DataFrame(columns=df.columns if df is not None else [])
        return HardFilterResult(
            eligible_df=empty,
            excluded_df=empty,
            total_count=0,
            eligible_count=0,
            excluded_count=0,
            exclusion_records=[],
        )

    working = df.copy()
    working["_degree_level"] = working["degree"].apply(infer_degree_level)
    required_level = _DEGREE_LEVEL_MAP.get(degree_requirement, 0)

    exp_mask = working["experience_years"] >= float(min_experience)
    if required_level == 0:
        deg_mask = pd.Series(True, index=working.index)
    else:
        deg_mask = working["_degree_level"] >= required_level

    eligible_mask = exp_mask & deg_mask
    eligible_df = working.loc[eligible_mask].drop(columns=["_degree_level"]).reset_index(drop=True)
    excluded_df = working.loc[~eligible_mask].drop(columns=["_degree_level"]).reset_index(drop=True)

    exclusion_records: list[dict[str, str | float]] = []
    for idx, row in working.loc[~eligible_mask].iterrows():
        reasons: list[str] = []
        if not exp_mask.loc[idx]:
            reasons.append(
                f"Experience ({row['experience_years']:.1f} yrs) below minimum ({float(min_experience):.1f} yrs)"
            )
        if not deg_mask.loc[idx]:
            reasons.append(
                f"Degree '{row['degree']}' does not satisfy '{degree_requirement}'"
            )
        exclusion_records.append(
            {
                "candidate_id": str(row["candidate_id"]),
                "degree": str(row["degree"]),
                "experience_years": float(row["experience_years"]),
                "exclusion_reason": "; ".join(reasons),
            }
        )

    return HardFilterResult(
        eligible_df=eligible_df,
        excluded_df=excluded_df,
        total_count=int(len(working)),
        eligible_count=int(len(eligible_df)),
        excluded_count=int(len(excluded_df)),
        exclusion_records=exclusion_records,
    )


def filter_candidates_view(
    df: pd.DataFrame,
    search_id: str = "",
    degrees: list[str] | None = None,
    min_exp: float | None = None,
    max_exp: float | None = None,
) -> pd.DataFrame:
    """Filter candidate DataFrame for UI browsing in Candidate Management."""
    if df is None or df.empty:
        return pd.DataFrame()
    filtered = df.copy()
    if search_id.strip():
        query = search_id.strip().lower()
        filtered = filtered[filtered["candidate_id"].str.lower().str.contains(query, na=False)]
    if degrees:
        filtered = filtered[filtered["degree"].isin(degrees)]
    if min_exp is not None:
        filtered = filtered[filtered["experience_years"] >= float(min_exp)]
    if max_exp is not None:
        filtered = filtered[filtered["experience_years"] <= float(max_exp)]
    return filtered.reset_index(drop=True)
