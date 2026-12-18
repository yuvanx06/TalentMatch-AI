# TalentMatch AI — Persistent Session & Evaluation Storage Report

**Date:** 2026-12-18  
**Assignment ID:** AI-12  
**Live Local URL:** http://localhost:8501

---

## 1. Root Cause

Previously, TalentMatch AI stored datasets, job descriptions, extracted/approved skills, evaluation records, and shortlists exclusively inside Streamlit's in-memory `st.session_state`. Because `st.session_state` is bound to a single active browser WebSocket session, refreshing the browser (`F5`) or restarting the Streamlit server discarded all state and required re-running Groq evaluations.

---

## 2. Inspection & Recovery of Previous 52 Evaluation Results

- **Inspection Performed:** Checked the workspace directory (`c:\TalentMatch-AI`), `core/`, `data/`, `.streamlit/`, and previous benchmark task logs (`task-330.log`).
- **Finding:** No SQLite database, JSON checkpoint, or serialized evaluation cache existed on disk prior to this fix. The earlier 52-candidate Stage 4 benchmark (`task-330`) executed in an ephemeral script dictionary (`state = {}`) and printed only aggregate metrics plus the top 5 summary rows (`CAN-001`, `CAN-059`, `CAN-060`, `CAN-003`, `CAN-006`) to logs.
- **Recovery Status:** The individual JSON scores, matched/missing skills, and 2-line justifications for those previous 52 evaluations **could not be recovered** from disk and were **never fabricated or reconstructed**. Going forward, every live evaluation is persisted incrementally to SQLite immediately after each candidate completes.

---

## 3. Files Created & Modified

- **Created [core/persistence.py](file:///c:/TalentMatch-AI/core/persistence.py):**
  - `PersistenceStore` (SQLite with `WAL` mode, parameterized SQL queries, atomic `with self._connect()` transactions).
  - Tables: `workspace_state`, `candidate_evaluations`, `failed_evaluations`, `evaluation_cache`.
  - `restore_workspace_into_state()`, `export_session_json()`, `import_session_json()`, `sanitize_workspace_id()`, and `is_local_persistence_enabled()`.
- **Modified [core/ai_engine.py](file:///c:/TalentMatch-AI/core/ai_engine.py):** Added `compute_prompt_content_hash()` and included `prompt_content_hash` inside `compute_evaluation_cache_key()`.
- **Modified [core/session_state.py](file:///c:/TalentMatch-AI/core/session_state.py):** Added `persist_current_state()`, included `prompt_content_hash` in `compute_analysis_config_signature()`, and wired automatic SQLite persistence/invalidation into `set_active_dataset()`, `clear_active_dataset()`, `invalidate_if_stale()`, and `reset_entire_session()`.
- **Modified [core/evaluation_runner.py](file:///c:/TalentMatch-AI/core/evaluation_runner.py):** Persists each successful candidate evaluation (`save_single_evaluation`) or failure (`save_failed_evaluation`) atomically right after each candidate instead of waiting for the batch to finish.
- **Modified [app.py](file:///c:/TalentMatch-AI/app.py):** Automatically restores the active `?ws=<workspace_id>` workspace (defaulting locally to `local-default`) on startup/browser refresh with zero Groq API calls and displays a concise restoration/invalidation notification.
- **Modified [components/sidebar.py](file:///c:/TalentMatch-AI/components/sidebar.py):** Displays current Workspace ID, Storage Mode, and Last Saved timestamp.
- **Modified [views/ai_analysis.py](file:///c:/TalentMatch-AI/views/ai_analysis.py):** Added Persistent Storage & Session Recovery panel (status, last saved time, candidate/evaluated/pending counts, workspace switcher, Restore Previous Analysis, Export/Import Analysis Session JSON, confirmed Clear Saved Analysis, confirmed Start New Analysis).
- **Modified [views/job_description.py](file:///c:/TalentMatch-AI/views/job_description.py), [views/shortlist.py](file:///c:/TalentMatch-AI/views/shortlist.py), [views/comparison.py](file:///c:/TalentMatch-AI/views/comparison.py), [views/settings.py](file:///c:/TalentMatch-AI/views/settings.py):** Persisted JD updates, skill edits, human review statuses, comparison selections, score bands, and clear actions automatically.
- **Modified [.gitignore](file:///c:/TalentMatch-AI/.gitignore) & [README.md](file:///c:/TalentMatch-AI/README.md):** Excluded `data/.local_state/` and `*.db` files from Git; documented local persistence and Streamlit Cloud limitations.
- **Created [tests/test_persistence.py](file:///c:/TalentMatch-AI/tests/test_persistence.py):** Covers all 14 mandatory persistence scenarios + cloud mode isolation.

---

## 4. Storage Architecture & Cache Compatibility

- **SQLite Location:** `data/.local_state/talentmatch_local.db` (ignored by Git).
- **Strict Cache Compatibility Validation:** On restore, every stored evaluation is checked against:
  1. `dataset_signature` (SHA-256 of dataset)
  2. Candidate qualification fingerprint (`skills`, `experience_years`, `projects`, `certifications`)
  3. Approved `must_have_skills` & `nice_to_have_skills` + `min_experience`
  4. `groq_model`
  5. `prompt_version` AND `prompt_content_hash` (SHA-256 of actual prompt file contents)
  6. `rubric_signature` (`"50-15-20-10-5"`)
- If any input or prompt file changes, incompatible stored evaluations are automatically invalidated and the user is warned rather than displaying stale scores.

---

## 5. Refresh, Restart & Automated Test Results

- **Full Pytest Suite:** `.venv\Scripts\python.exe -m pytest tests\ -v` -> **41 passed in 5.21s** (0 failed, 0 skipped), including all 6 test functions covering the 14 mandatory persistence tests (`tests/test_persistence.py`):
  - Tests 1–9 (`test_p01_to_p09_dataset_jd_shortlist_analytics_restore_without_groq_calls`): Verified dataset, JD, compatible evaluations, shortlist review statuses, and analytics restore across fresh session/store instances with **0 Groq API calls**.
  - Test 10 (`test_p10_incompatible_cached_results_invalidated`): Verified prompt-hash/config mismatch invalidates incompatible records.
  - Test 11 (`test_p11_resume_pending_after_restore`): Verified resuming pending evaluations calls mocked Groq only for remaining pending candidates (`CAN-002`, `CAN-003`).
  - Test 12 (`test_p12_export_import_session_and_reject_pii_or_secrets`): Verified valid JSON round-trip and rejection of prohibited personal columns (`name`) or injected API keys (`GROQ_API_KEY`).
  - Tests 13–14 (`test_p13_p14_workspace_isolation_and_clear`): Verified strict `workspace_id` isolation (`ws-alpha` vs `ws-beta`) and safe clearing.
  - Cloud check (`test_cloud_mode_disables_shared_sqlite`): Verified `TALENTMATCH_DISABLE_SHARED_DB=1` disables shared SQLite cleanly.
- **Streamlit `AppTest` Browser-Refresh & Restart Simulation (`verify_persistence_e2e.py`):**
  - Session 1 loaded 60 candidates, saved Python Developer JD & skills, and persisted 2 evaluations.
  - Fresh `AppTest` Session 2 (`?ws=e2e-persist-verify`) automatically restored 60 candidates, JD, 2 evaluations, Ranked Shortlist, Reports & Analytics, and AI Analysis recovery panel with `"Restored workspace"` notification and **0 exceptions** (`APP_TEST_REFRESH_RESTART_E2E: OK`).

---

## 6. Security, Privacy & Cloud Deployment Limitations

- **Zero Credential Storage:** `GROQ_API_KEY` is never written to SQLite or exported JSON; JSON imports containing `api_key` / `GROQ_API_KEY` / `secrets` are rejected.
- **PII Enforcement on Restore & Import:** Restored and imported datasets run through `validate_candidates_csv()`, rejecting prohibited personal columns or embedded PII patterns.
- **Workspace Isolation:** All SQL queries scope strictly by `WHERE workspace_id = ?`, and the UI never lists or exposes other workspaces.
- **Streamlit Community Cloud Limitation:** Because Streamlit Community Cloud containers may restart or share a local filesystem across users, `is_local_persistence_enabled()` automatically disables shared SQLite persistence when `STREAMLIT_SHARING_MODE` or `/mount/src/` is detected. Cloud users should use **Export Analysis Session (.json)** and **Import Analysis Session (.json)** for portable recovery.

---

## 7. Remaining Issues

- Interactive Chrome DevTools visual clicking was not executed in this session (`chrome_devtools` MCP unavailable); live server is running at http://localhost:8501 (`task-422`) for direct browser verification.
- Because the previous 52-candidate run happened prior to implementing SQLite storage, one new evaluation run is needed to populate the local SQLite database for the first time (subsequent refreshes and restarts will restore automatically without re-calling Groq).
