"""Regression tests for rate-limit scheduling, quota exhaustion, corrective retry, checkpointing, and resume."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import httpx
import pandas as pd
import pytest
from groq import RateLimitError

from core.ai_engine import compute_evaluation_cache_key, evaluate_candidate
from core.evaluation_runner import execute_evaluation_queue, get_pending_candidate_ids
from core.groq_client import GroqClient, GroqQuotaExhaustedError, GroqResponseError
from core.rate_limiter import GroqDailyQuotaError, GroqRateLimitScheduler, parse_groq_duration
from core.session_state import init_session_state, invalidate_if_stale


def _mock_resp(content: str, headers: dict | None = None, prompt_toks: int = 500, comp_toks: int = 250) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        headers=headers or {},
        usage=SimpleNamespace(
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            total_tokens=prompt_toks + comp_toks,
        ),
    )


def _valid_payload(must: int = 40) -> str:
    return json.dumps(
        {
            "must_have_score": must,
            "nice_to_have_score": 10,
            "experience_score": 15,
            "projects_score": 8,
            "certifications_score": 3,
            "matched_skills": ["Python", "SQL"],
            "missing_skills": ["Docker"],
            "strengths": ["Python APIs"],
            "qualification_gaps": ["Docker missing"],
            "justification": ["Matches Python and SQL.", "Docker requires verification."],
        }
    )


def test_parse_groq_duration_and_retry_after():
    """Duration parser handles compound Groq reset formats and Retry-After headers."""
    assert parse_groq_duration("14m24s") == pytest.approx(864.0)
    assert parse_groq_duration("1h2m3s") == pytest.approx(3723.0)
    assert parse_groq_duration("9.165s") == pytest.approx(9.165)
    assert parse_groq_duration("500ms") == pytest.approx(0.5)

    sched = GroqRateLimitScheduler(max_auto_wait_sec=60.0)
    wait = sched.compute_retry_wait(attempt=0, base_backoff=1.0, retry_after_header="12s")
    assert wait >= 12.35


def test_daily_quota_exhaustion_stops_immediately():
    """Daily RPD/TPD exhaustion raises GroqQuotaExhaustedError with zero retries."""
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, request=req, headers={"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "14m24s"})
    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = RateLimitError(
        "Rate limit reached on requests per day (RPD): Limit 100, Used 100. Please try again in 14m24s.",
        response=resp,
        body=None,
    )
    client = GroqClient(api_key="test_key", max_retries=4, sdk_client=mock_sdk)
    with pytest.raises(GroqQuotaExhaustedError) as exc_info:
        client.chat_json("sys", "usr")
    assert mock_sdk.chat.completions.create.call_count == 1
    assert "14m24s" in exc_info.value.reset_display

    # Subsequent call blocked proactively by scheduler when remaining_requests == 0
    sched = GroqRateLimitScheduler()
    sched.update_from_response({"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "10m"}, None)
    with pytest.raises(GroqDailyQuotaError):
        sched.check_and_wait_before_request()


def test_corrective_retry_repairs_invalid_response_and_rejects_persistent_error():
    """Single bounded corrective retry fixes schema errors once; persistent missing fields fail cleanly."""
    bad_missing_fields = json.dumps({"must_have_score": 40, "justification": ["Only one line"]})
    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = [
        _mock_resp(bad_missing_fields),
        _mock_resp(_valid_payload(40)),
    ]
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    row = {"candidate_id": "CAN-018", "degree": "B.Tech", "experience_years": 2.0, "skills": "Python; SQL", "projects": "ML", "certifications": "none"}
    rec = evaluate_candidate(client, row, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0)
    assert rec.corrective_retried is True
    assert rec.must_have_score == 40
    assert mock_sdk.chat.completions.create.call_count == 2

    # Persistent out-of-range/missing fields fail without clamping after 1 corrective retry
    mock_sdk_fail = MagicMock()
    mock_sdk_fail.chat.completions.create.side_effect = [
        _mock_resp(bad_missing_fields),
        _mock_resp(bad_missing_fields),
    ]
    client_fail = GroqClient(api_key="test_key", sdk_client=mock_sdk_fail)
    with pytest.raises(GroqResponseError):
        evaluate_candidate(client_fail, row, "Python Dev", ["Python", "SQL"], ["Docker"], 2.0)
    assert mock_sdk_fail.chat.completions.create.call_count == 2


def test_queue_checkpoint_pause_resume_and_retry_failed():
    """Partial results are preserved on pause/failure; resume and retry process only pending/failed."""
    state: dict = {}
    init_session_state(state)
    state["job_title"] = "Python Dev"
    state["approved_must_have"] = ["Python", "SQL"]
    state["approved_nice_to_have"] = ["Docker"]

    eligible_df = pd.DataFrame(
        [
            {"candidate_id": "CAN-001", "degree": "B.S.", "experience_years": 4.0, "skills": "Python; SQL", "projects": "API", "certifications": "none"},
            {"candidate_id": "CAN-002", "degree": "B.S.", "experience_years": 3.0, "skills": "Python", "projects": "CLI", "certifications": "none"},
            {"candidate_id": "CAN-003", "degree": "M.S.", "experience_years": 5.0, "skills": "Python; SQL; Docker", "projects": "EKS", "certifications": "AWS"},
        ]
    )

    # First run: CAN-001 succeeds, CAN-002 fails validation (2 calls), CAN-003 hits daily quota
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_429 = httpx.Response(429, request=req)
    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = [
        _mock_resp(_valid_payload(44)),  # CAN-001
        _mock_resp("not json"),          # CAN-002 attempt 1
        _mock_resp("still not json"),    # CAN-002 corrective retry
        RateLimitError("requests per day (RPD): Limit 100, Used 100", response=resp_429, body=None),  # CAN-003
    ]
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    summary = execute_evaluation_queue(state, client, eligible_df, ["CAN-001", "CAN-002", "CAN-003"])
    assert summary.status == "paused"
    assert summary.succeeded == 1
    assert "CAN-001" in state["evaluations"]
    assert "CAN-002" in state["failed_evaluations"]
    assert "CAN-003" in state["failed_evaluations"]
    assert len(state["results_df"]) == 1

    # Resume pending/retry failed: CAN-001 is skipped, CAN-002 and CAN-003 succeed
    mock_sdk_2 = MagicMock()
    mock_sdk_2.chat.completions.create.side_effect = [
        _mock_resp(_valid_payload(30)),
        _mock_resp(_valid_payload(48)),
    ]
    client_2 = GroqClient(api_key="test_key", sdk_client=mock_sdk_2)
    pending = get_pending_candidate_ids(eligible_df, state["evaluations"])
    assert pending == ["CAN-002", "CAN-003"]
    summary_2 = execute_evaluation_queue(state, client_2, eligible_df, pending)
    assert summary_2.status == "completed"
    assert summary_2.succeeded == 3
    assert summary_2.failed == 0
    assert mock_sdk_2.chat.completions.create.call_count == 2


def test_duplicate_request_prevention_and_identical_cache_reuse():
    """In-progress guard blocks duplicate rerun execution; identical profiles share cache."""
    state: dict = {}
    init_session_state(state)
    state["job_title"] = "Python Dev"
    state["approved_must_have"] = ["Python", "SQL"]
    state["approved_nice_to_have"] = ["Docker"]
    state["analysis_in_progress"] = True

    eligible_df = pd.DataFrame(
        [
            {"candidate_id": "CAN-059", "degree": "B.S.", "experience_years": 3.0, "skills": "Python; SQL", "projects": "API", "certifications": "AWS"},
            {"candidate_id": "CAN-060", "degree": "B.S.", "experience_years": 3.0, "skills": "Python; SQL", "projects": "API", "certifications": "AWS"},
        ]
    )
    mock_sdk = MagicMock()
    client = GroqClient(api_key="test_key", sdk_client=mock_sdk)
    dup_summary = execute_evaluation_queue(state, client, eligible_df, ["CAN-059", "CAN-060"])
    assert dup_summary.status_message == "Evaluation already in progress."
    assert mock_sdk.chat.completions.create.call_count == 0

    # Clear guard and run both identical profiles: only 1 API call + 1 cache hit!
    state["analysis_in_progress"] = False
    mock_sdk.chat.completions.create.return_value = _mock_resp(_valid_payload(42))
    run_sum = execute_evaluation_queue(state, client, eligible_df, ["CAN-059", "CAN-060"])
    assert run_sum.succeeded == 2
    assert run_sum.cache_hits == 1
    assert mock_sdk.chat.completions.create.call_count == 1
    assert state["evaluations"]["CAN-059"].must_have_score == state["evaluations"]["CAN-060"].must_have_score

    # Cache key changes when prompt_version or rubric changes
    k1 = compute_evaluation_cache_key({"skills": "Python", "experience_years": 3.0, "projects": "API", "certifications": "none"}, "Dev", ["Python"], [], 2.0, "m", "v2")
    k2 = compute_evaluation_cache_key({"skills": "Python", "experience_years": 3.0, "projects": "API", "certifications": "none"}, "Dev", ["Python"], [], 2.0, "m", "v1")
    assert k1 != k2

    # Model change invalidates stale results
    state["groq_model"] = "openai/gpt-oss-120b"
    assert invalidate_if_stale(state) is True
