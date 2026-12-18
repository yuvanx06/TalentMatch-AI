"""Controlled evaluation & prompt V1 vs V2 experiment script for TalentMatch AI.

Requires a valid GROQ_API_KEY in the environment or .env file.
If unavailable, exits gracefully with a clear blocked message without fabricating results.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.ai_engine import evaluate_candidate, extract_skills_from_jd
from core.data_processor import apply_hard_filters
from core.groq_client import GroqClient, GroqClientError, get_groq_config
from core.responsible_ai import run_identical_pair_test, run_stability_test
from core.scoring_engine import calculate_final_score


def main() -> int:
    cfg = get_groq_config()
    if not cfg["configured"]:
        print(
            "BLOCKED: GROQ_API_KEY is not configured. Live Groq integration tests and "
            "the V1 vs V2 prompt improvement experiment cannot execute without valid credentials."
        )
        return 2

    candidates_path = ROOT / "data" / "candidates.csv"
    jds_path = ROOT / "data" / "sample_job_descriptions.json"
    df = pd.read_csv(candidates_path)
    jds = json.loads(jds_path.read_text(encoding="utf-8"))
    python_jd = jds[0]

    try:
        client = GroqClient(model=cfg["model"])
        ok, msg = client.test_connection()
        print(f"Connection check: ok={ok} | {msg}")
        if not ok:
            return 1

        jd_res = extract_skills_from_jd(client, python_jd["job_title"], python_jd["description"])
        print(
            f"Extracted skills: must={jd_res.must_have_skills} | nice={jd_res.nice_to_have_skills}"
        )

        f_res = apply_hard_filters(
            df,
            min_experience=python_jd["min_experience"],
            degree_requirement=python_jd["degree_requirement"],
        )
        sample_ids = ["CAN-001", "CAN-002", "CAN-005", "CAN-059", "CAN-060"]
        sample_df = f_res.eligible_df[f_res.eligible_df["candidate_id"].isin(sample_ids)]

        rows = []
        for version in ("v1", "v2"):
            for _, row in sample_df.iterrows():
                r1 = evaluate_candidate(
                    client,
                    row,
                    python_jd["job_title"],
                    jd_res.must_have_skills,
                    jd_res.nice_to_have_skills,
                    python_jd["min_experience"],
                    prompt_version=version,
                )
                time.sleep(1.5)
                r2 = evaluate_candidate(
                    client,
                    row,
                    python_jd["job_title"],
                    jd_res.must_have_skills,
                    jd_res.nice_to_have_skills,
                    python_jd["min_experience"],
                    prompt_version=version,
                )
                time.sleep(1.5)
                s1 = calculate_final_score(
                    r1.must_have_score,
                    r1.nice_to_have_score,
                    r1.experience_score,
                    r1.projects_score,
                    r1.certifications_score,
                    r1.nice_to_have_applicable,
                )
                s2 = calculate_final_score(
                    r2.must_have_score,
                    r2.nice_to_have_score,
                    r2.experience_score,
                    r2.projects_score,
                    r2.certifications_score,
                    r2.nice_to_have_applicable,
                )
                rows.append(
                    {
                        "prompt_version": version,
                        "candidate_id": row["candidate_id"],
                        "run_1": s1,
                        "run_2": s2,
                        "abs_diff": abs(s1 - s2),
                    }
                )

        exp_df = pd.DataFrame(rows)
        print("\nPrompt V1 vs V2 Repeatability Experiment:")
        print(exp_df.to_string(index=False))
        print("\nMean Abs Diff by Prompt Version:")
        print(exp_df.groupby("prompt_version")["abs_diff"].mean())

        stab = run_stability_test(
            client,
            sample_df.iloc[0],
            python_jd["job_title"],
            jd_res.must_have_skills,
            jd_res.nice_to_have_skills,
            python_jd["min_experience"],
            prompt_version="v2",
        )
        print(f"\nStability Test ({stab.candidate_id}): {stab.score_run_1} vs {stab.score_run_2} (diff={stab.abs_difference}, within_tolerance={stab.within_tolerance})")

        p59 = sample_df[sample_df["candidate_id"] == "CAN-059"].iloc[0]
        p60 = sample_df[sample_df["candidate_id"] == "CAN-060"].iloc[0]
        pair_res = run_identical_pair_test(
            client,
            p59,
            p60,
            python_jd["job_title"],
            jd_res.must_have_skills,
            jd_res.nice_to_have_skills,
            python_jd["min_experience"],
            prompt_version="v2",
        )
        print(f"Identical Pair Test (CAN-059 vs CAN-060): {pair_res.score_1} vs {pair_res.score_2} (diff={pair_res.abs_difference}, within_tolerance={pair_res.within_tolerance})")
        return 0
    except GroqClientError as exc:
        print(f"LIVE EVALUATION ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
