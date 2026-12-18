# TalentMatch AI — Intelligent Resume Shortlisting Assistant

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://talentmatch-ai-pro.streamlit.app/)

**Live Application:** https://talentmatch-ai-pro.streamlit.app/  
**Assignment ID:** AI-12  
**Category:** Generative AI  
**Tagline:** *Intelligent insights. Fairer shortlisting.*

---

## 1. Project Overview

**TalentMatch AI** is a modular, privacy-first recruitment decision-support application built with **Python 3.11**, **Streamlit**, **Groq**, **Pandas**, **Plotly**, and **Pydantic**. It helps recruiters upload anonymized candidate CSVs, extract structured job requirements from job descriptions using Generative AI, apply deterministic hard filters via Pandas, score eligible candidates transparently against a 100-point rubric, compare any two candidates side by side, and export ranked shortlists for human review.

> **Human Oversight Notice:** TalentMatch AI is a recruitment decision-support tool. Final hiring decisions must remain with qualified human reviewers. AI-generated scores are not definitive measures of candidate ability.

---

## 2. Problem Statement

Manual resume screening across dozens or hundreds of applicants is time-consuming, inconsistent, and vulnerable to subjective drift. Conversely, naive LLM-based resume screening risks transmitting personal identifiable information (PII), trusting unvalidated LLM math, applying inconsistent scoring criteria, or automating high-stakes employment decisions without human oversight.

---

## 3. Objectives

1. Upload and strictly validate anonymized candidate CSV profiles while rejecting personal-attribute columns.
2. Accept job descriptions and extract must-have vs. nice-to-have skills via the Groq API.
3. Apply deterministic minimum-experience and degree hard filters using Pandas before any AI calls.
4. Evaluate eligible candidates using Groq with strictly allowlisted, anonymized qualification fields.
5. Validate all AI outputs via Pydantic and compute final 0–100 scores locally using Pandas.
6. Identify matched and missing approved skills and provide concise two-line evidence-grounded justifications.
7. Rank candidates deterministically, support side-by-side two-candidate comparison, and visualize analytics with Plotly.
8. Enforce privacy, score stability testing, identical-profile verification, and human-in-the-loop review.

---

## 4. Key Features

- **Privacy-First CSV Ingestion:** Normalizes header case/whitespace, enforces the 6-column schema, blocks missing/duplicate/invalid records, scans for embedded PII patterns, and immediately rejects files containing prohibited personal columns (`name`, `age`, `gender`, `email`, `phone`, `photo`, etc.).
- **AI Skill Extraction & Recruiter Review:** Extracts normalized `must_have_skills` and `nice_to_have_skills` from JDs, warns on unclear JDs, and lets recruiters review/edit skills prior to scoring.
- **Deterministic Pandas Hard Filtering:** Filters by minimum experience and degree hierarchy before AI evaluation, reporting exact counts and exclusion reasons.
- **Evidence-Anchored Scoring Engine:** Evaluates only `skills`, `experience_years`, `projects`, and `certifications` (omitting `candidate_id` and `degree` from AI prompts), caches results by input hash, isolates failed calls, and computes totals locally via Pandas.
- **Automatic Local Persistence & Portable JSON Recovery:** Automatically checkpoints datasets, job configurations, evaluations, failures, cache entries, and review statuses to workspace-isolated local SQLite (`data/.local_state/talentmatch_local.db`) after every evaluation, surviving browser refreshes and server restarts without re-running Groq. Includes validated JSON session export/import for portable recovery.
- **Ranked Shortlist & Candidate Inspector:** Interactive filtering, equal-rank tie handling, descriptive score bands, per-component progress bars, human review status tagging, and CSV exports.
- **Side-by-Side Comparison:** Compares any two evaluated candidates across rubric scores, shared/unique skills, qualification gaps, and identical-qualification detection.
- **Responsible AI Dashboard:** Live payload privacy inspection, single-candidate repeatability check (5-point tolerance), and controlled identical-pair evaluation.
- **Responsive Luxury Editorial UI:** Dark and light themes with `Bricolage Grotesque`, `Manrope`, `Plus Jakarta Sans`, and `IBM Plex Mono` typography, accessible contrast, and reduced-motion support.
- **Animated 3D Robot Companion (Decorative):** Genuine real-time Three.js WebGL 3D robot (`talentmatch_robot.glb`) rendered above the sidebar brand with autonomous roaming, expressions, cursor tracking, click interactions, reduced-motion pause, and static SVG fallback. Purely decorative; does not participate in candidate scoring.

---

## 5. Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| Web UI | Streamlit |
| Generative AI | Groq API (`groq` Python SDK) |
| Data & Statistics | Pandas |
| Visualizations | Plotly |
| 3D Companion Frontend | HTML, CSS, JavaScript, Three.js `0.170.0` (WebGL / glTF 2.0) |
| Local Persistence | SQLite (`data/.local_state/`, local-only) & JSON Export/Import |
| Schema Validation | Pydantic v2 |
| Config Management | `python-dotenv` & `st.secrets` |
| Automated Testing | Pytest |
| Version Control & Hosting | Git, GitHub, Streamlit Community Cloud |

---

## 6. System Architecture

```mermaid
flowchart LR
    R[Recruiter] --> UI[Streamlit UI]
    UI --> VAL[CSV Validation & Privacy Guard]
    VAL --> FILT[Pandas Hard Filtering]
    UI --> JD[Groq Skill Extraction]
    JD --> EVAL[Groq Candidate Evaluation]
    FILT --> EVAL
    EVAL --> PVD[Pydantic Response Validation]
    PVD --> CALC[Pandas Score Calculation]
    CALC --> RANK[Ranking & Shortlist]
    RANK --> COMP[Comparison & Reports/Analytics]
    COMP --> REV[Human Review]
    UI <--> PERS[Session Persistence: SQLite / JSON]
    UI -. decorative only .-> BOT[3D Robot Companion Frontend]
```

---

## 7. Application Workflow

1. **Load or Upload Dataset** (`Candidate Management`): Load the 60-profile synthetic demo CSV or upload a custom anonymized CSV.
2. **Configure Role & Hard Filters** (`Job Description`): Load one of 6 sample JDs or enter a custom JD, extract skills via Groq, edit/approve skills, and configure minimum experience & degree requirements.
3. **Run AI Analysis** (`AI Analysis`): Review eligible candidate count and rubric, then evaluate eligible profiles with real-time progress, caching, and retry support.
4. **Review & Compare** (`Ranked Shortlist`, `Candidate Comparison`, `Reports & Analytics`): Inspect justifications, mark candidates for human review, compare pairs side by side, and export CSV/Markdown reports.
5. **Audit Governance** (`Responsible AI`, `Settings`): Inspect allowlisted AI payloads, run repeatability/identical-pair checks, switch prompt versions (`v1`/`v2`), and test Groq connectivity.

---

## 8. Folder Structure

```text
TalentMatch-AI/
│
├── app.py
├── requirements.txt
├── README.md
├── test-log.md
├── .env.example
├── .gitignore
├── LICENSE
│
├── .streamlit/
│   └── config.toml
│
├── data/
│   ├── candidates.csv
│   └── sample_job_descriptions.json
│
├── core/
│   ├── __init__.py
│   ├── groq_client.py
│   ├── rate_limiter.py
│   ├── ai_engine.py
│   ├── evaluation_runner.py
│   ├── data_validator.py
│   ├── data_processor.py
│   ├── scoring_engine.py
│   ├── analytics.py
│   ├── responsible_ai.py
│   ├── persistence.py
│   └── session_state.py
│
├── views/
│   ├── __init__.py
│   ├── dashboard.py
│   ├── candidate_upload.py
│   ├── job_description.py
│   ├── ai_analysis.py
│   ├── shortlist.py
│   ├── comparison.py
│   ├── reports.py
│   ├── responsible_ai.py
│   └── settings.py
│
├── components/
│   ├── __init__.py
│   ├── layout.py
│   ├── sidebar.py
│   ├── robot_companion.py
│   ├── cards.py
│   ├── charts.py
│   └── styles.py
│
├── frontend/
│   └── robot_companion/
│       ├── package.json
│       └── dist/
│           ├── index.html
│           ├── styles.css
│           ├── models/talentmatch_robot.glb
│           ├── src/
│           └── vendor/
│
├── prompts/
│   ├── skill_extraction.txt
│   ├── candidate_scoring_v1.txt
│   ├── candidate_scoring_v2.txt
│   └── candidate_justification.txt
│
├── assets/
│   ├── logo.svg
│   ├── styles.css
│   └── robot/
│       ├── model-license.txt
│       └── robot-fallback.svg
│
├── docs/
│   └── screenshots/
│       └── final-release/
│           └── (12 final release verification PNGs)
│
├── scripts/
│   ├── build_robot_glb.py
│   ├── generate_dataset.py
│   ├── run_evaluation.py
│   └── verify_robot_chrome.py
│
└── tests/
    ├── test_data_validation.py
    ├── test_filters.py
    ├── test_ai_engine.py
    ├── test_scoring.py
    ├── test_responsible_ai.py
    ├── test_rate_limiter_and_runner.py
    ├── test_persistence.py
    ├── test_robot_companion.py
    └── test_ui_regression.py
```

---

## 9. Dataset Source, Description & CSV Schema

- **Source:** Synthetic anonymized dataset generated deterministically by `scripts/generate_dataset.py` and saved at `data/candidates.csv`.
- **Size:** 60 profiles (`CAN-001` through `CAN-060`) spanning Python, Java, Full-Stack, Data Analytics, ML/AI, Cloud, DevOps, Cybersecurity, Networking, Databases, and QA Testing.
- **Controlled Fairness Pair:** `CAN-059` and `CAN-060` share identical qualifications with distinct anonymous IDs for consistency verification.

| Column | Type | Description | Passed to Groq? |
|---|---|---|---|
| `candidate_id` | string | Unique anonymous identifier (`CAN-001`) | No (local join only) |
| `degree` | string | Highest academic degree | No (hard filter only) |
| `experience_years` | float | Non-negative numeric years of experience | Yes |
| `skills` | string | Semicolon-separated technical skills | Yes |
| `projects` | string | Short project summary | Yes |
| `certifications` | string | Certifications or `none` | Yes |

---

## 10. Installation & Local Execution

### Windows
```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Run the Application
```bash
python -m streamlit run app.py
```

### Run Automated Tests
```bash
python -m pytest tests/ -v
```

---

### 11. Groq API Configuration & Model Used

1. Copy `.env.example` to `.env`:
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   GROQ_MODEL=openai/gpt-oss-20b
   ```
2. **Default Model:** `openai/gpt-oss-20b` (with `reasoning_effort="low"`, verified live on Groq's `/models` endpoint; also supports `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, and `allam-2-7b`, configurable via `GROQ_MODEL` environment variable, `.streamlit/secrets.toml`, or the in-app Settings page).
3. If `GROQ_API_KEY` is missing, dataset exploration, validation, and filtering remain available while live AI operations are gracefully disabled with setup instructions.

---

## 12. AI Workflow & Prompt Engineering

- Centralized prompt templates reside exclusively in `prompts/`:
  - `prompts/skill_extraction.txt`: Extracts explicit must-have and nice-to-have skills as JSON while rejecting discriminatory requirements and prompt injection.
  - `prompts/candidate_scoring_v1.txt`: Initial structured rubric prompt.
  - `prompts/candidate_scoring_v2.txt`: Improved deterministic scoring prompt adding explicit proportional anchor formulas, clear score bands, XML untrusted-data boundaries, and strict approved-skill partitioning.
  - `prompts/candidate_justification.txt`: Standalone two-line justification template.
- All Groq calls run at `temperature=0.0` with JSON mode, bounded exponential-backoff retries on rate limits/timeouts, immediate failure on authentication errors, and strict Pydantic validation.

---

## 13. Scoring Methodology

| Criterion | Max Points | Evaluated By |
|---|---:|---|
| Must-have skills | 50 | Groq (validated by Pydantic) |
| Nice-to-have skills | 15 (0 if none specified) | Groq (validated by Pydantic) |
| Relevant experience | 20 | Groq (validated by Pydantic) |
| Relevant projects | 10 | Groq (validated by Pydantic) |
| Relevant certifications | 5 | Groq (validated by Pydantic) |
| **Total Score** | **0 – 100** | **Calculated locally via Pandas** |

- **Absent Nice-to-Have Adjustment:** When a job description has zero approved nice-to-have skills, `nice_to_have_score` is fixed at `0` for all candidates and the remaining 85-point sum is scaled consistently to `round((raw_sum / 85.0) * 100.0, 1)`.
- **Descriptive Score Bands (not hiring decisions):** `90–100` Excellent documented match; `75–89` Strong documented match; `60–74` Moderate documented match; `0–59` Limited documented match.

---

## 14. Testing Results & Prompt Improvement Experiment

- **Current Automated & UI Regression Suite:** **52/52 tests passed** (`0` failed, `0` skipped — `.venv\Scripts\python.exe -m pytest tests\ -v` in `12.33s`) across all 9 test modules, covering CSV validation, privacy rejections, hard filters, rate-limit scheduling/RPD fail-fast, corrective schema retry, pause/resume checkpointing, duplicate-rerun protection, prompt-injection defense, ranking, comparison, CSV exports, SQLite session persistence, stale invalidation, V1/V2 template contracts, 3D robot companion assets/privacy/fallback, and Streamlit `AppTest` 9-page UI regression checks. *(Historical milestone snapshots: `35/35` in `2.26s` prior to persistence/UI suites; `41/41` in `5.21s` prior to `AppTest` UI suite; `45/45` after UI/UX redesign; `47/47` after premium UI refinement.)*
- **Frontend Three.js & WebGL Verification:** Verified via `scripts/verify_robot_chrome.py` in headless Chrome CDP (`4/4` ES module unit checks passed, `18` draw calls, `11,224` triangles, `0` page/iframe console errors).
- **Live Groq Full-Scale Benchmark (`openai/gpt-oss-20b`, 52 Eligible Candidates):** `52/52` succeeded (`100.0%` completion, `0` failed, `0` rate-limit errors, `540.68s` total / `10.40s` avg, `1` identical-profile cache hit on `CAN-059`/`CAN-060`). Earlier pre-optimization baseline (`2651.04s`, `34` succeeded / `18` failed) is preserved in [test-log.md](test-log.md).
- **Live Groq Unclear-JD Verification (`openai/gpt-oss-20b`):** Controlled 1-request check against a vague non-technical JD returned `must_have_skills=[]`, `nice_to_have_skills=[]`, `has_clear_skills=False` with a clarification warning and zero hallucinated requirements.
- **Historical Live Prompt V1 vs. V2 Experiment (`qwen/qwen3.8-27b`):** Executed via `python scripts/run_evaluation.py` across 5 eligible profiles x 2 uncached runs x 2 versions (`temperature=0.0`, cache bypassed). Both `v1` and `v2` achieved `0.0` mean absolute difference; `v2`'s proportional anchor formula tightened calibration on partial matches (`CAN-059`/`CAN-060`: `87.0` in `v1` -> `77.0` in `v2`). Full tables and model distinctions are recorded in [test-log.md](test-log.md).

---

## 15. Responsible AI Checks & Limitations

- **Safeguards:** Prohibited personal-attribute column rejection, embedded PII scanning, strict 4-field allowlist for Groq payloads, degree exclusion from AI scoring prompts, equal-rank tie handling, and prominent human-oversight notices.
- **Limitations:**
  1. Synthetic dataset profiles are concise summaries and do not replace full multi-page interviews or portfolio reviews.
  2. Live Groq inference requires a valid API key and is subject to provider rate limits and minor non-determinism across runs (monitored via the 5-point stability check, which is an academic consistency test rather than proof of fairness).
  3. Degree level inference uses keyword matching (`Associate`, `Bachelor`, `Master`, `Ph.D.`); unconventional degree titles may map to level `0` and require `"Any"` filter selection.

---

## 16. 3D Robot Companion (Decorative Frontend)

- **Model & Rendering:** Custom procedural glTF 2.0 binary (`frontend/robot_companion/dist/models/talentmatch_robot.glb`) rendered in real time via bundled Three.js `0.170.0` WebGL (`frontend/robot_companion/dist/`) with transparent background and no external CDN runtime dependency.
- **Animations & Interactions:** Autonomous roaming with wheel rotation, smooth acceleration/deceleration, 3D turning, blinking, digital facial expressions, cursor tracking, click/hover reactions (wave, jump, dance, spin), sleep/wake cycles, and privacy-safe non-identifying application state reactions.
- **Accessibility & Fallback:** Respects the in-app **Reduced Motion** preference and OS `prefers-reduced-motion` setting, and falls back gracefully to `assets/robot/robot-fallback.svg` when WebGL is unavailable.
- **Scope:** Strictly decorative UI companion; it does not access candidate PII or participate in candidate scoring.

---

### 17. Deployment Instructions & Cloud Storage Limitations (Streamlit Community Cloud)

> **Cloud Persistence Limitation:** Local SQLite persistence (`data/.local_state/talentmatch_local.db`) is enabled only for local runs. On Streamlit Community Cloud—where containers may restart or be shared across sessions—shared SQLite persistence is automatically disabled (`is_local_persistence_enabled() == False`) to prevent ephemeral data loss and cross-user data exposure. Use **Export Analysis Session (.json)** and **Import Analysis Session (.json)** on the AI Analysis page for portable session recovery in cloud deployments.

> **Deployment Status:** Live on Streamlit Community Cloud (`main` branch, `app.py`) at https://talentmatch-ai-pro.streamlit.app/. All source files, bundled Three.js vendor scripts, and `talentmatch_robot.glb` are committed and verified online with zero Node.js runtime build step required.

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and click **Create app**.
2. Select repository **`yuvanx06/TalentMatch-AI`**, branch **`main`**, and set **Main file path** to **`app.py`**.
3. Open **Advanced settings → Secrets** and add:
   ```toml
   GROQ_API_KEY = "your_actual_groq_api_key"
   GROQ_MODEL = "openai/gpt-oss-20b"
   ```
4. Click **Deploy** and verify all 9 pages load with the built-in synthetic dataset.

---

## 18. Links & Screenshots

- **GitHub Repository:** https://github.com/yuvanx06/TalentMatch-AI
- **Live Streamlit Application:** https://talentmatch-ai-pro.streamlit.app/
- **Cloud Deployment Screenshots (Captured via Headless Chrome on `https://talentmatch-ai-pro.streamlit.app/`):**
  - Overview (Dark): [01-overview-dark.png](docs/screenshots/cloud-deployment/01-overview-dark.png)
  - Overview (Light): [02-overview-light.png](docs/screenshots/cloud-deployment/02-overview-light.png)
  - Candidate Management: [03-candidate-management.png](docs/screenshots/cloud-deployment/03-candidate-management.png)
  - Job Description: [04-job-description.png](docs/screenshots/cloud-deployment/04-job-description.png)
  - AI Analysis Engine: [05-ai-analysis.png](docs/screenshots/cloud-deployment/05-ai-analysis.png)
  - Ranked Shortlist: [06-ranked-shortlist.png](docs/screenshots/cloud-deployment/06-ranked-shortlist.png)
  - Candidate Comparison: [07-candidate-comparison.png](docs/screenshots/cloud-deployment/07-candidate-comparison.png)
  - Reports & Analytics: [08-reports-analytics.png](docs/screenshots/cloud-deployment/08-reports-analytics.png)
  - Responsible AI: [09-responsible-ai.png](docs/screenshots/cloud-deployment/09-responsible-ai.png)
  - Settings: [10-settings.png](docs/screenshots/cloud-deployment/10-settings.png)
  - 3D Robot Companion Closeup: [11-robot-companion.png](docs/screenshots/cloud-deployment/11-robot-companion.png)
  - Mobile Sidebar (390×844): [12-mobile-sidebar.png](docs/screenshots/cloud-deployment/12-mobile-sidebar.png)

---

## 19. License & Third-Party Attribution

- **Project License:** MIT License — see [LICENSE](LICENSE).
- **3D Robot Model & Fallback SVG:** Original procedural glTF 2.0 model (`talentmatch_robot.glb`) and fallback SVG (`robot-fallback.svg`) authored for TalentMatch AI under the MIT License — see [assets/robot/model-license.txt](assets/robot/model-license.txt).
- **Three.js (`0.170.0`):** Bundled under the MIT License — see [frontend/robot_companion/dist/vendor/THREE_LICENSE.txt](frontend/robot_companion/dist/vendor/THREE_LICENSE.txt).
