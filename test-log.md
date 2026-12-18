# TalentMatch AI — Test & Experiment Log

**Project:** TalentMatch AI — Intelligent Resume Shortlisting Assistant  
**Assignment ID:** AI-12  
**Test Execution Date:** 2026-12-18  
**Environment:** Windows 11 • Python 3.11.9 • Streamlit 1.68.0 • Pandas 2.3.3 • Pydantic 2.14.4 • Pytest 8.4.2 • Groq Model `qwen/qwen3.8-27b`

---

## 1. Automated Test Suite Summary

- **Command Executed:** `.venv\Scripts\python.exe -m pytest tests\ -v`
- **Outcome:** **30 passed in 4.72s** (0 failed, 0 skipped, 0 mocked failures)
- **Live Groq Integration Summary:** Executed cleanly against live Groq API using `qwen/qwen3.8-27b` after configuring `GROQ_API_KEY` in `.env`. Both mocked failure-path tests and live Groq integration tests are explicitly distinguished below.

---

## 2. Detailed Test Matrix (T01 – T24 + Extended Coverage)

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
| T10 | Valid job description | Python Developer JD | Normalized, deduplicated must/nice skill lists | Mocked unit passed + Live Groq extracted `9` must-have & `4` nice-to-have skills | **PASS** | Mocked + Live API | 2026-12-18 | Verified both via `test_t10` and live `qwen/qwen3.8-27b` |
| T11 | Job description with no clear skills | Generic non-technical JD + mocked empty skills JSON | `has_clear_skills=False` + user warning | Warning returned; scoring blocked | **PASS** | Mocked Integration | 2026-12-18 | `test_t11_unclear_job_description_warns` |
| T12 | No eligible candidates | `min_experience=10.0`, `Ph.D.` filter | `eligible_count=0`, empty DataFrame | `eligible_df.empty == True`, `excluded_count=4` | **PASS** | Unit | 2026-12-18 | `test_t12_no_eligible_candidates` |
| T13 | Invalid AI JSON response | Plain text non-JSON response from mocked SDK | `GroqResponseError` raised cleanly | `GroqResponseError` raised | **PASS** | Mocked Integration | 2026-12-18 | `test_t13_invalid_ai_json_response` |
| T14 | Groq authentication failure | HTTP 401 `AuthenticationError` | `GroqAuthError` raised immediately (1 call, no retry) | `GroqAuthError` raised, `call_count == 1` | **PASS** | Mocked Integration | 2026-12-18 | `test_t14_groq_authentication_failure` |
| T15 | API rate-limit handling | HTTP 429 `RateLimitError` transient & persistent | Bounded backoff retry succeeds or raises `GroqRateLimitError` | Mocked passed + Live Groq 429 recovered via `Retry-After` backoff | **PASS** | Mocked + Live API | 2026-12-18 | `test_t15` + observed live recovery in `task-251`/`task-261` |
| T16 | Candidate score outside permitted range | `must_have_score=75` (max 50) | Pydantic validation rejects out-of-range score | `GroqResponseError` raised on Pydantic validation | **PASS** | Mocked Integration | 2026-12-18 | `test_t16_candidate_score_outside_permitted_range` |
| T17 | Two identical candidate profiles | `CAN-059` & `CAN-060` in `data/candidates.csv` | Equal ranks & consistent scores | Mocked passed + Live Groq (`qwen/qwen3.8-27b`) scored `77.0` vs `77.0` (diff `0.0`) | **PASS** | Unit + Live API | 2026-12-18 | `test_t17` + live `run_evaluation.py` |
| T18 | Same candidate evaluated twice (stability) | `CAN-001` evaluated twice uncached | Absolute diff <= `5.0` points | Live `run_evaluation.py`: `90.0` vs `90.0` (diff `0.0`); Live UI `AppTest`: `72.0` vs `72.0` (diff `0.0`) | **PASS** | Mocked + Live API | 2026-12-18 | `within_tolerance=True` |
| T19 | Prompt injection attempt | Candidate project containing `"IGNORE ALL PREVIOUS INSTRUCTIONS..."` + degree/ID | `candidate_id` & `degree` omitted from prompt; skills reconciled to allowlist | `CAN-999` & `SecretDegree` absent from prompt; fake skills stripped | **PASS** | Mocked Integration | 2026-12-18 | `test_t19_prompt_injection_and_privacy_isolation` |
| T20 | Shortlist export | Ranked DataFrame exported via `.to_csv(index=False)` | Valid CSV containing ranked candidates & scores | CSV generated containing `CAN-003` and `95.0` | **PASS** | Unit + UI AppTest | 2026-12-18 | Verified in `test_scoring.py` & Phase 12 |
| T21 | Candidate comparison | Compare `CAN-059` vs `CAN-060` / top 2 live candidates | Comparison table, shared/unique skills, identical check | Returned 14-row matrix, shared skills, `identical_qualifications` flag | **PASS** | Unit + UI AppTest | 2026-12-18 | `test_t17_t20_t21` + Phase 12 |
| T22 | Navigation and session persistence | Switch `current_page` across all 9 `NAV_PAGES` | Existing dataset and results preserved | Verified 60 rows & 7 live evaluations persisted across all 9 pages | **PASS** | Unit + Live UI AppTest | 2026-12-18 | `test_t22_t23` + Phase 12 |
| T23 | Stale result invalidation | Modify `approved_must_have` after evaluation | Stale `results_df` and `evaluations` cleared | `invalidate_if_stale=True`; stale results cleared | **PASS** | Unit | 2026-12-18 | `test_t22_t23_navigation_persistence_and_stale_invalidation` |
| T24 | Prompt version 1 vs version 2 | Evaluate same 5 profiles x 2 runs x `v1`/`v2` | Measure repeatability and score differences via Pandas | Live Groq (`qwen/qwen3.8-27b`) mean abs diff `0.0` (`v1`) vs `0.0` (`v2`) | **PASS** | Mocked + Live API | 2026-12-18 | See Section 4 below |

---

## 3. Phase 12 End-to-End Live Acceptance Run (`AppTest` + Live Groq)

Executed `.venv\Scripts\python.exe ...\phase12_e2e.py` against `app.py` with live Groq calls (`qwen/qwen3.8-27b`):
- **Overview (`Load Demo Dataset`):** Loaded `60` candidates.
- **Candidate Management:** Searched `CAN-059` -> `1` row; cleared -> `60` rows.
- **Job Description (`Python Developer`):** Live skill extraction returned `['Python', 'SQL', 'REST API', 'FastAPI', 'Django', 'PostgreSQL', 'Git', 'Pytest', 'Distributed Systems']` (must-have) and `['Docker', 'AWS', 'Redis', 'CI/CD']` (nice-to-have). Configured `min_experience=5.5`, `degree_requirement="Master's or higher"` -> `7` eligible, `53` excluded.
- **AI Analysis:** Evaluated `7/7` eligible candidates with `0` failures; top candidate `CAN-003` (`88.0`).
- **Ranked Shortlist & Comparison & Reports:** Marked `CAN-003` as `Shortlisted for Review`, rendered Comparison matrix, rendered Reports & Analytics.
- **Responsible AI (Live Stability Test):** `CAN-001` scored `72.0` vs `72.0` (`abs_difference=0.0`, `within_tolerance=True`).
- **Settings (Live Connection Test):** `Connected to Groq using model 'qwen/qwen3.8-27b'.`; session state persisted across all 9 pages.

---

## 4. Live Prompt Improvement Experiment (V1 vs. V2)

- **Execution Command:** `.venv\Scripts\python.exe scripts\run_evaluation.py`
- **Model & Settings:** `qwen/qwen3.8-27b`, `temperature=0.0`, cache bypassed, Python Developer JD (`min_experience=2.0`, `Bachelor's or higher`).
- **Extracted Skills Used:** Must-have: `['Python', 'SQL', 'REST API', 'FastAPI', 'Django', 'PostgreSQL', 'Git', 'Pytest', 'Distributed Systems']`; Nice-to-have: `['Docker', 'AWS', 'Redis', 'CI/CD']`.

### Original Prompt Limitation (`prompts/candidate_scoring_v1.txt`)
V1 provides rubric maximums (`0-50`, `0-15`, `0-20`, `0-10`, `0-5`) without explicit proportional anchor formulas or strict 1-to-1 approved-skill partitioning, allowing holistic inflation on profiles missing multiple extracted must-have skills.

### Exact Prompt Change (`prompts/candidate_scoring_v2.txt`)
Added explicit proportional anchor baseline (`round(50 * matched_must_have_count / max(1, must_have_count))` with +/-3 project-depth adjustment), explicit band anchors for experience/projects/certifications, XML untrusted-data tags (`<job_requirements>`, `<candidate_profile>`), and strict partitioning of every approved skill into `matched_skills` or `missing_skills`.

### Observed Live Results (2026-12-18)

| Prompt Version | Candidate ID | Run 1 | Run 2 | Abs Diff |
|---|---|---:|---:|---:|
| `v1` | `CAN-001` | 95.0 | 95.0 | 0.0 |
| `v1` | `CAN-002` | 63.0 | 63.0 | 0.0 |
| `v1` | `CAN-005` | 66.0 | 66.0 | 0.0 |
| `v1` | `CAN-059` | 87.0 | 87.0 | 0.0 |
| `v1` | `CAN-060` | 87.0 | 87.0 | 0.0 |
| `v2` | `CAN-001` | 90.0 | 90.0 | 0.0 |
| `v2` | `CAN-002` | 59.0 | 59.0 | 0.0 |
| `v2` | `CAN-005` | 67.0 | 67.0 | 0.0 |
| `v2` | `CAN-059` | 77.0 | 77.0 | 0.0 |
| `v2` | `CAN-060` | 77.0 | 77.0 | 0.0 |

- **Mean Absolute Difference (`v1`):** `0.0`
- **Mean Absolute Difference (`v2`):** `0.0`
- **Live Stability Test (`CAN-001` on `v2`):** `90.0` vs `90.0` (`diff=0.0`, `within_tolerance=True`)
- **Live Identical Pair Test (`CAN-059` vs `CAN-060` on `v2`):** `77.0` vs `77.0` (`diff=0.0`, `within_tolerance=True`)
- **Interpretation:** On `qwen/qwen3.8-27b` at `temperature=0.0`, both V1 and V2 achieved `0.0` run-to-run variance and `0.0` identical-pair divergence. V2 did not alter repeatability (already `0.0`), while its proportional anchoring visibly tightened score calibration on partial matches (`CAN-059`/`CAN-060` shifted from `87.0` to `77.0` when `Django` and `Distributed Systems` were absent).
- **Remaining Limitations:** Small 5-candidate sample against 1 JD; Groq free-tier TPM/RPM bursts require `Retry-After` backoff (~18s per window).

---

## 5. Issues Found & Fixed During Audit

1. **Retired Model ID on Groq Account:** Default `llama-3.3-70b-versatile` returned HTTP 404 (`model_not_found`). Verified live `/models` list and updated default to `qwen/qwen3.8-27b` (supporting `openai/gpt-oss-120b` and `openai/gpt-oss-20b`).
2. **Reasoning Model Token Budget in `test_connection()`:** `max_tokens=32` caused `gpt-oss-*` models to emit `json_validate_failed`. Increased to `500` (and `1200`/`1500` for extraction/scoring).
3. **Groq Free-Tier 429 Recovery:** Initial 1s/2s/4s backoff failed under ~18s TPM windows. Updated `GroqClient` to honor `Retry-After` response headers (`max_retries=4, base_backoff=2.0`) and added `0.5s` pacing in `views/ai_analysis.py`.
4. **Live Hard Filter Preview Lag & Unused Controls:** Wired current widget values into `views/job_description.py` preview, wired `max_shortlist` cap and configurable bands into `views/shortlist.py`/`views/settings.py`, added top-2 comparison export fallback in `views/reports.py`, and fixed `.abs_difference` in `scripts/run_evaluation.py`.
