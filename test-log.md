# TalentMatch AI — Test & Experiment Log

**Project:** TalentMatch AI — Intelligent Resume Shortlisting Assistant  
**Assignment ID:** AI-12  
**Test Execution Date:** 2026-12-18  
**Environment:** Windows 11 • Python 3.11.9 • Streamlit 1.68.0 • Pandas 2.3.3 • Pydantic 2.14.4 • Pytest 8.4.2 • Groq Model `qwen/qwen3.8-27b`

---

## 1. Historical Baseline Automated Test Snapshot (Pre-UI Redesign)

- **Command Executed:** `.venv\Scripts\python.exe -m pytest tests\ -v`
- **Historical Milestone Outcome:** **41 passed in 5.21s** (0 failed, 0 skipped, 0 mocked failures; earlier `35 passed in 2.26s` baseline preceded SQLite persistence & rate-limiter test additions; see Section 9 below for the latest `45 passed` pre-submission verification run).
- **Live Groq Integration Summary:** Executed cleanly against live Groq API using `qwen/qwen3.8-27b` (V1 vs. V2 experiment) and `openai/gpt-oss-20b` (Stages 1–4 optimization benchmarks up to 52/52 eligible candidates). Persistence restoration and refresh/restart recovery tests were verified using local SQLite + mocked/pre-computed records (`tests/test_persistence.py` + `AppTest`) without consuming additional Groq quota.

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

## 5. Issues Found & Fixed During Audit & Optimization

### Original Manual 52-Candidate Failure Evidence (Preserved Baseline)
- **Total Eligible Candidates:** `52`
- **Successful Evaluations:** `34`
- **Failed Evaluations:** `18` (`65.4%` completion rate)
- **Elapsed Time:** `2651.04s` (~44.2 minutes)
- **Observed Errors:** `Groq API rate limit exceeded after multiple retries`, `Candidate CAN-018 failed schema/range validation with four CandidateEvaluationSchema validation errors`, excessive execution time, incomplete evaluation.

### Root Causes & Applied Optimizations
1. **Retired Model ID & Reasoning Token Bloat:** `llama-3.3-70b-versatile` returned 404; reasoning models without `reasoning_effort="low"` spent `1,167` reasoning tokens + `960` prompt tokens = `2,309` tokens/candidate on an `8,000 TPM` / `100 RPD` free-tier limit. Switched default to `openai/gpt-oss-20b` (`reasoning_effort="low"`) and compressed `prompts/candidate_scoring_v2.txt` to ~`522` prompt tokens (`~1,250` total tokens/candidate).
2. **Groq Free-Tier TPM/RPD Scheduling (`core/rate_limiter.py`):** Added proactive `x-ratelimit-*` header tracking (`remaining_tokens`, `reset_tokens_sec`, `remaining_requests`) and immediate `GroqQuotaExhaustedError` fail-fast on RPD/TPD exhaustion (0 wasted retries).
3. **Structured Output Corrective Retry (`core/ai_engine.py`):** Added one bounded corrective retry on `ValidationError`/`GroqResponseError` without clamping invalid scores or inventing missing fields.
4. **Checkpointing, Pause & Resume (`core/evaluation_runner.py`, `views/ai_analysis.py`):** Incremental per-candidate checkpointing, identical-profile cache sharing (`CAN-059`/`CAN-060`), rerun guard, Resume Pending, Retry Failed, and partial shortlist banner.

### Post-Optimization Live Benchmark Results (`openai/gpt-oss-20b`, Python Developer JD)

| Stage | Target | Succeeded | Failed | Elapsed (s) | Avg (s/cand) | Total Tokens | Rate-Limit Hits (429) | Retries | Cache Hits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline (Pre-Fix) | 52 | 34 | 18 | 2651.04 | 77.97 | N/A | Multiple | Exhausted | 0 |
| Stage 1 (incl. `CAN-018`) | 3 | 3 | 0 | 3.35 | 1.12 | 3,732 | 0 | 0 | 0 |
| Stage 2 | 5 | 5 | 0 | 65.49 | 13.10 | 6,182 | 0 | 0 | 0 |
| Stage 3 | 10 | 10 | 0 | 71.86 | 7.19 | 13,061 | 1 | 1 | 0 |
| **Stage 4 (Full Eligible)** | **52** | **52** | **0** | **540.68** | **10.40** | **65,088** | **0** | **0** | **1** |

---

## 6. UI/UX Redesign Regression & Visual QA Results (2026-12-18)

- **Automated + UI Regression Suite:** `.venv\Scripts\python.exe -m pytest tests\ -v` -> **45 passed in 12.52s** (41 existing backend/persistence tests + 4 multi-page `AppTest` suites in `tests/test_ui_regression.py` covering all 9 pages in empty/populated states, grouped navigation, theme switching without Groq calls, reduced motion, destructive confirmations, filters, refresh recovery, and workspace isolation).
- **Headless Chrome Browser Verification (`docs/screenshots/`):**
  - Inspected all 9 pages at `1440×900` desktop (`scrollW=1440`, `clientW=1440`, `errors=0`), Overview in Light Mode (`10_overview_light.png`), and Overview at `390×844` mobile (`scrollW=390`, `clientW=390`).
  - Visual screenshot inspection caught and resolved: (1) workflow stepper HTML indentation rendering nodes 2–6 as a code block, (2) uneven KPI card heights on Overview and AI Analysis, and (3) Light Mode header/sidebar/secondary-button text contrast.

---

## 7. Final UI/UX Polish & 6-Viewport Verification Results (2026-12-18)

- **Automated + UI Regression Suite (Final Polish):** `.venv\Scripts\python.exe -m pytest tests\ -v` -> **45 passed in 7.90s** (zero failures, zero skipped, zero tests modified or removed).
- **Zero-Quota Headless Chrome CDP Verification (`docs/screenshots/`):**
  - All 9 pages verified at `1440×900` (`scrollW=1440`, `clientW=1440`, `errors=0`), with equal KPI card heights (`118px` across Overview, Candidate Management, AI Analysis, Ranked Shortlist, and Reports & Analytics) and `Settings` positioned at `571px` bottom (no sidebar scrolling needed).
  - Multi-viewport matrix verified on `1920×1080` (`kpiHeights=[121]*6`), `1366×768` (`kpiHeights=[116]*6`), `1024×768` (`[130, 130, 130, 114, 114, 114]`), `768×1024` tablet (`12_overview_tablet.png`, `kpiHeights=[114]*6`), and `390×844` mobile (`11_overview_mobile.png`, `scrollW=390`).
  - Dark and Light mode Overview verified (`01_overview_dark.png`, `10_overview_light.png`); AI Analysis verified without masked API key fragment (`04_ai_analysis_dark.png`).
- **Visual verification (`docs/screenshots/`):**
  - Visually polish audit resolved: (1) Material outline sidebar icons (`icon=":material/..."`) + left alignment + `260px` width, (2) stroke-only SVG KPI icons and improved dark/light muted contrast, (3) Markdown negative bottom-margin overlap on `WORKSPACE` / `AI RECRUITMENT` headers, and (4) `768×1024` tablet column wrapping (`@media (max-width: 900px) and (min-width: 641px)`).

---

## 8. Live Groq Unclear-JD Verification (2026-12-18)

- **Test Type:** **Live Groq API** (`core/ai_engine.py::extract_skills_from_jd`, `0` candidate profiles evaluated)
- **Date:** `2026-12-18`
- **Configured Model:** `openai/gpt-oss-20b` (`temperature=0.0`, `reasoning_effort="low"`)
- **API Requests Consumed:** `1` (`520` total tokens: `486` prompt, `34` completion, `0.643s` latency)
- **Actual Input:**
  - `job_title`: `""` (resolved to `"Untitled Role"`)
  - `job_description`: `"We are looking for a talented and motivated employee to join our organization. The candidate should have a positive attitude and be willing to learn."`
- **Actual Response:**
  ```json
  {
    "job_title": "Untitled Role",
    "must_have_skills": [],
    "nice_to_have_skills": [],
    "has_clear_skills": false,
    "warning_message": "No clear job-relevant skills could be extracted from this job description. Please clarify the required technical skills before running candidate scoring."
  }
  ```
- **Expected Behavior:** Do not invent unsupported technical requirements; detect empty extracted skills (`has_clear_skills=False`) and emit a user clarification warning.
- **Actual Behavior:** Model returned empty `must_have_skills` and `nice_to_have_skills`; validation returned `has_clear_skills=False` and the expected clarification warning.
- **Status:** **PASS**

---

## 9. Final Pre-Submission Automated Verification Summary (2026-12-18)

- **Command Executed:** `.venv\Scripts\python.exe -m pytest tests\ -v`
- **Result:** **45 passed**, **0 failed**, **0 skipped**
- **Actual Execution Time:** `8.03s` (Python `3.11.9`, Pytest `8.4.2`)
- **Verification Scope:** All 8 test files (`tests/test_ai_engine.py`, `tests/test_data_validation.py`, `tests/test_filters.py`, `tests/test_persistence.py`, `tests/test_rate_limiter_and_runner.py`, `tests/test_responsible_ai.py`, `tests/test_scoring.py`, `tests/test_ui_regression.py`) run cleanly without modifying or weakening any assertions.
- **Git Branch at Verification:** `feat/ui-ux-redesign` (verified prior to final documentation commit following `dae3f73`)

---

## 10. Premium UI/UX Refinement, Typography & Theme Contrast Verification (2026-12-18)

- **Automated + UI Regression Suite:** `.venv\Scripts\python.exe -m pytest tests\ -v` → **47 passed in 8.95s** (`45` unmodified existing tests + `2` new UI refinement tests: `test_ui_refinement_theme_tokens_plotly_and_brand_css`, `test_ui_refinement_light_mode_and_reduced_motion_render`; `0` failed, `0` skipped).
- **Zero-Quota Headless Chrome CDP Audit (`docs/screenshots/premium-refinement/`):**
  - Inspected all 9 populated pages in **Dark Mode** (`1440×900`) and **Light Mode** (`1440×900`) plus close-up branding shots and 7 responsive viewports (`1920×1080`, `1440×900`, `1366×768`, `1024×768`, `768×1024`, `390×844`, `360×800`).
  - Confirmed `Space Grotesk` (`26px` desktop brand title, `brandClip=False` across `768px–1920px`), `Inter`, and `IBM Plex Mono` typography; `27–31px` top breadcrumb offset; equal row KPI card heights; and WCAG AA contrast (`10.35:1–18.0:1`) on headings, KPIs, text inputs, selectboxes (`17.85:1` Light Mode), and alert banners (`17.06:1` Light Mode).
  - Consumed `0` Groq API requests/tokens (`ws=ui-refine-qa` temporary workspace cleaned up after capture).


---

## 11. Final Production Release Regression & Browser Verification (2026-12-19)

- **Automated Test Suite:** `.venv\Scripts\python.exe -m pytest tests\ -v` → **52 passed**, **0 failed**, **0 skipped** in **12.33s** (Python `3.11.9`, Pytest `8.4.2`) across all 9 test files (`test_ai_engine.py`, `test_data_validation.py`, `test_filters.py`, `test_persistence.py`, `test_rate_limiter_and_runner.py`, `test_responsible_ai.py`, `test_robot_companion.py`, `test_scoring.py`, `test_ui_regression.py`).
- **3D Robot Companion Chrome CDP Verification (`scripts/verify_robot_chrome.py`):**
  - `Frontend ES Unit Tests`: `4/4` checks passed (`locomotion_bounds_clamp_ok`, `wheel_rotation_math_ok`, `all_21_states_and_10_expressions_ok`, `behavior_priority_cooldown_dedup_sleep_ok`), `modelSource: "glb"`, `hasAllRequiredJoints: true`, `drawCalls: 18`, `triangles: 11224`.
  - Placement geometry: `sidebarWidth: 288`, `iframeRect.top: 2`, `iframeRect.bottom: 62`, `brandRect.top: 64.23` (zero overlap, zero clipping, zero page/iframe console errors).
  - Click interaction triggered `WAVE` / `happy`; Light mode verified `wheelRotationLeft: 23.417`.
- **All-9-Page & 7-Viewport Browser Acceptance (`docs/screenshots/final-release/`):**
  - All 9 pages loaded with zero Streamlit exceptions and zero JS console errors (`0` Groq API requests/tokens consumed).
  - All 7 responsive viewports (`1920×1080`, `1440×900`, `1366×768`, `1024×768`, `768×1024`, `390×844` with open mobile sidebar, `360×800`) passed `scrollWidth <= innerWidth` with zero horizontal overflow.
