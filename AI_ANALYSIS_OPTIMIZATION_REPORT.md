# TalentMatch AI — AI Analysis Optimization Report

**Date:** 2026-12-18  
**Assignment ID:** AI-12  
**Live Local URL:** http://localhost:8501

---

## 1. Root Causes Identified

1. **Severe Groq Free-Tier Quota Constraints (Observed from Live API Headers):**
   - `x-ratelimit-limit-tokens`: **`8,000` TPM** (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`) / `6,000` TPM (`allam-2-7b`).
   - `x-ratelimit-limit-requests`: **`100` RPD** (daily request cap per model).
2. **Excessive Token Consumption per Candidate (`2,309` tokens/call):**
   - `prompts/candidate_scoring_v2.txt` consumed `960` prompt tokens (`3,284` chars).
   - Default reasoning mode generated `1,167` hidden `reasoning_tokens` (`1,349` total completion tokens).
   - On an `8,000 TPM` limit, `2,309` tokens/candidate capped throughput to ~3 candidates/min, causing constant TPM 429 bursts, repeated retries, and **`2,651.04s` (~44 min)** total runtime.
3. **Daily Quota Exhaustion Treated as Transient 429 & Missing Scheduler:**
   - `GroqClient` did not inspect `x-ratelimit-remaining-*` headers proactively and retried `requests per day (RPD)` 429 errors repeatedly instead of failing fast and pausing cleanly.
   - `qwen/qwen3.8-27b` hit `100/100` RPD exhaustion mid-batch.
4. **No Bounded Corrective Retry on Schema Errors (`CAN-018`):**
   - Any transient LLM JSON/schema mismatch (missing fields or wrong types) immediately failed permanently without a corrective validation-feedback retry.
5. **No Pause / Resume / Incremental Checkpointing in UI:**
   - Partial progress could not be resumed selectively or paused cleanly without restarting or losing UI telemetry.

---

## 2. Source Files Modified & Created

- **Created [core/rate_limiter.py](file:///c:/TalentMatch-AI/core/rate_limiter.py):** `GroqRateLimitScheduler`, `RateLimitSnapshot`, `GroqDailyQuotaError`, `parse_groq_duration()`, `is_daily_quota_message()`, proactive TPM wait before hitting 429s, and bounded exponential backoff with jitter honoring `Retry-After`.
- **Created [core/evaluation_runner.py](file:///c:/TalentMatch-AI/core/evaluation_runner.py):** `execute_evaluation_queue()` with per-candidate incremental checkpointing, duplicate-rerun guard (`analysis_in_progress`), cooperative pause, quota-aware queue suspension, `get_pending_candidate_ids()`, and identical-profile cache sharing.
- **Updated [core/groq_client.py](file:///c:/TalentMatch-AI/core/groq_client.py):** Integrated `with_raw_response` header/usage capture, `GroqQuotaExhaustedError` immediate RPD/TPD stop, `reasoning_effort="low"` for reasoning models (`openai/gpt-oss-20b` default), and per-call token/latency telemetry.
- **Updated [prompts/candidate_scoring_v2.txt](file:///c:/TalentMatch-AI/prompts/candidate_scoring_v2.txt):** Compressed prompt from `960` to `~522` prompt tokens (`~46%` reduction) while retaining all untrusted-data boundaries, anti-inference rules, rubric anchors, and 2-line justification constraints.
- **Updated [core/ai_engine.py](file:///c:/TalentMatch-AI/core/ai_engine.py):** Strict `CandidateEvaluationSchema` (`min_length=2, max_length=2` justification, no clamping), single bounded corrective retry (`_run_corrective_retry`) on `ValidationError`/`GroqResponseError`, normalized cache keys including `RUBRIC_SIGNATURE`, and `estimated_tokens=1350` pacing.
- **Updated [core/session_state.py](file:///c:/TalentMatch-AI/core/session_state.py):** Added queue status, pause flag, cache hits, API requests, total tokens, and rate-limit snapshot keys.
- **Updated [views/ai_analysis.py](file:///c:/TalentMatch-AI/views/ai_analysis.py) & [views/shortlist.py](file:///c:/TalentMatch-AI/views/shortlist.py):** Added status states (`Preparing analysis`, `Evaluating candidates`, `Waiting for API quota`, `Analysis paused`, `Analysis completed`, `Analysis partially completed`, `Evaluation failed`), ETA, live quota telemetry, Pause/Resume/Retry/Export controls, and partial-results warning banner.
- **Created [tests/test_rate_limiter_and_runner.py](file:///c:/TalentMatch-AI/tests/test_rate_limiter_and_runner.py):** Added regression tests for duration parsing, `Retry-After`, daily quota fail-fast, corrective retry repair & failure, pause/resume/retry checkpointing, duplicate-rerun protection, identical-profile cache sharing, and cache invalidation.

---

## 3. Before-and-After Benchmark Comparison

| Metric | Original Run (Pre-Fix) | Optimized Run (Stage 4, `openai/gpt-oss-20b`) | Improvement |
|---|---:|---:|---|
| Eligible Candidates | 52 | 52 | Same workload |
| Successful Evaluations | 34 | **52** | **+18 (+52.9% more completed)** |
| Failed Evaluations | 18 | **0** | **100% failure elimination** |
| Completion Rate | 65.4% | **100.0%** | **+34.6 percentage points** |
| Total Elapsed Time | 2,651.04s (~44.2 min) | **540.68s (~9.0 min)** | **79.6% faster (4.9x speedup)** |
| Rate-Limit Errors (429) | Frequent / Exhausted | **0** | **Proactive TPM scheduler** |
| Total Tokens / Request | ~2,309 | **~1,276** | **44.7% token reduction** |
| Cache Hits (`CAN-059`/`060`) | 0 | **1** | Identical pair shared cache |

### Staged Benchmark Results (`openai/gpt-oss-20b`, Python Developer JD)

| Stage | Target | Succeeded | Failed | Elapsed (s) | Avg (s/cand) | Tokens | 429 Hits | Retries | Remaining RPD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stage 1 (incl. `CAN-018`) | 3 | 3 | 0 | 3.35 | 1.12 | 3,732 | 0 | 0 | 94 / 100 |
| Stage 2 | 5 | 5 | 0 | 65.49 | 13.10 | 6,182 | 0 | 0 | 89 / 100 |
| Stage 3 | 10 | 10 | 0 | 71.86 | 7.19 | 13,061 | 1 | 1 | 79 / 100 |
| Stage 4 (Full Eligible) | 52 | 52 | 0 | 540.68 | 10.40 | 65,088 | 0 | 0 | 26 / 100 |

---

## 4. Schema Validation & API Quota Notes

- **`CAN-018` Validation:** Passed on `attempt=1` in Stage 1 (`openai/gpt-oss-20b`), Stage 4 (`52/52`), and `openai/gpt-oss-120b` during benchmarking, with strict `CandidateEvaluationSchema` validation intact and no score clamping.
- **Physical Throughput Bound on Groq Free Tier:** With `8,000 TPM` and `~1,276` tokens/candidate, the theoretical minimum time for `51` uncached calls (`65,088` tokens) is `65,088 / 8,000 = 8.14 minutes` (`488s`). Our `540.68s` (`9.01 min`) run achieves **90.4% of theoretical free-tier TPM throughput**. Achieving a 2–5 minute wall-clock time for 52 uncached profiles requires either a higher-TPM Groq tier (`>= 20,000 TPM`) or fewer eligible candidates after hard filtering.
- **Daily RPD Cap:** Free-tier models enforce `100` requests/day (`RPD`). When exhausted, TalentMatch AI now stops immediately without wasting retries, preserves all completed results, and lets the user resume later or switch models.

---

## 5. Automated & Live Verification Summary

- **Automated Regression Suite:** `.venv\Scripts\python.exe -m pytest tests\ -v` -> **35 passed in 2.26s** (0 failed, 0 skipped).
- **UI Verification (`AppTest` across all 9 pages):** Passed with 0 exceptions including partial-evaluation banner & pause/resume controls.
- **Live Server:** Running at http://localhost:8501 (`task-336`).
