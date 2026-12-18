# TalentMatch AI — UI/UX Redesign Baseline Audit

**Date:** 2026-12-18  
**Baseline Git Commit:** `9451c30` (`main`)  
**Redesign Branch:** `feat/ui-ux-redesign`  
**Rollback Strategy:** `git checkout main` or `git reset --hard 9451c30` cleanly restores the exact pre-redesign functional baseline; `data/.local_state/talentmatch_local.db` is untracked/ignored by `.gitignore` and preserved untouched.

---

## 1. Repository Structure Audited

- **Entrypoint:** `app.py` (page config, session init, SQLite restore, theme injection, sidebar navigation, 9-page router)
- **Core Backend (`core/`, preserved untouched for scoring/filtering/API/persistence):**
  - `groq_client.py`, `rate_limiter.py`, `ai_engine.py`, `evaluation_runner.py`, `scoring_engine.py`, `data_validator.py`, `data_processor.py`, `analytics.py`, `responsible_ai.py`, `persistence.py`, `session_state.py`
- **Frontend Components (`components/`):** `styles.py`, `cards.py`, `charts.py`, `sidebar.py`
- **Assets (`assets/`):** `logo.svg`, `styles.css`
- **Pages (`views/`):** `dashboard.py`, `candidate_upload.py`, `job_description.py`, `ai_analysis.py`, `shortlist.py`, `comparison.py`, `reports.py`, `responsible_ai.py`, `settings.py`
- **Tests (`tests/`):** 6 test modules, **41 tests passing in 3.39s** (`pytest tests/ -v`)

---

## 2. Existing Session State & Widget Keys Inventory

- **Session State Keys (`core/session_state.py`):**
  - Navigation & Appearance: `current_page`, `theme_mode` (`dark`/`light`), plus adding `reduced_motion` (`bool`)
  - Dataset: `candidates_df`, `dataset_source_name`, `validation_result`, `dataset_signature`
  - Job Config: `job_title`, `job_description`, `min_experience`, `degree_requirement`, `max_shortlist`, `score_threshold`, `extracted_must_have`, `extracted_nice_to_have`, `approved_must_have`, `approved_nice_to_have`, `extraction_warning`, `jd_signature`
  - Analysis & Queue: `filter_result`, `evaluations`, `evaluation_cache`, `failed_evaluations`, `results_df`, `analysis_signature`, `analysis_elapsed_sec`, `analysis_completed_count`, `analysis_status`, `analysis_status_message`, `analysis_pause_requested`, `analysis_in_progress`, `analysis_cache_hits`, `analysis_api_requests`, `analysis_total_tokens`, `rate_limit_snapshot`
  - Shortlist & Comparison: `review_status`, `selected_detail_candidate`, `compare_candidate_a`, `compare_candidate_b`
  - Responsible AI & Settings: `stability_test_result`, `identical_pair_result`, `groq_model`, `prompt_version`, `band_excellent_min`, `band_strong_min`, `band_moderate_min`, `confirm_clear_results`, `confirm_reset_app`, `confirm_clear_saved`
  - Persistence: `workspace_id`, `persistence_enabled`, `last_saved_at`, `_persistence_restored`, `_restored_notice`, `_restored_warning`
- **Existing Widget Keys:** `must_have_editor`, `nice_to_have_editor`, `review_select_{cid}`, `rai_payload_inspect_cid`, `rai_stab_cid`, `cancel_clear`, `cancel_reset`, `cancel_clear_saved`, `cancel_new_analysis`, `ws_id_switcher_input`, `session_json_uploader`

---

## 3. Baseline Functional & Visual Observations

- All 41 backend/persistence tests pass cleanly (`3.39s`).
- Current UI uses basic flat KPI cards, plain radio list in the sidebar (without grouped sections), basic Plotly charts, minimal workflow visualization on Overview, no Candidate Detail inspector on Candidate Management, no Radar comparison chart or normalized component tooltips on Candidate Comparison, and basic metrics on Reports & Responsible AI.
- **Redesign Goal:** Elevate all 9 pages to a cohesive hybrid Enterprise SaaS + Futuristic AI design system (Section 6 palette, Section 7 typography, Section 8–9 grouped navigation shell, Section 10 reusable component library, Section 20–22 accessibility & reduced-motion support) while preserving 100% of existing business logic, scoring, persistence, and tests.
