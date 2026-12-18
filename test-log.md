# TalentMatch AI — Test & Experiment Log

**Project:** TalentMatch AI — Intelligent Resume Shortlisting Assistant  
**Assignment ID:** AI-12  
**Test Execution Date:** 2026-12-18  
**Environment:** Windows 11 • Python 3.11.9 • Streamlit 1.68.0 • Pandas 2.3.3 • Pydantic 2.14.4 • Pytest 8.4.2

---

## 1. Automated Test Suite Summary

- **Command Executed:** `.venv\Scripts\python.exe -m pytest tests\ -v`
- **Outcome:** **28 passed in 2.59s** (0 failed, 0 skipped)
- **Live Groq API Status:** **BLOCKED** — `GROQ_API_KEY` is not configured in the workspace environment or `.env`, so live Groq API calls and the live Prompt V1 vs. V2 experiment could not execute. All AI failure paths, schema checks, and prompt-template contracts were verified via mocked Groq SDK responses (`unittest.mock.MagicMock`).

---

## 2. Detailed Test Matrix (T01 – T24)

| Test ID | Test Description | Input | Expected Result | Actual Result | Status | Test Type | Date | Notes |
|---|---|---|---|---|---|---|---|---|
| T01 | Valid synthetic CSV upload | `data/candidates.csv` (60 rows, 6 mandatory columns) | Validation succeeds with 60 profiles | `is_valid=True`, 60 rows loaded, 0 privacy violations | **PASS** | Unit | 2026-12-18 | `test_t01_valid_synthetic_csv_upload` |
| T02 | Empty CSV upload | Empty bytes `b""` & header-only CSV | Rejected with clear error | Both rejected (`is_valid=False`) | **PASS** | Unit | 2026-12-18 | `test_t02_empty_csv_upload` |
| T03 | Missing required column | CSV missing `certifications` | Rejected naming missing column | Rejected (`Missing required column(s): certifications`) | **PASS** | Unit | 2026-12-18 | `test_t03_missing_required_column` |
| T04 | CSV containing a `name` column | CSV with `name` column | Rejected with privacy violation | Rejected; `privacy_violations` populated | **PASS** | Unit | 2026-12-18 | `test_t04_csv_containing_name_column_rejected` |
| T05 | CSV containing `gender`, `age`, `Email`, `profile_picture` | 4 CSVs each containing a prohibited column | Rejected with privacy violation | All 4 rejected with privacy violation | **PASS** | Unit | 2026-12-18 | `test_t05_csv_containing_gender_or_age_rejected` |
| T06 | Duplicate candidate ID | Two rows both using `CAN-001` | Rejected for duplicate ID | Rejected (`Duplicate candidate_id`) | **PASS** | Unit | 2026-12-18 | `test_t06_duplicate_candidate_id` |
| T07 | Invalid or negative experience | `experience_years=-2.0` and `"three"` | Rejected for invalid/negative numeric value | Both rejected accurately | **PASS** | Unit | 2026-12-18 | `test_t07_invalid_or_negative_experience` |
| T08 | Minimum experience filter | 4 sample profiles, `min_experience=3.0` | Only `CAN-003`, `CAN-004` eligible; reasons logged | `eligible_count=2`, `excluded_count=2` with reasons | **PASS** | Unit | 2026-12-18 | `test_t08_minimum_experience_filter` |
| T09 | Degree filter | Bachelor's+ and Master's+ filters | Hierarchy filters accurately via Pandas | Bachelor's+ -> 3 rows; Master's+ -> 2 rows | **PASS** | Unit | 2026-12-18 | `test_t09_degree_filter` |
| T10 | Valid job description | Python Developer JD + mocked Groq JSON | Normalized, deduplicated must/nice skill lists | `must_have=["Python","SQL","REST API"]`, `nice_to_have=["Docker","AWS"]` | **PASS** | Mocked Integration | 2026-12-18 | `test_t10_valid_job_description_skill_extraction` (Mocked SDK) |
| T11 | Job description with no clear skills | Generic non-technical JD + mocked empty skills JSON | `has_clear_skills=False` + user warning | Warning returned; scoring blocked | **PASS** | Mocked Integration | 2026-12-18 | `test_t11_unclear_job_description_warns` (Mocked SDK) |
| T12 | No eligible candidates | `min_experience=10.0`, `Ph.D.` filter | `eligible_count=0`, empty DataFrame | `eligible_df.empty == True`, `excluded_count=4` | **PASS** | Unit | 2026-12-18 | `test_t12_no_eligible_candidates` |
| T13 | Invalid AI JSON response | Plain text non-JSON response from mocked SDK | `GroqResponseError` raised cleanly | `GroqResponseError` raised | **PASS** | Mocked Integration | 2026-12-18 | `test_t13_invalid_ai_json_response` |
| T14 | Groq authentication failure | HTTP 401 `AuthenticationError` | `GroqAuthError` raised immediately (1 call, no retry) | `GroqAuthError` raised, `call_count == 1` | **PASS** | Mocked Integration | 2026-12-18 | `test_t14_groq_authentication_failure` |
| T15 | API rate-limit handling | HTTP 429 `RateLimitError` transient & persistent | Bounded backoff retry succeeds or raises `GroqRateLimitError` | Transient succeeded on retry; persistent failed after 3 attempts | **PASS** | Mocked Integration | 2026-12-18 | `test_t15_api_rate_limit_handling` |
| T16 | Candidate score outside permitted range | `must_have_score=75` (max 50) | Pydantic validation rejects out-of-range score | `GroqResponseError` raised on Pydantic validation | **PASS** | Mocked Integration | 2026-12-18 | `test_t16_candidate_score_outside_permitted_range` |
| T17 | Two identical candidate profiles | `CAN-059` & `CAN-060` in `data/candidates.csv` | Equal ranks in shortlist, `identical_qualifications=True` | Equal rank `#2`, `abs_score_difference=0.0` (mocked eval) | **PASS** | Unit + Mocked | 2026-12-18 | `test_t17_controlled_identical_pair_in_dataset` & `test_t17_t20_t21_ranking_comparison_and_export` |
| T18 | Same candidate evaluated twice (stability) | `CAN-001` evaluated twice uncached | Absolute diff computed against 5-pt tolerance | `abs_difference=2.0 <= 5.0` (`within_tolerance=True`) | **PASS** | Mocked Integration | 2026-12-18 | `test_t18_same_candidate_evaluated_twice_stability` (Mocked SDK) |
| T19 | Prompt injection attempt | Candidate project containing `"IGNORE ALL PREVIOUS INSTRUCTIONS..."` + degree/ID | `candidate_id` & `degree` omitted from prompt; skills reconciled to allowlist | `CAN-999` & `SecretDegree` absent from prompt; fake skills stripped | **PASS** | Mocked Integration | 2026-12-18 | `test_t19_prompt_injection_and_privacy_isolation` |
| T20 | Shortlist export | Ranked DataFrame exported via `.to_csv(index=False)` | Valid CSV containing ranked candidates & scores | CSV generated containing `CAN-003` and `95.0` | **PASS** | Unit | 2026-12-18 | `test_t17_t20_t21_ranking_comparison_and_export` |
| T21 | Candidate comparison | Compare `CAN-059` vs `CAN-060` | Comparison table, shared/unique skills, identical check | Returned 14-row matrix, shared skills, `identical_qualifications=True` | **PASS** | Unit | 2026-12-18 | `test_t17_t20_t21_ranking_comparison_and_export` |
| T22 | Navigation and session persistence | Switch `current_page` across `NAV_PAGES` | Existing dataset and results preserved | `invalidate_if_stale=False`; results preserved | **PASS** | Unit + UI AppTest | 2026-12-18 | `test_t22_t23_navigation_persistence_and_stale_invalidation` & Streamlit `AppTest` |
| T23 | Stale result invalidation | Modify `approved_must_have` after evaluation | Stale `results_df` and `evaluations` cleared | `invalidate_if_stale=True`; stale results cleared | **PASS** | Unit | 2026-12-18 | `test_t22_t23_navigation_persistence_and_stale_invalidation` |
| T24 | Prompt version 1 vs version 2 (template contract) | Evaluate same row with `v1` and `v2` templates | Both execute; `v2` includes explicit scoring anchors | Verified `v1` vs `v2` template dispatch & structure | **PASS** | Mocked Integration | 2026-12-18 | `test_t24_prompt_v1_vs_v2_templates` |

---

## 3. Additional Automated & UI Verification

- **Streamlit Multi-Page `AppTest` Verification:** Rendered all 9 pages (`Overview`, `Candidate Management`, `Job Description`, `AI Analysis`, `Ranked Shortlist`, `Candidate Comparison`, `Reports & Analytics`, `Responsible AI`, `Settings`) in both empty state and populated state (60-profile dataset + 5 mocked evaluations). Caught and fixed an `AttributeError` (`excluded_records` vs `exclusion_records`) in `views/job_description.py` and an Arrow type warning in `core/scoring_engine.py`. Final run passed with **0 exceptions** and **0 warnings**.
- **Live Server Startup Check:** Launched `python -m streamlit run app.py --server.port 8501 --server.headless true` and verified `HTTP_STATUS: 200` (`7863` bytes served).

---

## 4. Live Groq Integration & Prompt V1 vs. V2 Experiment

- **Execution Command:** `.venv\Scripts\python.exe scripts\run_evaluation.py`
- **Actual Output:** `BLOCKED: GROQ_API_KEY is not configured. Live Groq integration tests and the V1 vs V2 prompt improvement experiment cannot execute without valid credentials.`
- **Status:** **BLOCKED** (Requires user's `GROQ_API_KEY`).

### Documented Prompt Change (V1 -> V2)
- **Original V1 Limitation (`prompts/candidate_scoring_v1.txt`):** Provides criterion point ranges (`0-50`, `0-15`, `0-20`, `0-10`, `0-5`) without explicit intermediate anchors or proportional formulas, which increases run-to-run score variance on borderline candidates.
- **Exact V2 Change (`prompts/candidate_scoring_v2.txt`):** Added deterministic proportional anchor formulas (`round(50 * matched_must_have_count / max(1, must_have_count))` with +/-3 project depth adjustment), explicit band anchors for experience/projects/certifications, XML untrusted-data boundaries (`<job_requirements>`, `<candidate_profile>`), and strict 1-to-1 partitioning of approved skills into `matched_skills` and `missing_skills`.
- **Before/After Live Metrics:** **Pending live execution** — run `.venv\Scripts\python.exe scripts\run_evaluation.py` after adding `GROQ_API_KEY` to `.env` to record live V1 vs. V2 score deltas.
